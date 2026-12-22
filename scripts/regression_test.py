"""回归测试：规范去重、标签归一化、评分完整性与导出一致性（不依赖网络）。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))
import storage
import arxiv_fetch
import export_report

checks = []


def check(name, ok, detail=""):
    checks.append((name, bool(ok), detail))


items = storage.all_items()
check("catalog 按规范编号唯一", len(items) == len({i["canonical_id"] for i in items}),
      "%d items / %d canonical" % (len(items), len({i["canonical_id"] for i in items})))
check("统计口径与 catalog 一致", storage.stats()["total_papers"] == len(items))
check("评分 6 维齐全", all(set(storage.DIMENSIONS) <= set(i["scores"]) for i in items))
check("标签已归一化", all(all(t in storage.tag_alias_map().values() for t in i["tags"]) for i in items))
check("reading_time 在 3-12 分钟", all(3 <= i["reading_time"] <= 12 for i in items))

seen = {storage.canonical_id(i) for i in items}
papers = [
    {"id": "2612.30897v1", "title": "dup", "abstract": "agent", "authors": ["A"], "categories": ["cs.AI"], "score": 9},
    {"id": "2612.30897v2", "title": "dup2", "abstract": "agent", "authors": ["B"], "categories": ["cs.AI"], "score": 8},
]
taken = arxiv_fetch._take(papers, seen, set(), 2, False)
check("历史编号（含不同版本）零重复入选", all(storage.canonical_id(p) not in seen for p in taken),
      "taken=%d" % len(taken))
check("同批候选按规范编号去重", len({storage.canonical_id(p) for p in taken}) == len(taken))

expected = set()
for item in items:
    base = "%s-%s" % (item["date"], export_report.slugify(item["title"]))
    for ext in ("md", "html", "pdf"):
        expected.add(Path("doc") / export_report.classify_topic(item) / item["date"][:7] / (base + "." + ext))
actual = set(Path("doc").rglob("*.*"))
check("doc 导出与权威解析一一对应", actual == expected,
      "files=%d expected=%d" % (len(actual), len(expected)))

for name, ok, detail in checks:
    print(("PASS " if ok else "FAIL ") + name + (" | " + detail if detail else ""))
sys.exit(0 if all(ok for _, ok, _ in checks) else 1)
