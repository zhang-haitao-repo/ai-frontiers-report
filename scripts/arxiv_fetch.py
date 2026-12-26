"""从 arXiv 按三个方向抓取近三年、优先知名期刊/会议的高影响力论文。

方向、年限、每日篇数都在 config/topics.json 的 arxiv 段配置：
- tracks: 每个方向独立查询，各自 per_day 篇；每方向带 venues（知名 venue 列表）
- lookback_years: 只取最近 N 年
- 影响力用「论文 comment / journal_ref 里是否出现知名 venue」作为代理指标
  （Semantic Scholar 引用数无 key 时限流，故不依赖外部引用数据）
"""
import datetime
import re
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
import storage

ATOM = "{http://www.w3.org/2005/Atom}"
ARXIV_META = "{http://arxiv.org/schemas/atom}"
ARXIV_API = "http://export.arxiv.org/api/query"


def _date_window(years):
    now = datetime.datetime.now(datetime.timezone.utc)
    try:
        start = now.replace(year=now.year - int(years))
    except ValueError:  # 2 月 29 日
        start = now.replace(year=now.year - int(years), day=28)
    return start.strftime("%Y%m%d%H%M"), now.strftime("%Y%m%d%H%M")


def build_query(track, topics, years=None):
    cfg = topics.get("arxiv", {})
    cats = track.get("categories") or cfg.get("categories") or ["cs.AI"]
    kws = track.get("keywords") or cfg.get("keywords") or []
    start, end = _date_window(years if years is not None else cfg.get("lookback_years", 3))
    cat_part = " OR ".join("cat:" + c for c in cats)
    kw_part = " OR ".join('all:"%s"' % k for k in kws)
    return "(%s) AND (%s) AND submittedDate:[%s TO %s]" % (cat_part, kw_part, start, end)


def build_venue_query(track, topics, years=None, field="all", with_keywords=False):
    """按知名 venue 检索作为高影响力候选源。

    field="all" 搜 comment/journal_ref（适合会议/工作论文）；
    field="jr" 只搜 journal_ref（适合期刊，配合 extended 窗口找 20 年内 Nature/Science/Cell）。
    with_keywords=True 时同时要求命中方向关键词，避免「Nature」搜出一堆泛科学论文。
    """
    cfg = topics.get("arxiv", {})
    venues = track.get("venues") or cfg.get("known_journals") or []
    if not venues:
        return ""
    cats = track.get("categories") or cfg.get("categories") or ["cs.AI"]
    start, end = _date_window(years if years is not None else cfg.get("lookback_years", 3))
    cat_part = " OR ".join("cat:" + c for c in cats)
    v_part = " OR ".join('%s:"%s"' % (field, v) for v in venues)
    parts = ["(" + cat_part + ")", "(" + v_part + ")"]
    if with_keywords:
        kws = track.get("keywords") or cfg.get("keywords") or []
        parts.append("(" + " OR ".join('all:"%s"' % k for k in kws) + ")")
    parts.append("submittedDate:[%s TO %s]" % (start, end))
    return " AND ".join(parts)


def _fetch_query(query, cfg, limit, sort_by="submittedDate"):
    if not query:
        return []
    params = {
        "search_query": query,
        "start": 0,
        "max_results": max(20, int(limit)),
        "sortBy": sort_by,
        "sortOrder": "descending",
    }
    ua = storage.load_settings().get("arxiv", {}).get(
        "user_agent", "ai-frontiers-report/2.1 (personal arXiv digest)"
    )
    headers = {"User-Agent": ua}
    resp = None
    for attempt in range(4):
        try:
            resp = requests.get(ARXIV_API, params=params, headers=headers, timeout=40)
            if resp.status_code == 429 or resp.status_code >= 500:
                retry_after = resp.headers.get("Retry-After")
                delay = min(60, float(retry_after)) if retry_after else 3 * (2 ** attempt)
                print("arXiv %s，%s 秒后重试（%d/4）" % (resp.status_code, int(delay), attempt + 1), flush=True)
                time.sleep(delay)
                continue
            resp.raise_for_status()
            break
        except requests.RequestException as exc:
            if attempt == 3:
                print("arXiv 请求最终失败：%s" % exc, flush=True)
                return []
            delay = 3 * (2 ** attempt)
            time.sleep(delay)
    if resp is None or not resp.ok:
        return []
    root = ET.fromstring(resp.text)
    papers = []
    for entry in root.findall(ATOM + "entry"):
        title = " ".join(entry.findtext(ATOM + "title", default="").split())
        abstract = " ".join(entry.findtext(ATOM + "summary", default="").split())
        published = entry.findtext(ATOM + "published", default="")[:10]
        link = ""
        for candidate in entry.findall(ATOM + "link"):
            if candidate.get("rel") == "alternate":
                link = candidate.get("href", "")
                break
        paper_id = entry.findtext(ATOM + "id", default="").rsplit("/", 1)[-1]
        authors = [a.findtext(ATOM + "name", default="") for a in entry.findall(ATOM + "author")]
        papers.append({
            "id": paper_id,
            "title": title,
            "abstract": abstract,
            "authors": authors,
            "published": published,
            "url": link,
            "categories": [c.get("term", "") for c in entry.findall(ATOM + "category")],
            "journal_ref": " ".join(entry.findtext(ARXIV_META + "journal_ref", default="").split()),
            "comment": " ".join(entry.findtext(ARXIV_META + "comment", default="").split()),
        })
    return papers


# 与旗舰期刊同名、但影响力低一档的子刊；命中这些时不算作 Nature/Science/Cell
_SUBJOURNALS = {
    "cell": ["reports", "systems", "host", "metabolism", "stem cell", "genomics"],
    "science": ["china", "advances", "translational", "signaling", "immunology",
                "robotics", "physical science", "computer science", "protein science",
                "of "],
}


def _venue_hits(paper, venues):
    """返回命中的知名 venue 数量，主会（非 workshop/子刊）单独加权。

    journal_ref 以期刊名开头（如 "Nature 470, 163 (2011)"）；comment 用整词匹配
    （如 "Accepted at NeurIPS 2026"）。避免 "Cell Reports Physical Science" 被
    当成 Cell + Science 双命中。
    """
    jr = (paper.get("journal_ref") or "").strip().lower()
    cm = (paper.get("comment") or "").strip().lower()
    if not jr and not cm:
        return 0, 0
    all_text = jr + " " + cm
    main = 0
    any_hit = 0
    for v in venues:
        vl = v.lower()
        if vl in _SUBJOURNALS and any(b in jr for b in _SUBJOURNALS[vl]):
            continue
        hit = jr.startswith(vl) or re.search(r"\b%s\b" % re.escape(vl), cm) is not None
        if not hit:
            continue
        any_hit += 1
        if "workshop" not in all_text:
            main += 1
    return any_hit, main


def score_papers(papers, track, topics):
    """方向相关度 + 知名 venue 加权 + 近期加权，过滤无关论文与过旧论文。"""
    cfg = topics.get("arxiv", {})
    kws = [k.lower() for k in track.get("keywords", [])]
    venues = track.get("venues") or cfg.get("known_journals") or []
    excl = [k.lower() for k in cfg.get("exclude_keywords", [])]
    policy = cfg.get("document_type_policy") or {}
    survey_penalty = int(policy.get("survey_score_penalty", 0)) if policy.get("allow_surveys", True) else 999
    max_age_days = cfg.get("max_age_days")
    if max_age_days:
        cutoff_date = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=int(max_age_days))).date()
    else:
        cutoff_date = None
    scored = []
    for paper in papers:
        text = (paper["title"] + " " + paper["abstract"]).lower()
        meta = (paper.get("comment", "") + " " + paper.get("journal_ref", "")).lower()
        if any(k in text or k in meta for k in excl):
            continue
        if cutoff_date:
            try:
                pub = datetime.date.fromisoformat(paper["published"][:10])
            except ValueError:
                continue
            if pub < cutoff_date:
                continue
        hit = sum(1 for k in kws if k in text)
        if not hit:
            continue
        any_hit, main_hit = _venue_hits(paper, venues)
        signals = citation_signals(paper, cfg.get("use_citation_proxy", True))
        if signals["journal_ref"] and not paper.get("journal_ref"):
            paper["journal_ref"] = signals["journal_ref"]
        citation_bonus = min(5, signals["cited_by"] // 25)
        year = int(paper["published"][:4]) if paper["published"][:4].isdigit() else 2020
        recency = max(0, min(3, year - 2023))
        is_survey = any(k in (paper.get("comment", "") + " " + paper["title"]).lower()
                        for k in ("survey", "review", "position paper"))
        # 真实引用/期刊元数据优先，其次主会 venue、方向相关度与时效
        score = main_hit * 12 + (any_hit - main_hit) * 5 + hit + recency + citation_bonus
        if is_survey:
            score -= survey_penalty
        paper["relevance"] = hit
        paper["venue_hits"] = any_hit
        paper["cited_by"] = signals["cited_by"]
        paper["score"] = score
        scored.append(paper)
    scored.sort(key=lambda p: (p["score"], p["published"]), reverse=True)
    return scored


def _dedupe(papers):
    """按 arXiv 规范编号去重（v1/v2 视为同一篇）。"""
    seen = set()
    out = []
    for p in papers:
        key = storage.canonical_id(p["id"])
        if key in seen:
            continue
        seen.add(key)
        out.append(p)
    return out


_CITATION_CACHE = {}


def citation_signals(paper, enabled=True):
    """可选引用/venue 代理：OpenAlex 引用数 + 真实 journal_ref，失败时优雅降级。"""
    signals = {"cited_by": 0, "journal_ref": paper.get("journal_ref") or "", "source": "none"}
    if not enabled:
        return signals
    title = paper.get("title", "")
    if title in _CITATION_CACHE:
        return _CITATION_CACHE[title]
    try:
        resp = requests.get(
            "https://api.openalex.org/works",
            params={"search": title, "per-page": 1, "mailto": "aifr-local@example.com"},
            timeout=8,
        )
        if resp.ok:
            results = resp.json().get("results") or []
            if results:
                work = results[0]
                signals["cited_by"] = int(work.get("cited_by_count") or 0)
                host = ((work.get("primary_location") or {}).get("source") or {}).get("display_name") or ""
                if host:
                    signals["journal_ref"] = signals["journal_ref"] or host
                signals["source"] = "openalex"
    except Exception:
        pass
    _CITATION_CACHE[title] = signals
    return signals


def assign_track(paper, tracks):
    """按论文内容与各方向关键词的命中数决定方向，而非由入选槽位决定。"""
    text = (paper.get("title", "") + " " + paper.get("abstract", "")).lower()
    best, best_hits = None, 0
    for track in tracks:
        hits = sum(1 for kw in track.get("keywords", []) if kw.lower() in text)
        if hits > best_hits:
            best, best_hits = track.get("label", ""), hits
    return best or "综合"


def _rank_window(track, topics, years, extended=False):
    """按给定年限抓取并排序某方向的候选论文。

    extended=True 时用 relevance 排序 + journal_ref venue 检索，真正挖到窗口深处的
    期刊论文；否则按 submittedDate 取最近的论文。
    """
    cfg = topics.get("arxiv", {})
    sort = "relevance" if extended else "submittedDate"
    papers = _fetch_query(build_query(track, topics, years), cfg, 80, sort_by=sort)
    time.sleep(3)
    if extended:
        papers += _fetch_query(build_venue_query(track, topics, years, field="jr", with_keywords=True), cfg, 40, sort_by=sort)
        time.sleep(3)
        papers += _fetch_query(build_venue_query(track, topics, years, field="all", with_keywords=True), cfg, 40, sort_by=sort)
        time.sleep(3)
    else:
        papers += _fetch_query(build_venue_query(track, topics, years), cfg, 40)
        time.sleep(3)
    return score_papers(_dedupe(papers), track, topics)


def _take(papers, seen_ids, chosen_ids, n, require_venue):
    """从排序后的候选里取 n 篇；按规范编号排除历史已收录论文。"""
    out = []
    for p in papers:
        if len(out) >= n:
            break
        key = storage.canonical_id(p)
        if key in seen_ids or key in chosen_ids:
            continue
        if require_venue and p.get("venue_hits", 0) < 1:
            continue
        out.append(p)
    return out


def _pick_track(track, topics, seen_ids, chosen_ids):
    """为单个方向挑选论文，支持三级 fallback：窗口内高影响力 → 扩展年限 → 换方向。

    返回 (chosen, ranked_for_leftovers)。带 fallback 配置的方向优先要 venue 命中
    的高影响力论文；三级都落空时才退回窗口内最好的普通论文，保证仍有产出。
    """
    cfg = topics.get("arxiv", {})
    base_years = cfg.get("lookback_years", 3)
    take = max(1, int(track.get("per_day", 1)))
    ranked = _rank_window(track, topics, base_years)
    ext_years = track.get("fallback_years")
    fb_track = track.get("fallback_track")

    if not ext_years and not fb_track:
        return _take(ranked, seen_ids, chosen_ids, take, False), ranked

    chosen = _take(ranked, seen_ids, chosen_ids, take, True)  # 第一级：近 N 年高影响力
    used = {storage.canonical_id(c) for c in chosen}
    if len(chosen) < take and ext_years:  # 第二级：扩展年限（relevance 排序，挖到老论文）
        more = _rank_window(track, topics, ext_years, extended=True)
        added = _take(more, seen_ids, chosen_ids | used, take - len(chosen), True)
        chosen += added
        used |= {storage.canonical_id(p) for p in added}
    if len(chosen) < take and fb_track:  # 第三级：换方向（强化学习/Agent 优化）
        more = _rank_window(fb_track, topics, base_years)
        added = _take(more, seen_ids, chosen_ids | used, take - len(chosen), True)
        for p in added:
            p["track"] = fb_track.get("label", "强化学习/Agent优化")
        chosen += added
        used |= {storage.canonical_id(p) for p in added}
    if len(chosen) < take:  # 兜底：退回窗口内最好的普通论文，不留空
        added = _take(ranked, seen_ids, chosen_ids | used, take - len(chosen), False)
        chosen += added
    return chosen, ranked


def fetch(topics=None):
    topics = topics or storage.get_topics()
    cfg = topics.get("arxiv", {})
    tracks = cfg.get("tracks", [])
    target = max(1, int(cfg.get("max_papers_per_day", 3)))
    seen_ids = {storage.canonical_id(i) for i in storage.all_items()}
    chosen_ids = set()
    picks, leftovers = [], []

    for track in tracks:
        chosen, ranked = _pick_track(track, topics, seen_ids, chosen_ids)
        for p in chosen:
            p.setdefault("track", track.get("label", ""))
            chosen_ids.add(storage.canonical_id(p))
        picks.extend(chosen)
        chosen_id_set = {storage.canonical_id(c) for c in chosen}
        leftovers.extend([p for p in ranked if storage.canonical_id(p) not in chosen_id_set])

    # 某方向当天没有合格候选时，用其它方向的高分候选补足每日篇数
    for p in sorted(leftovers, key=lambda x: x["score"], reverse=True):
        if len(picks) >= target:
            break
        if storage.canonical_id(p) in seen_ids or storage.canonical_id(p) in chosen_ids:
            continue
        p["track"] = assign_track(p, tracks)
        chosen_ids.add(storage.canonical_id(p))
        picks.append(p)

    # 跨方向多样性：避免同一第一作者或同一主分类占满当日配额
    tracks = tracks or []
    authors, cats = set(), set()
    diverse = []
    for p in picks:
        first_author = (p.get("authors") or [""])[0].lower()
        primary_cat = (p.get("categories") or [""])[0]
        if first_author and first_author in authors:
            continue
        if primary_cat and primary_cat in cats and len(diverse) < target - 1:
            continue
        authors.add(first_author)
        cats.add(primary_cat)
        diverse.append(p)
    # 多样性过滤后不足时，用剩余候选补足，不改变总数承诺
    if len(diverse) < target:
        for p in picks:
            if len(diverse) >= target:
                break
            if p not in diverse:
                diverse.append(p)
    for p in diverse:
        p["track"] = assign_track(p, tracks)
    return diverse[:target]


if __name__ == "__main__":
    for paper in fetch():
        print(paper.get("track", ""), paper["id"], paper["score"],
              "venue=%d" % paper.get("venue_hits", 0), paper["title"][:70])
