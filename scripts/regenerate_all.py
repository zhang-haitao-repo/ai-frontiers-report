"""按新深度模板重生成所有已有论文的解析，保留原有元数据。"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))
import storage
import report_generator

# 论文的原始输入信息（标题/作者/摘要/链接），用于重新生成深度解析
PAPER_INPUTS = {
    "paper-2612.06319v1": {
        "title": "Learning to Learn Experiential Knowledge",
        "authors": ["Tong Chen", "Teng Xiao", "Mohan Cao", "Chuanyang Jin", "Faeze Brahman"],
        "url": "https://arxiv.org/abs/2612.06319v1",
        "abstract": "Language models often forget across sequences of tasks. This work proposes training a note-taking model that learns to write reusable experiential notes which are fed forward to help future tasks, using imitation learning followed by reinforcement learning with causal credit assignment.",
    },
    "paper-2612.06322v1": {
        "title": "Agentic Geometric Perception",
        "authors": ["research team"],
        "url": "https://arxiv.org/abs/2612.06322v1",
        "abstract": "This work studies equipping AI agents with geometric perception abilities, enabling them to understand 3D spatial structure and geometry from visual input to support embodied reasoning and decision making.",
    },
    "paper-2612.06285v1": {
        "title": "FireAnt: Efficient on-device agentic phone control",
        "authors": ["research team"],
        "url": "https://arxiv.org/abs/2612.06285v1",
        "abstract": "FireAnt presents an API-first approach to efficient on-device agentic phone control, enabling automated mobile task execution with reduced latency and computational cost compared to vision-only approaches.",
    },
    "memgpt-2310.08560": {
        "title": "MemGPT: Towards LLMs as Operating Systems",
        "authors": ["Charles Packer", "Sarah Wooders", "Kevin Lin", "Vivian Fang", "Ion Stoica"],
        "url": "https://arxiv.org/abs/2310.08560",
        "abstract": "MemGPT draws an analogy between LLMs and operating systems: it treats the finite context window as main memory and external storage as disk, with the LLM autonomously paging information in and out via function calls to create the illusion of unlimited context for long conversations and document analysis.",
    },
    "generative-agents-2304.03442": {
        "title": "Generative Agents: Interactive Simulacra of Human Behavior",
        "authors": ["Joon Sung Park", "Joseph C. O'Brien", "Carrie J. Cai", "Michael S. Bernstein"],
        "url": "https://arxiv.org/abs/2304.03442",
        "abstract": "Twenty-five AI agents live in a virtual town. A memory stream stores observations scored by recency, importance and relevance, and a reflection mechanism distills high-level conclusions that guide planning and believable social behavior.",
    },
    "mem0-2504.19413": {
        "title": "Mem0: Building Production-Ready AI Agents with Scalable Long-Term Memory",
        "authors": ["Chhikara", "Khant", "Aryan", "Singh", "Yadav"],
        "url": "https://arxiv.org/abs/2504.19413",
        "abstract": "Mem0 maintains long-term memory as discrete add/update/delete/no-op operations with semantic retrieval, plus a graph variant. It reports large reductions in latency and token cost versus full-context baselines on LOCOMO.",
    },
    "zep-2501.13956": {
        "title": "Zep: A Temporal Knowledge Graph Architecture for Agent Memory",
        "authors": ["Preston Rasmussen", "Pavlo Paliychuk", "Travis Ryan", "Daniel Chalef"],
        "url": "https://arxiv.org/abs/2501.13956",
        "abstract": "Zep builds a bi-temporal knowledge graph where facts carry validity intervals, enabling agents to answer questions about how facts changed over time. Its Graphiti engine blends vector, keyword and graph search.",
    },
    "a-mem-2502.12110": {
        "title": "A-MEM: Agentic Memory for LLM Agents",
        "authors": ["Wujiang Xu", "et al."],
        "url": "https://arxiv.org/abs/2502.12110",
        "abstract": "A-MEM adapts the Zettelkasten method: each memory is a structured note with keywords, tags and links; new memories trigger evolution of neighbouring notes, forming a living knowledge network that improves temporal reasoning.",
    },
}


def main():
    data = storage.data_dir()
    targets = []
    for path in sorted(data.glob("*.json")):
        if path.name == "index.json" or path.name == "special-reports.json":
            continue
        try:
            report = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        for item in report.get("items", []):
            if item.get("id") in PAPER_INPUTS:
                targets.append((path, report, item))
    print("待重生成 %d 篇" % len(targets), flush=True)
    modified = {}
    for path, report, item in targets:
        pid = item["id"]
        source = PAPER_INPUTS[pid]
        paper = {
            "id": pid.replace("paper-", ""),
            "title": source["title"],
            "authors": source["authors"],
            "url": source["url"],
            "abstract": source["abstract"],
        }
        try:
            fresh = report_generator.generate(paper)
        except Exception as exc:
            print("重生成失败:", pid, str(exc)[:200], flush=True)
            continue
        # 保留原有 id / 元数据，只替换解析内容
        fresh["id"] = pid
        fresh["source"] = item.get("source", fresh["source"])
        fresh["published"] = item.get("published", fresh["published"])
        fresh["code"] = item.get("code", "")
        fresh["scores"] = item.get("scores", fresh["scores"])
        fresh["impact"] = item.get("impact", fresh["impact"])
        item.clear()
        item.update(fresh)
        modified[path] = report
        total = sum(len(str(v)) for k, v in fresh.items() if k in ("background", "core_idea", "method", "experiment", "takeaway", "practice_user", "practice_dev", "limitations", "relation")) + sum(len(x) for x in fresh.get("findings", []))
        print("已重生成:", pid, "字数≈", total, flush=True)
    for path, report in modified.items():
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print("写回:", path.name, flush=True)


if __name__ == "__main__":
    main()
