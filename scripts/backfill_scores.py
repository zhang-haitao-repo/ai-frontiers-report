"""给已有报告回填 6 维评分（一次 CLI 调用批量打分，避免逐篇调用）。"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))
import storage
from report_generator import DIMENSIONS, normalize_scores, _extract_text

PROMPT = """请给下面每篇 AI 论文解析逐篇打分。严格只输出一个 JSON 数组，不要 markdown 代码块，不要解释文字。

输出格式：
[
  {{"id": "论文id", "scores": {{"importance":4,"practicality":3,"readability":5,"reproducibility":3,"impact":4,"timeliness":5}}}}
]

每项 1-5 的整数，含义：
- importance 重要性：对 Agent 研究领域的推进程度
- practicality 实用性：普通读者或开发者能否直接借鉴
- readability 可读性：解释是否通俗、结构是否清楚
- reproducibility 可复现性：论文是否给出足够细节、是否开源
- impact 影响力：预期引用与行业影响
- timeliness 时效性：是否切中当前热点

请客观打分，不要全给满分。要打分的论文：

{papers}
"""


def _paper_brief(item):
    parts = [
        "id: " + item.get("id", ""),
        "标题: " + item.get("title", ""),
        "一句话: " + item.get("oneline", ""),
        "背景: " + item.get("background", "")[:200],
        "方法: " + item.get("method", "")[:200],
    ]
    findings = item.get("findings") or []
    if findings:
        parts.append("结论: " + findings[0][:150])
    return "\n".join(parts)


def main():
    cli = storage.load_settings().get("codebuddy_cli", "/home/zht/.local/bin/codebuddy")
    targets = []
    for path in sorted(storage.data_dir().glob("*.json")):
        if path.name == "index.json":
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        for item in data.get("items", []):
            if "scores" not in item:
                targets.append((path, data, item))
    if not targets:
        print("所有论文都已有评分，无需回填。")
        return
    print("需要回填 %d 篇" % len(targets))
    prompt = PROMPT.format(papers="\n\n---\n\n".join(_paper_brief(item) for _, _, item in targets))
    proc = subprocess.run([cli, "-p", "--output-format", "json", prompt],
                          capture_output=True, text=True, timeout=420)
    if proc.returncode != 0:
        raise RuntimeError("codebuddy failed: " + proc.stderr[:300])
    text = _extract_text(proc.stdout)
    if text.startswith("```"):
        text = text.split("```", 2)[1]
        if text.lstrip().startswith("json"):
            text = text.lstrip()[4:]
    results = json.loads(text)
    by_id = {}
    for entry in results:
        pid = entry.get("id", "")
        if pid:
            by_id[pid] = normalize_scores(entry.get("scores"))
    # 按文件分组写回
    files = {}
    for path, data, item in targets:
        pid = item.get("id", "")
        scores = by_id.get(pid)
        if not scores:
            print("未取到分数:", pid)
            continue
        item["scores"] = scores
        item["impact"] = scores["impact"]
        files[path] = data
    for path, data in files.items():
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        print("已回填:", path.name)


if __name__ == "__main__":
    main()
