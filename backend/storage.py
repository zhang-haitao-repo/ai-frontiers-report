"""数据访问层：读取配置与每日报告 JSON。"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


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
