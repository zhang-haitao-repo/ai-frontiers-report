"""调用 codebuddy 无头模式，把论文转成结构化中文深度解析 + 6 维评分。"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
import storage

DIMENSIONS = ("importance", "practicality", "readability", "reproducibility", "impact", "timeliness")

MODEL = "hy4flash-free"
FALLBACK_MODEL = "hy4flash"

PROMPT = """你是资深 AI 研究解析作者。请为下面这篇论文写一份**深度**中文解析，并给出 6 维评分。

标题：{title}
作者：{authors}
摘要：{abstract}
链接：{url}

写作要求：
- 使用中文和通用词汇，让非专业读者也能轻易看懂，避免堆砌术语，多用具体例子和类比
- 总字数 2000-2500 字，是深度拆解而非新闻摘要，每段都要有实质内容
- 严格只输出一个 JSON 对象，不要输出 markdown 代码块，不要输出解释文字
- JSON 字段如下（字符串内如需换行请用 \\n）：
{{
  "oneline": "一句话概括，30 字以内",
  "background": "背景与来龙去脉：这个问题从哪里来、前人卡在哪里、为什么现在重要，300 字以上",
  "core_idea": "核心思路： researchers 到底想出了什么招，用一两句话讲清最关键洞察，150 字以上",
  "method": "方法详解：拆成 2-3 个步骤，每步配具体例子或类比，关键设计点单独讲清，400-500 字",
  "experiment": "实验设置：用了什么数据集、对比了哪些基线、怎么评测的，150 字以上",
  "findings": ["关键结论1（带数字和对比，80-100字）", "关键结论2（80-100字）", "关键结论3（80-100字）", "关键结论4（80-100字）", "关键结论5（80-100字）"],
  "limitations": "局限与争议：论文自己承认的不足 + 你补充的边界条件，200 字以上",
  "relation": "与已有工作的关系：这篇论文站在谁的肩膀上、解决了前人的什么问题，150 字以上",
  "takeaway": "一句话解读：对普通读者意味着什么，150 字以上",
  "practice_user": "给普通用户的建议：可操作的清单，150 字以上",
  "practice_dev": "给开发者的建议：可操作的技术建议，150 字以上",
  "tags": ["最贴切的中文标签1", "标签2", "标签3"],
  "scores": {{
    "importance": 4,
    "practicality": 3,
    "readability": 5,
    "reproducibility": 3,
    "impact": 4,
    "timeliness": 5
  }}
}}

标签要求：tags 给 2-3 个最贴切的中文标签。优先使用下方词表中的词以保持分类稳定；若论文确实属于新主题，可以直接写一个更准确的新标签，不要硬套。
推荐词表：{tag_vocabulary}

评分标准（每项 1-5 的整数）：
- importance 重要性：对 Agent 研究领域的推进程度
- practicality 实用性：普通读者或开发者能否直接借鉴
- readability 可读性：解释是否通俗、结构是否清楚
- reproducibility 可复现性：论文是否给出足够细节、是否开源
- impact 影响力：预期引用与行业影响
- timeliness 时效性：是否切中当前热点

请客观打分，不要全给满分。内容要有深度、有细节、有批判性，不是宣传稿。"""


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
    """只有六个维度都给出有效值才算真评分；缺失时返回 None，绝不默认填 3。"""
    scores = {}
    for dim in DIMENSIONS:
        if dim not in (raw or {}):
            continue
        try:
            value = int(raw[dim])
        except (TypeError, ValueError):
            continue
        scores[dim] = max(1, min(5, value))
    if len(scores) != len(DIMENSIONS):
        return None
    scores["total"] = sum(scores[d] for d in DIMENSIONS)
    return scores


def _normalize_tags(raw, vocab):
    """保留去重后的标签：新主题自动进入数据，是否成为分类由出现次数决定。"""
    tags = []
    for tag in raw or []:
        tag = str(tag).strip()
        if tag and tag not in tags:
            tags.append(tag)
    if tags:
        return tags[:3]
    fallback = "智能体基础" if "智能体基础" in vocab else vocab[0]
    return [fallback]


def _call_cli(cli, prompt, model=None, fallback=None):
    args = [cli, "-p", "--output-format", "json"]
    if model:
        args += ["--model", model]
    if fallback:
        args += ["--fallback-model", fallback]
    args.append(prompt)
    return subprocess.run(args, capture_output=True, text=True, timeout=420)


def _parse_output(stdout):
    text = _extract_text(stdout)
    if text.startswith("```"):
        text = text.split("```", 2)[1]
        if text.lstrip().startswith("json"):
            text = text.lstrip()[4:]
    # 触发 fallback 时 stdout 会混入限流/错误文本（如 429 ...），不能整体 json.loads。
    # 扫描所有完整 JSON 对象后，挑「最像解析报告」的那个——不能取最后一个，
    # 因为报告末尾的 scores 本身也是合法对象，取最后一个只会得到评分字典（空壳的根因）。
    decoder = json.JSONDecoder()
    candidates = []
    for i, ch in enumerate(text):
        if ch != "{":
            continue
        try:
            obj, _ = decoder.raw_decode(text[i:])
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            candidates.append(obj)
    if not candidates:
        raise json.JSONDecodeError("no JSON object in output", text, 0)

    def report_score(o):
        fields = ("oneline", "background", "method", "scores", "findings", "takeaway")
        return (sum(k in o for k in fields), len(o))

    return max(candidates, key=report_score)


def generate(paper, topics=None):
    cli = storage.load_settings().get("codebuddy_cli", "/home/zht/.local/bin/codebuddy")
    topics = topics or {}
    vocab = topics.get("tag_vocabulary") or topics.get("focus_areas") or ["Agent"]
    prompt = PROMPT.format(
        title=paper["title"],
        authors=", ".join(paper.get("authors", [])[:5]),
        abstract=paper.get("abstract", "")[:3000],
        url=paper.get("url", ""),
        tag_vocabulary="、".join(vocab),
    )
    # 主模型 + CLI 层过载自动切替补；若调用失败或输出异常，再用替补模型重试一次
    proc = _call_cli(cli, prompt, MODEL, FALLBACK_MODEL)
    try:
        if proc.returncode != 0:
            raise RuntimeError("codebuddy failed: " + proc.stderr[:300])
        parsed = _parse_output(proc.stdout)
    except Exception:
        proc = _call_cli(cli, prompt, FALLBACK_MODEL)
        if proc.returncode != 0:
            raise RuntimeError("codebuddy fallback failed: " + proc.stderr[:300])
        parsed = _parse_output(proc.stdout)
    scores = normalize_scores(parsed.get("scores"))
    # 空 JSON 或半成品输出不能再被当成有效解析写入，否则前端只剩评分
    missing = [k for k in ("oneline", "background", "method") if not str(parsed.get(k) or "").strip()]
    if scores is None or missing:
        raise ValueError("模型输出缺少必要内容或有效评分：" + ", ".join(missing or ["scores"]))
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
        "reading_time": 10,
        "oneline": parsed.get("oneline", ""),
        "background": parsed.get("background", ""),
        "core_idea": parsed.get("core_idea", ""),
        "method": parsed.get("method", ""),
        "experiment": parsed.get("experiment", ""),
        "findings": parsed.get("findings", []) or [],
        "limitations": parsed.get("limitations", ""),
        "relation": parsed.get("relation", ""),
        "takeaway": parsed.get("takeaway", ""),
        "practice_user": parsed.get("practice_user", ""),
        "practice_dev": parsed.get("practice_dev", ""),
        "practice": parsed.get("practice_user", parsed.get("practice", "")),
        "tags": _normalize_tags(parsed.get("tags"), vocab),
    }


if __name__ == "__main__":
    print(json.dumps(generate({"id": "test", "title": "Test", "abstract": "test", "authors": [], "url": ""}), ensure_ascii=False, indent=2))
