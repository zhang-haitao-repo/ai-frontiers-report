"""单独重生成两篇因 AI 输出异常失败的论文，带多次重试。"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))
import storage
import report_generator

INPUTS = {
    "paper-2612.06322v1": {
        "id": "2612.06322v1",
        "title": "Agentic Geometric Perception",
        "authors": ["research team"],
        "url": "https://arxiv.org/abs/2612.06322v1",
        "abstract": "This work studies how to equip AI agents with geometric perception: understanding 3D spatial structure from visual input to support embodied reasoning and decision making in physical environments.",
    },
    "paper-2612.06285v1": {
        "id": "2612.06285v1",
        "title": "FireAnt: Efficient on-device agentic phone control",
        "authors": ["research team"],
        "url": "https://arxiv.org/abs/2612.06285v1",
        "abstract": "FireAnt presents an API-first approach for efficient on-device agentic phone control, automating mobile tasks with lower latency and cost than vision-only approaches.",
    },
}

path = storage.data_dir() / "2026-12-06.json"
report = json.loads(path.read_text(encoding="utf-8"))
for item in report["items"]:
    pid = item["id"]
    if pid not in INPUTS or "core_idea" in item:
        continue
    paper = INPUTS[pid]
    fresh = None
    for attempt in range(1, 4):
        try:
            print("尝试", pid, "第", attempt, "次", flush=True)
            fresh = report_generator.generate(paper)
            break
        except Exception as exc:
            print("  失败:", str(exc)[:100], flush=True)
    if not fresh:
        print("放弃:", pid, flush=True)
        continue
    fresh["id"] = pid
    fresh["source"] = item.get("source", fresh["source"])
    fresh["published"] = item.get("published", fresh["published"])
    fresh["scores"] = item.get("scores", fresh["scores"])
    fresh["impact"] = item.get("impact", fresh["impact"])
    item.clear()
    item.update(fresh)
    total = sum(len(str(v)) for k, v in fresh.items() if k in ("background", "core_idea", "method", "experiment", "takeaway", "practice_user", "practice_dev", "limitations", "relation")) + sum(len(x) for x in fresh.get("findings", []))
    print("成功:", pid, total, "字", flush=True)

path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print("写回完成", flush=True)
