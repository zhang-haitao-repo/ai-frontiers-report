"""调用可配置的 LLM 后端，把论文转成结构化中文深度解析 + 6 维评分（含全文证据锚点）。

支持 config/settings.json 的 llm.provider：
- "cli"：调用 codebuddy 无头模式（默认，兼容旧配置 codebuddy_cli）
- "openai"：调用任意 OpenAI-compatible /chat/completions 接口，密钥取自环境变量
"""
import json
import os
import re
import subprocess
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
import storage

DIMENSIONS = ("importance", "practicality", "readability", "reproducibility", "impact", "timeliness")

DEFAULT_CLI_MODEL = "hy4flash-free"
DEFAULT_CLI_FALLBACK = "hy4flash"
DEFAULT_OPENAI_MODEL = "gpt-4o-mini"

PROMPT = """你是资深 AI 研究解析作者。请为下面这篇论文写一份**深度**中文解析，并给出 6 维评分。

标题：{title}
作者：{authors}
摘要：{abstract}
全文节选：{fulltext}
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
  }},
  "score_reasons": {{
    "importance": "一句话说明为何给此分",
    "practicality": "一句话说明为何给此分",
    "readability": "一句话说明为何给此分",
    "reproducibility": "一句话说明为何给此分",
    "impact": "一句话说明为何给此分",
    "timeliness": "一句话说明为何给此分"
  }},
  "claim_anchors": [
    {{"claim": "关键结论中的具体数字或判断", "anchor": "摘要 / 表 1 / 第 3 节 / 附录"}}
  ]
}}

标签要求：tags 给 2-3 个中文标签，必须从下方受控词表选择，不得自造同义词或新词，以保证分类可聚合。
受控词表：{tag_vocabulary}

事实与溯源要求：
- 只依据上方给出的标题、作者、摘要、全文节选与链接写作；严禁编造全文节选与摘要中没有的实验数字、基线模型名、会议接收状态、开源仓库或引用数。
- 每条 findings 中的具体数字或判断，必须在 claim_anchors 中给出依据位置（如「摘要」「表 1」「第 3 节」「附录」）；无法确认的数字一律不写。
- 若全文节选与摘要均信息不足，用「原文未披露」明确说明，不要猜测补全。
- 全文节选若为空，退回仅依据摘要写作，并在 claim_anchors 中标注「摘要」。

评分锚点（每项 1-5 整数，总分 30）：
- importance 重要性：1=增量工程改动；3=扎实改进；5=提出新问题或新范式
- practicality 实用性：1=纯理论不可落地；3=可复现但条件强；5=给出可直接使用的工具/配方/清单
- readability 可读性（评解析质量）：1=术语堆砌；3=结构完整但需背景；5=无基础读者可顺畅读懂
- reproducibility 可复现性：1=细节缺失且无代码；3=主要设置齐备；5=代码/数据/种子/评测脚本齐备
- impact 影响力：1=影响限于单一小场景；3=子领域稳定采用；5=顶会/顶刊或广泛复用为基线
- timeliness 时效性：同时考虑发表新颖度与当前相关性；1=陈旧且被取代；3=经典参照；5=近一年新作且切中热点

请客观打分，不要全给满分，并在 score_reasons 中逐项给出简短依据。内容要有深度、有细节、有批判性，不是宣传稿。"""


def _extract_text(stdout):
    """兼容 CLI 的 JSON 消息流与 OpenAI-compatible 接口返回的纯文本。"""
    if not isinstance(stdout, str):
        return ""
    try:
        data = json.loads(stdout)
    except json.JSONDecodeError:
        return stdout.strip()
    if isinstance(data, str):
        return data.strip()
    if not isinstance(data, list):
        return stdout.strip()
    chunks = []
    for msg in data:
        if isinstance(msg, dict) and msg.get("role") == "assistant":
            for content in msg.get("content", []):
                if isinstance(content, dict) and content.get("type") in ("output_text", "text"):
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
    """把模型输出映射到受控词表，避免同义标签分裂。"""
    aliases = {}
    for entry in vocab or []:
        if isinstance(entry, str):
            names = [entry]
        elif isinstance(entry, dict) and entry.get("name"):
            names = [entry["name"]] + list(entry.get("aliases") or [])
        else:
            continue
        for name in names:
            aliases[str(name).strip().lower()] = names[0].strip()
    tags = []
    for tag in raw or []:
        name = aliases.get(str(tag).strip().lower())
        if name and name not in tags:
            tags.append(name)
    if tags:
        return tags[:3]
    fallback = "智能体基础" if "智能体基础" in aliases else (aliases.get("人工智能前沿") or "智能体基础")
    return [fallback]


def _llm_config():
    cfg = storage.load_settings()
    llm = dict(cfg.get("llm") or {})
    llm.setdefault("provider", "cli")
    # 兼容旧版顶层 codebuddy_cli 配置
    llm.setdefault("cli", cfg.get("codebuddy_cli") or "codebuddy")
    return llm


def _call_cli(cli, prompt, model=None, fallback=None):
    args = [cli, "-p", "--output-format", "json"]
    if model:
        args += ["--model", model]
    if fallback:
        args += ["--fallback-model", fallback]
    args.append(prompt)
    return subprocess.run(args, capture_output=True, text=True, timeout=420)


def _call_openai(llm, prompt, model):
    """调用 OpenAI-compatible /chat/completions（仅用标准库，密钥不落盘）。"""
    api_base = (llm.get("api_base") or "https://api.openai.com/v1").rstrip("/")
    env_name = llm.get("api_key_env") or "OPENAI_API_KEY"
    api_key = os.environ.get(env_name, "").strip()
    if not api_key:
        raise RuntimeError("未设置环境变量 %s" % env_name)
    payload = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.3,
    }).encode("utf-8")
    req = urllib.request.Request(
        api_base + "/chat/completions",
        data=payload,
        method="POST",
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + api_key},
    )
    with urllib.request.urlopen(req, timeout=300) as resp:
        data = json.loads(resp.read().decode("utf-8", "replace"))
    return data["choices"][0]["message"]["content"]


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


def _generate_json(prompt):
    """按配置的 provider 调用模型，失败或输出异常时用 fallback 重试一次。"""
    llm = _llm_config()
    provider = str(llm.get("provider") or "cli").lower()
    if provider == "cli":
        cli = llm.get("cli") or "codebuddy"
        primary = llm.get("cli_model") or DEFAULT_CLI_MODEL
        fallback = llm.get("cli_fallback_model") or DEFAULT_CLI_FALLBACK
        proc = _call_cli(cli, prompt, primary, fallback)
        try:
            if proc.returncode != 0:
                raise RuntimeError("codebuddy failed: " + proc.stderr[:300])
            return _parse_output(proc.stdout)
        except Exception:
            proc = _call_cli(cli, prompt, fallback)
            if proc.returncode != 0:
                raise RuntimeError("codebuddy fallback failed: " + proc.stderr[:300])
            return _parse_output(proc.stdout)
    if provider == "openai":
        primary = llm.get("model") or DEFAULT_OPENAI_MODEL
        fallback = llm.get("fallback_model") or ""
        try:
            return _parse_output(_call_openai(llm, prompt, primary))
        except Exception:
            if not fallback:
                raise
            return _parse_output(_call_openai(llm, prompt, fallback))
    raise ValueError("不支持的 llm.provider: %s（可选 cli / openai）" % provider)


def fetch_fulltext(paper, max_chars=12000):
    """抓取 arXiv HTML 全文并清洗成纯文本；失败时返回空串，退回摘要写作。"""
    arxiv_id = storage.canonical_id(paper.get("id", "")) or paper.get("id", "")
    if not re.fullmatch(r"\d{4}\.\d{4,5}", arxiv_id):
        return "", "abstract"
    for url in ("https://arxiv.org/html/" + arxiv_id, "https://arxiv.org/html/" + arxiv_id + "v1"):
        try:
            resp = requests.get(url, timeout=15, headers={"User-Agent": "ai-frontiers-report/2.1"})
            if not resp.ok or len(resp.text) < 2000:
                continue
            text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", resp.text, flags=re.S | re.I)
            text = re.sub(r"<[^>]+>", " ", text)
            text = re.sub(r"&nbsp;|&#160;", " ", text)
            text = re.sub(r"&amp;", "&", text)
            text = re.sub(r"\s+", " ", text).strip()
            if len(text) > max_chars:
                text = text[:max_chars] + " …（全文节选已截断）"
            return text, "arxiv_html"
        except Exception:
            continue
    return "", "abstract"


def generate(paper, topics=None):
    topics = topics or {}
    vocab = topics.get("tag_vocabulary") or topics.get("focus_areas") or ["Agent"]
    vocab_labels = [
        e["name"] if isinstance(e, dict) and e.get("name") else str(e)
        for e in vocab
    ]
    fulltext, fulltext_source = fetch_fulltext(paper)
    prompt = PROMPT.format(
        title=paper["title"],
        authors=", ".join(paper.get("authors", [])[:5]),
        abstract=paper.get("abstract", "")[:3000],
        fulltext=fulltext,
        url=paper.get("url", ""),
        tag_vocabulary="、".join(vocab_labels),
    )
    parsed = _generate_json(prompt)
    scores = normalize_scores(parsed.get("scores"))
    # 空 JSON 或半成品输出不能再被当成有效解析写入，否则前端只剩评分
    missing = [k for k in ("oneline", "background", "method") if not str(parsed.get(k) or "").strip()]
    if scores is None or missing:
        raise ValueError("模型输出缺少必要内容或有效评分：" + ", ".join(missing or ["scores"]))
    anchors = parsed.get("claim_anchors") or []
    anchors = [a for a in anchors if isinstance(a, dict) and a.get("claim") and a.get("anchor")][:10]
    item = {
        "id": "paper-" + paper["id"].replace("/", "-"),
        "canonical_id": storage.canonical_id(paper["id"]),
        "type": "paper",
        "title": paper["title"],
        "source": "arXiv:" + ", ".join(paper.get("categories", [])[:2]),
        "authors": paper.get("authors", [])[:5],
        "published": paper.get("published", ""),
        "url": paper.get("url", ""),
        "journal_ref": paper.get("journal_ref", ""),
        "cited_by": paper.get("cited_by", 0),
        "impact": scores["impact"],
        "scores": scores,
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
        "score_reasons": parsed.get("score_reasons") or {},
        "claim_anchors": anchors,
        "fulltext_based": fulltext_source == "arxiv_html",
        "fulltext_source": fulltext_source,
        "tags": _normalize_tags(parsed.get("tags"), vocab),
        "verification": "auto",
        "metadata_source": "arXiv API",
        "generated_at": datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d"),
    }
    item["reading_time"] = storage.estimate_reading_time(item)
    return item


BLIND_PROMPT = """你是独立的论文评审员。请只依据下方元数据、摘要与全文节选，对论文做 6 维独立评分。
不要参考任何已写好的中文解析，避免自评自证。

标题：{title}
作者：{authors}
摘要：{abstract}
全文节选：{fulltext}
已知发表信息：{journal_ref}

请严格输出一个 JSON 对象：
{{"scores": {{"importance": 4, "practicality": 3, "readability": 4, "reproducibility": 3, "impact": 4, "timeliness": 5}},
  "score_reasons": {{"importance": "依据…", "practicality": "依据…", "readability": "依据…", "reproducibility": "依据…", "impact": "依据…", "timeliness": "依据…"}},
  "note": "impact 使用真实 venue/引用代理；readability 仅按原文可读性评估，非解析质量"}}

评分锚点：重要性 1=增量/5=新范式；实用性 1=纯理论/5=可直接用；可读性 1=难懂/5=清晰；
可复现性 1=无代码无细节/5=代码数据种子齐备；影响力 1=小场景/5=顶会顶刊或广泛复用；
时效性 1=陈旧/3=经典参照/5=近一年热点。每项 1-5 整数。"""


def generate_blind_scores(paper, topics=None):
    """独立盲评 pass：不把自写解析喂给评分者，返回 (scores, reasons)。"""
    fulltext, _ = fetch_fulltext(paper)
    prompt = BLIND_PROMPT.format(
        title=paper["title"],
        authors=", ".join(paper.get("authors", [])[:5]),
        abstract=paper.get("abstract", "")[:3000],
        fulltext=fulltext,
        journal_ref=paper.get("journal_ref") or "无",
    )
    parsed = _generate_json(prompt)
    scores = normalize_scores(parsed.get("scores"))
    if scores is None:
        raise ValueError("blind scoring 缺少有效 6 维评分")
    return scores, parsed.get("score_reasons") or {}


if __name__ == "__main__":
    print(json.dumps(generate({"id": "test", "title": "Test", "abstract": "test", "authors": [], "url": ""}), ensure_ascii=False, indent=2))
