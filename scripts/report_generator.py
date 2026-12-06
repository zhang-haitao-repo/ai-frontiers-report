"""调用 codebuddy 无头模式，把论文转成结构化中文深度解析 + 6 维评分。"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
import storage

DIMENSIONS = ("importance", "practicality", "readability", "reproducibility", "impact", "timeliness")

PROMPT = """你是 AI 研究解析作者。请为下面这篇论文写一份中文深度解析，并给出 6 维评分。

标题：{title}
作者：{authors}
摘要：{abstract}
链接：{url}

写作要求：
- 使用中文和通用词汇，让非专业读者也能轻易看懂，避免堆砌术语
- 总字数 500 字以上
- 严格只输出一个 JSON 对象，不要输出 markdown 代码块，不要输出解释文字
- JSON 字段如下：
{{
  "oneline": "一句话概括，30 字以内",
  "background": "背景：解决什么问题、为什么重要，100 字以上",
  "method": "核心方法：用通俗语言解释怎么做，150 字以上",
  "findings": ["关键结论1", "关键结论2", "关键结论3"],
  "takeaway": "一句话解读：对普通读者意味着什么，80 字以上",
  "practice": "实践建议：读者能怎么用或怎么关注，100 字以上",
  "tags": ["中文标签1", "中文标签2", "中文标签3"],
  "scores": {{
    "importance": 4,
    "practicality": 3,
    "readability": 5,
    "reproducibility": 3,
    "impact": 4,
    "timeliness": 5
  }}
}}

评分标准（每项 1-5 的整数）：
- importance 重要性：对 Agent 研究领域的推进程度
- practicality 实用性：普通读者或开发者能否直接借鉴
- readability 可读性：解释是否通俗、结构是否清楚
- reproducibility 可复现性：论文是否给出足够细节、是否开源
- impact 影响力：预期引用与行业影响
- timeliness 时效性：是否切中当前热点

请客观打分，不要全给满分。"""


def _extract_text(stdout):
    data = json.loads(stdout)
    chunks = []
    for msg in data:
        if msg.get("role") == "assistant":
            for content in msg.get("content", []):
                if content.get("type") in ("output_text", "text"):
                    chunks.append(content.get("text", ""))
    return "".join(chunks).strip()


def normalize_scores(raw):
    scores = {}
    for dim in DIMENSIONS:
        value = (raw or {}).get(dim, 3)
        try:
            value = int(value)
        except (TypeError, ValueError):
            value = 3
        scores[dim] = max(1, min(5, value))
    scores["total"] = sum(scores[d] for d in DIMENSIONS)
    return scores


def generate(paper, topics=None):
    cli = storage.load_settings().get("codebuddy_cli", "/home/zht/.local/bin/codebuddy")
    prompt = PROMPT.format(
        title=paper["title"],
        authors=", ".join(paper.get("authors", [])[:5]),
        abstract=paper.get("abstract", "")[:3000],
        url=paper.get("url", ""),
    )
    proc = subprocess.run(
        [cli, "-p", "--output-format", "json", prompt],
        capture_output=True, text=True, timeout=420,
    )
    if proc.returncode != 0:
        raise RuntimeError("codebuddy failed: " + proc.stderr[:300])
    text = _extract_text(proc.stdout)
    if text.startswith("```"):
        text = text.split("```", 2)[1]
        if text.lstrip().startswith("json"):
            text = text.lstrip()[4:]
    parsed = json.loads(text)
    scores = normalize_scores(parsed.get("scores"))
    return {
        "id": "paper-" + paper["id"].replace("/", "-"),
        "type": "paper",
        "title": paper["title"],
        "source": "arXiv:" + ", ".join(paper.get("categories", [])[:2]),
        "authors": paper.get("authors", [])[:5],
        "published": paper.get("published", ""),
        "url": paper.get("url", ""),
        "impact": scores["impact"],
        "scores": scores,
        "reading_time": 5,
        "oneline": parsed.get("oneline", ""),
        "background": parsed.get("background", ""),
        "method": parsed.get("method", ""),
        "findings": parsed.get("findings", []) or [],
        "takeaway": parsed.get("takeaway", ""),
        "practice": parsed.get("practice", ""),
        "tags": parsed.get("tags", []) or ["Agent"],
    }


if __name__ == "__main__":
    print(json.dumps(generate({"id": "test", "title": "Test", "abstract": "test", "authors": [], "url": ""}), ensure_ascii=False, indent=2))
