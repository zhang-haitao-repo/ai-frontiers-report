"""评分校准框架：用人工 gold set 评估 AI 评分与人工评分的秩相关。

准备 data/gold_set.json：
[{"id": "paper-XXXX", "human_scores": {"importance": 4, ...}}]
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
import storage

DIMS = storage.DIMENSIONS


def rank(values):
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        avg = (i + j) / 2 + 1
        for k in range(i, j + 1):
            ranks[order[k]] = avg
        i = j + 1
    return ranks


def spearman(a, b):
    if len(a) < 2:
        return 0.0
    ra, rb = rank(a), rank(b)
    ma, mb = sum(ra) / len(ra), sum(rb) / len(rb)
    num = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    den = (sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb)) ** 0.5
    return round(num / den, 3) if den else 0.0


def main():
    path = ROOT / "data" / "gold_set.json"
    if not path.exists():
        print("缺少 data/gold_set.json；请按文件头说明准备 20-30 篇人工标注后重跑。")
        return
    gold = json.loads(path.read_text(encoding="utf-8"))
    catalog = {i["id"]: i for i in storage.all_items()}
    for dim in DIMS:
        ai, human = [], []
        for entry in gold:
            item = catalog.get(entry.get("id"))
            h = (entry.get("human_scores") or {}).get(dim)
            if not item or h is None:
                continue
            ai.append((item.get("scores") or {}).get(dim, 0))
            human.append(int(h))
        print("%-16s n=%2d  Spearman ρ=%s" % (dim, len(ai), spearman(ai, human)))


if __name__ == "__main__":
    main()
