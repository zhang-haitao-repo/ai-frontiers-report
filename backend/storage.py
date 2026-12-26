"""数据访问层：读取配置、每日报告，以及跨日期聚合（规范化去重 + 溯源）。"""
import json
import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

ROOT = Path(__file__).resolve().parent.parent
DIMENSIONS = ("importance", "practicality", "readability", "reproducibility", "impact", "timeliness")
PROVENANCE_DISCLAIMER = (
    "元数据（标题/作者/arXiv 编号/链接）来自 arXiv API；中文解析由 AI 生成"
    "（新条目基于 arXiv 全文并附证据锚点，早期条目仅基于标题与摘要）；"
    "6 维评分为 AI 自评，尚无人工校准与评分者间一致性检验。引用具体数字请回原文核对。"
)
PROVENANCE_SOURCES = {
    "metadata": "arXiv API（标题、作者、编号、链接）",
    "fulltext": "arXiv HTML/PDF 全文（新生成条目；历史条目仅基于标题与摘要）",
    "analysis": "AI 生成中文解析",
    "scoring": "AI 自评（未人工校准）",
}
_ARXIV_ID_RE = re.compile(r"(?:paper-)?(\d{4}\.\d{4,5})(?:v\d+)?$", re.I)
_ARXIV_URL_RE = re.compile(r"arxiv\.org/(?:abs|pdf)/(\d{4}\.\d{4,5})(?:v\d+)?", re.I)
_DOI_RE = re.compile(r"10\.\d{4,9}/[^\s\"'<>]+", re.I)


def _load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return default


def load_settings():
    path = ROOT / "config" / "settings.json"
    if not path.exists():
        path = ROOT / "config" / "settings.example.json"
    return _load_json(path, {})


def data_dir():
    rel = load_settings().get("paths", {}).get("data_dir", "data")
    return ROOT / rel


def frontend_dir():
    rel = load_settings().get("paths", {}).get("frontend_dir", "frontend")
    return ROOT / rel


def get_topics():
    return _load_json(ROOT / "config" / "topics.json", {})


def load_index():
    return _load_json(data_dir() / "index.json", {"dates": []})


def load_report(date):
    if not date or not all(c.isdigit() or c == "-" for c in date):
        return None
    return _load_json(data_dir() / f"{date}.json", None)


def list_reports():
    reports = []
    for date in sorted(load_index().get("dates", []), reverse=True):
        report = load_report(date)
        if report:
            reports.append({
                "date": date,
                "summary": report.get("summary", ""),
                "count": len(report.get("items", [])),
            })
    return reports


def canonical_id(item):
    """把 paper-2612.30897v1 / 2310.08560 / arXiv URL 统一成 arXiv 基础编号。

    不同版本（v1/v2）与不同前缀指向同一篇论文；其它来源退回 DOI 或原始 id。
    """
    raw = item.get("id", "") if isinstance(item, dict) else str(item or "")
    m = _ARXIV_ID_RE.search(raw.strip())
    if m:
        return m.group(1)
    url = (item.get("url") or "") if isinstance(item, dict) else ""
    m = _ARXIV_URL_RE.search(url)
    if m:
        return m.group(1)
    m = _DOI_RE.search(url)
    if m:
        return m.group(0).lower()
    return raw.strip().lower()


def arxiv_version(item):
    raw = item.get("id", "") if isinstance(item, dict) else str(item or "")
    m = re.search(r"v(\d+)$", raw.strip(), re.I)
    return "v" + m.group(1) if m else ""


def tag_alias_map(topics=None):
    """受控词表：canonical -> aliases 的反向映射（小写别名 -> 规范名）。"""
    topics = topics if topics is not None else get_topics()
    alias = {}
    for entry in topics.get("tag_vocabulary") or []:
        if isinstance(entry, str):
            name = entry.strip()
            aliases = []
        elif isinstance(entry, dict):
            name = str(entry.get("name") or "").strip()
            aliases = list(entry.get("aliases") or [])
        else:
            continue
        if not name:
            continue
        for term in [name] + [str(a).strip() for a in aliases]:
            if term:
                alias[term.lower()] = name
    return alias


def normalize_tags(tags, alias=None):
    alias = alias if alias is not None else tag_alias_map()
    out = []
    for tag in tags or []:
        name = alias.get(str(tag).strip().lower(), str(tag).strip())
        if name and name not in out:
            out.append(name)
    return out


def _score(item, key):
    scores = item.get("scores") or {}
    if key == "total":
        return scores.get("total", 0)
    return scores.get(key, 0)


def _provenance(item):
    """标准化的来源与核验状态；data/*.json 可对单条覆盖 verification/reviewer。"""
    return {
        "analysis_status": "ai_generated",
        "metadata_source": "arXiv API" if "arxiv" in (item.get("url") or "").lower() else "人工录入",
        "verification": item.get("verification") or "auto",
        "reviewed_at": item.get("reviewed_at"),
        "reviewer": item.get("reviewer"),
        "claim_anchors": item.get("claim_anchors") or [],
        "sources": item.get("provenance_sources") or PROVENANCE_SOURCES,
        "disclaimer": (
            "元数据来自 arXiv API；中文解析基于 arXiv 全文由 AI 生成并附证据锚点；"
            "6 维评分为 AI 自评（未人工校准）。引用具体数字请回原文核对。"
            if (item.get("claim_anchors") or item.get("fulltext_based"))
            else "元数据来自 arXiv API；中文解析与 6 维评分由 AI 生成（早期条目仅基于标题与摘要，未逐条核验全文）；引用具体数字请回原文核对。"
        ),
    }


def estimate_reading_time(item):
    """按正文实际字数估算阅读时间（约 350 字/分钟，3–12 分钟）。"""
    fields = ("background", "core_idea", "method", "experiment", "limitations",
              "relation", "takeaway", "practice_user", "practice_dev")
    chars = sum(len(str(item.get(f) or "")) for f in fields)
    chars += sum(len(str(x)) for x in (item.get("findings") or []))
    return max(3, min(12, round(chars / 350))) if chars else 5


def _score_spread(item, alternates):
    totals = [(item.get("scores") or {}).get("total")]
    totals += [a.get("scores") for a in (alternates or [])]
    totals = [int(t) for t in totals if t is not None]
    if len(totals) < 2:
        return 0, ""
    spread = max(totals) - min(totals)
    note = "另有 %d 版解析，总分 %d–%d（Δ%d）" % (len(alternates), min(totals), max(totals), spread)
    return spread, note


def _enrich(item, date, dates=None, canonical=True, alternates=None, alias=None):
    alias = alias if alias is not None else tag_alias_map()
    enriched = dict(item)
    scores = dict(enriched.get("scores") or {})
    if "total" not in scores:
        scores["total"] = sum(scores.get(d, 0) for d in DIMENSIONS)
    enriched["scores"] = scores
    enriched["impact"] = scores.get("impact", enriched.get("impact", 0))
    enriched["tags"] = normalize_tags(enriched.get("tags"), alias)
    enriched["canonical_id"] = canonical_id(item)
    enriched["arxiv_version"] = arxiv_version(item)
    all_dates = sorted(set(dates or [date]))
    enriched["date"] = date
    enriched["first_seen"] = all_dates[0]
    enriched["last_seen"] = all_dates[-1]
    enriched["dates"] = all_dates
    enriched["analysis_count"] = len(all_dates)
    enriched["canonical"] = canonical
    enriched["alternate_analyses"] = alternates or []
    enriched["claim_anchors"] = item.get("claim_anchors") or []
    enriched["score_reasons"] = item.get("score_reasons") or {}
    enriched["reading_time"] = item.get("reading_time") or estimate_reading_time(item)
    enriched["journal_ref"] = item.get("journal_ref") or ""
    spread, note = _score_spread(enriched, alternates)
    enriched["score_spread"] = spread
    enriched["alternate_diff_note"] = note
    enriched["provenance"] = _provenance(item)
    enriched["permalink"] = "#/paper/" + str(item.get("id", ""))
    return enriched


def _group_by_canonical():
    """按规范 id 归组所有历史条目；index.json 里的日期按倒序处理，最新解析胜出。"""
    alias = tag_alias_map()
    groups = {}
    for date in sorted(load_index().get("dates", []), reverse=True):
        report = load_report(date)
        if not report:
            continue
        for item in report.get("items", []):
            key = canonical_id(item)
            if not key:
                continue
            groups.setdefault(key, []).append((date, item))
    return groups, alias


def all_items():
    """跨所有日期的全部论文，按规范 id 去重；同一论文只保留最新一份权威解析。

    其余日期的解读/评分保留在 alternate_analyses 中供溯源，不重复计入总量与统计。
    """
    groups, alias = _group_by_canonical()
    items = []
    for occurrences in groups.values():
        date, item = occurrences[0]  # 日期倒序，第一条即最新
        dates = [d for d, _ in occurrences]
        alternates = [{
            "date": d,
            "id": it.get("id"),
            "oneline": it.get("oneline", ""),
            "scores": (it.get("scores") or {}).get("total"),
        } for d, it in occurrences[1:]]
        items.append(_enrich(item, date, dates, True, alternates, alias))
    items.sort(key=lambda i: (i.get("last_seen") or i.get("date") or ""), reverse=True)
    return items


def daily_report(date):
    """单日报告：保留当天全部条目，但标注是否为规范解析及重复收录信息。"""
    raw = load_report(date)
    if not raw:
        return None
    groups, alias = _group_by_canonical()
    items = []
    for item in raw.get("items", []):
        key = canonical_id(item)
        occ = groups.get(key, [])
        dates = [d for d, _ in occ]
        canonical_date = occ[0][0] if occ else date
        canonical = bool(occ and canonical_date == date and occ[0][1].get("id") == item.get("id"))
        enriched = _enrich(item, date, dates, canonical, [], alias)
        enriched["canonical_date"] = canonical_date
        enriched["duplicate_of"] = None if canonical else canonical_date
        items.append(enriched)
    return {
        "date": raw.get("date", date),
        "summary": raw.get("summary", ""),
        "count": len(items),
        "unique_count": sum(1 for i in items if i["canonical"]),
        "items": items,
    }


def leaderboard(sort="total", period="all", limit=100):
    """按指定维度排行，period 支持 all / 7d / 30d。"""
    items = all_items()
    if period in ("7d", "30d"):
        days = 7 if period == "7d" else 30
        cutoff = (datetime.now(timezone(timedelta(hours=8))) - timedelta(days=days)).strftime("%Y-%m-%d")
        items = [i for i in items if (i.get("published") or i.get("first_seen", "")) >= cutoff]
    key = sort if sort in DIMENSIONS or sort == "total" else "total"
    items.sort(key=lambda i: _score(i, key), reverse=True)
    return items[: max(1, min(500, limit))]


def categories():
    """按规范标签聚合出分类列表。"""
    counts = Counter()
    totals = {}
    for item in all_items():
        total = (item.get("scores") or {}).get("total", 0)
        for tag in item.get("tags") or []:
            counts[tag] += 1
            totals.setdefault(tag, []).append(total)
    result = []
    for name, count in counts.most_common(30):
        values = totals[name]
        result.append({
            "name": name,
            "count": count,
            "avg_score": round(sum(values) / len(values), 1) if values else 0,
        })
    return result


def category_items(name):
    if not name:
        return []
    return [i for i in all_items() if name in (i.get("tags") or [])]


def stats():
    items = all_items()
    reports = list_reports()
    avg_scores = {}
    for key in DIMENSIONS + ("total",):
        values = [_score(i, key) for i in items if _score(i, key)]
        avg_scores[key] = round(sum(values) / len(values), 1) if values else 0
    tag_counts = Counter()
    for item in items:
        for tag in item.get("tags") or []:
            tag_counts[tag] += 1
    # 每日趋势基于「当日首次收录的规范论文」，避免重复解析稀释均分、虚增篇数
    trend = []
    for r in reports:
        new_items = [i for i in items if i.get("first_seen") == r["date"]]
        trend.append({
            "date": r["date"],
            "count": len(new_items),
            "raw_count": r["count"],
            "avg_score": round(sum(_score(i, "total") for i in new_items) / len(new_items), 1) if new_items else 0,
        })
    dates = [r["date"] for r in reports]
    topics = get_topics()
    drift = sorted(
        [{"id": i["id"], "title": i["title"], "spread": i["score_spread"],
          "note": i["alternate_diff_note"]} for i in items if i.get("score_spread", 0) > 0],
        key=lambda x: x["spread"], reverse=True,
    )[:5]
    return {
        "total_papers": len(items),
        "total_reports": len(reports),
        "dedup_removed": sum(r["count"] for r in reports) - len(items),
        "date_range": [dates[-1], dates[0]] if dates else [],
        "avg_scores": avg_scores,
        "top_tags": [{"name": name, "count": count} for name, count in tag_counts.most_common(12)],
        "tag_dimensions": topics.get("tag_dimensions", {}),
        "trend": list(reversed(trend)),
        "score_drift": drift,
        "verification": "auto",
        "disclaimer": PROVENANCE_DISCLAIMER,
        "provenance_sources": PROVENANCE_SOURCES,
    }


def paper_by_id(identifier):
    if not identifier:
        return None
    for item in all_items():
        if identifier in (item.get("id"), item.get("canonical_id")):
            return item
    return None


def bibtex(item):
    """生成可直接粘贴到 LaTeX / Zotero 的 BibTeX 条目。"""
    if not item:
        return ""
    key = re.sub(r"[^A-Za-z0-9]", "", canonical_id(item)) or "item"
    first = (item.get("authors") or ["unknown"])[0]
    surname = re.split(r"[\s,]+", first)[0]
    cite_key = (surname.lower() + key[-6:]) if surname else key
    authors = " and ".join(item.get("authors") or ["Unknown"])
    year = (item.get("published") or item.get("first_seen") or "")[:4]
    eprint = canonical_id(item)
    lines = [
        "@article{" + cite_key + ",",
        "  title   = {" + str(item.get("title", "")).replace("{", "").replace("}", "") + "},",
        "  author  = {" + authors.replace("{", "").replace("}", "") + "},",
        "  year    = {" + year + "},",
    ]
    journal = str(item.get("journal_ref") or "").strip()
    if journal:
        lines.append("  journal = {" + journal.replace("{", "").replace("}", "") + "},")
    else:
        lines += [
            "  eprint  = {" + eprint + "},",
            "  archivePrefix = {arXiv},",
        ]
    lines += [
        "  url     = {" + str(item.get("url", "")) + "},",
        "  note    = {AI Frontiers Report 中文解析: " + str(item.get("permalink", "")) + "}",
        "}",
    ]
    return "\n".join(lines)


def public_base_url(host=None, proto=None):
    """对外站点根 URL：优先 settings.server.public_url，否则按请求 Host 推导。"""
    configured = (load_settings().get("server", {}).get("public_url") or "").strip()
    if configured:
        return configured.rstrip("/") + "/"
    scheme = (proto or "http").split(",")[0].strip() or "http"
    host = (host or "127.0.0.1:8001").strip() or "127.0.0.1:8001"
    return "%s://%s/" % (scheme, host)


def rss_feed(limit=30, base_url=None):
    """RSS 2.0，guid 使用稳定深链，便于研究所/读者订阅。"""
    items = all_items()[: max(1, min(200, int(limit)))]
    title = "AI Frontiers Report · Agent 研究前沿"
    link = (base_url or public_base_url()).rstrip("/") + "/"
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<rss version="2.0"><channel>',
        "<title>" + xml_escape(title) + "</title>",
        "<link>" + xml_escape(link) + "</link>",
        "<description>" + xml_escape("每日 Agent 领域论文中文深度解析（AI 生成，元数据来自 arXiv）") + "</description>",
        "<language>zh-CN</language>",
    ]
    for item in items:
        parts.append("<item>")
        parts.append("<title>" + xml_escape(item.get("title", "")) + "</title>")
        parts.append("<link>" + xml_escape(link + "#/paper/" + str(item.get("id", ""))) + "</link>")
        parts.append("<guid isPermaLink=\"false\">" + xml_escape(canonical_id(item)) + "</guid>")
        parts.append("<pubDate>" + xml_escape(item.get("published") or item.get("first_seen") or "") + "</pubDate>")
        parts.append("<description>" + xml_escape(item.get("oneline", "")) + "</description>")
        for tag in item.get("tags") or []:
            parts.append("<category>" + xml_escape(tag) + "</category>")
        parts.append("</item>")
    parts.append("</channel></rss>")
    return "\n".join(parts)


def search(query, limit=50):
    """对规范论文做全文检索（标题、摘要解读、方法、结论、标签、作者）。"""
    q = (query or "").strip().lower()
    if not q:
        return []
    fields = ("title", "oneline", "background", "core_idea", "method", "experiment",
              "limitations", "relation", "takeaway", "practice_user", "practice_dev")
    results = []
    for item in all_items():
        haystack = " ".join(str(item.get(f) or "") for f in fields)
        haystack += " " + " ".join(item.get("tags") or []) + " " + " ".join(item.get("authors") or [])
        if q in haystack.lower():
            results.append(item)
    return results[: max(1, min(200, int(limit)))]


def special_reports():
    """专题报告列表（按月深挖一个主题的产出）。"""
    return _load_json(data_dir() / "special-reports.json", {"reports": []}).get("reports", [])
