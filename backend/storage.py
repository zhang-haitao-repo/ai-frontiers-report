"""数据访问层：读取配置、每日报告，以及跨日期聚合。"""
import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIMENSIONS = ("importance", "practicality", "readability", "reproducibility", "impact", "timeliness")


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
    for date in load_index().get("dates", []):
        report = load_report(date)
        if report:
            reports.append({
                "date": date,
                "summary": report.get("summary", ""),
                "count": len(report.get("items", [])),
            })
    return reports


def all_items():
    """跨所有日期的全部论文，带 date 字段；同一篇只保留最新日期的一条。"""
    items = []
    seen = set()
    for date in load_index().get("dates", []):
        report = load_report(date)
        if not report:
            continue
        for item in report.get("items", []):
            pid = item.get("id")
            if pid and pid in seen:
                continue
            if pid:
                seen.add(pid)
            enriched = dict(item)
            enriched["date"] = date
            items.append(enriched)
    return items


def _score(item, key):
    scores = item.get("scores") or {}
    if key == "total":
        return scores.get("total", 0)
    return scores.get(key, 0)


def leaderboard(sort="total", period="all", limit=100):
    """按指定维度排行，period 支持 all / 7d / 30d。"""
    items = all_items()
    if period in ("7d", "30d"):
        days = 7 if period == "7d" else 30
        cutoff = (datetime.now(timezone(timedelta(hours=8))) - timedelta(days=days)).strftime("%Y-%m-%d")
        items = [i for i in items if (i.get("published") or i.get("date", "")) >= cutoff]
    key = sort if sort in DIMENSIONS or sort == "total" else "total"
    items.sort(key=lambda i: _score(i, key), reverse=True)
    return items[: max(1, min(500, limit))]


def categories():
    """按标签聚合出分类列表。"""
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
    trend = [{
        "date": r["date"],
        "count": r["count"],
        "avg_score": round(
            sum(_score(i, "total") for i in all_items() if i.get("date") == r["date"]) / max(1, r["count"]), 1
        ),
    } for r in reports]
    dates = [r["date"] for r in reports]
    return {
        "total_papers": len(items),
        "total_reports": len(reports),
        "date_range": [dates[-1], dates[0]] if dates else [],
        "avg_scores": avg_scores,
        "top_tags": [{"name": name, "count": count} for name, count in tag_counts.most_common(12)],
        "trend": list(reversed(trend)),
    }


def special_reports():
    """专题报告列表（按月深挖一个主题的产出）。"""
    return _load_json(data_dir() / "special-reports.json", {"reports": []}).get("reports", [])

