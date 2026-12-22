"""数字核对：检查 findings 中的数值是否出现在 arXiv 全文/摘要中（人工复核辅助）。"""
import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))
import storage
import report_generator

NUM_RE = re.compile(r"\d+(?:[.,]\d+)?%?")


def check_item(item, text):
    findings = item.get("findings") or []
    numbers = set()
    for finding in findings:
        numbers.update(NUM_RE.findall(str(finding)))
    haystack = text or " ".join([item.get("title", ""), item.get("oneline", ""), " ".join(findings)])
    missing = sorted(n for n in numbers if n not in haystack)
    return len(numbers), missing


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--url", action="store_true", help="尝试在线抓取全文（默认只用本地字段）")
    args = parser.parse_args()
    items = storage.all_items()[: args.limit]
    for item in items:
        text = ""
        if args.url:
            text, _ = report_generator.fetch_fulltext(item)
        total, missing = check_item(item, text)
        anchors = item.get("claim_anchors") or []
        print("%s | 数字 %d 个 | 未命中 %d | 锚点 %d | %s" % (
            item.get("id"), total, len(missing), len(anchors), item.get("title", "")[:50]
        ))
        if missing:
            print("   未命中（需人工复核）:", ", ".join(missing[:12]))


if __name__ == "__main__":
    main()
