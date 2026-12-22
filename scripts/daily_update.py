"""每日入口：抓取 arXiv → 生成深度解析 → 写入 data/ 并更新索引。"""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))
import storage
import arxiv_fetch
import report_generator


def build_summary(items, topics):
    if not items:
        return "今日没有符合条件的 Agent 论文，请检查选题配置或稍后重试。"
    names = "、".join(item["title"][:18] for item in items[:2])
    # 用实际入选的方向（含 third 篇可能降级为「强化学习/Agent优化」），而非固定配置
    areas = "、".join(dict.fromkeys(i["track"] for i in items if i.get("track")))
    if not areas:
        areas = "、".join(t.get("label", "") for t in (topics.get("arxiv", {}).get("tracks") or [])) or "人工智能、具身智能、长寿与健康"
    return "今日精选 %d 篇高影响力论文（%s），覆盖 %s 方向。以下为 AI 生成的通俗中文深度拆解，元数据来自 arXiv，引用具体数字请回原文核对。" % (len(items), names, areas)


def main():
    topics = storage.get_topics()
    if not topics.get("enabled", True):
        print("选题配置已禁用，跳过本次更新。")
        return
    # 可选 --date YYYY-MM-DD 用于补跑历史日期；默认今天（北京时间）
    today = datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")
    if len(sys.argv) >= 3 and sys.argv[1] == "--date":
        today = sys.argv[2]
    papers = arxiv_fetch.fetch(topics)
    print("抓到 %d 篇候选论文" % len(papers))
    # 规范去重：历史已收录的 arXiv 编号（含 v1/v2）不再重复生成解析
    historical = {storage.canonical_id(i) for i in storage.all_items()}
    items = []
    for paper in papers:
        if storage.canonical_id(paper) in historical:
            print("跳过历史已收录:", paper["id"], flush=True)
            continue
        try:
            item = report_generator.generate(paper, topics)
            item["track"] = paper.get("track", "")
            # 独立盲评 pass：评分者看不到自写解析，降低自评自证偏差
            if topics.get("scoring", {}).get("blind_pass", True):
                try:
                    blind_scores, blind_reasons = report_generator.generate_blind_scores(paper, topics)
                    item["scores"] = blind_scores
                    item["impact"] = blind_scores["impact"]
                    item["score_reasons"] = blind_reasons
                    item["scoring_mode"] = "blind"
                except Exception as blind_exc:
                    print("盲评失败，保留主评分:", str(blind_exc)[:120], flush=True)
            items.append(item)
            print("已解析:", paper["title"][:60], flush=True)
        except Exception as exc:
            print("解析失败:", paper["id"], str(exc)[:200], flush=True)
    # 合并当天已有论文（如专题手动入库的），按规范编号去重，避免覆盖
    existing = storage.load_report(today) or {"items": []}
    seen = {storage.canonical_id(i) for i in existing.get("items", [])}
    fresh = [i for i in items if storage.canonical_id(i) not in seen]
    merged = existing.get("items", []) + fresh
    if not merged:
        print("本次没有有效解析，跳过写入，避免生成只有评分的空壳报告。", flush=True)
        return
    report = {"date": today, "summary": build_summary(merged, topics), "items": merged}
    out_path = storage.data_dir() / (today + ".json")
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    index = storage.load_index()
    dates = sorted(set(index.get("dates", [])) | {today}, reverse=True)
    index["dates"] = dates[:180]
    (storage.data_dir() / "index.json").write_text(
        json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("报告已写入:", out_path)
    export_cfg = storage.load_settings().get("export", {})
    venv_python = export_cfg.get("python", "/home/zht/.local/venvs/aifr-export/bin/python")
    export_script = ROOT / "scripts" / "export_report.py"
    try:
        import subprocess
        subprocess.run([venv_python, str(export_script), today], check=True, timeout=180)
        print("已导出 HTML/MD/PDF 到 doc/")
    except Exception as exc:
        print("导出失败:", str(exc)[:200], flush=True)


if __name__ == "__main__":
    main()
