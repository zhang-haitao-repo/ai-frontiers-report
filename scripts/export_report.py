"""把某日报告导出为 MD / HTML / PDF，按 年/月/日期 分类存入 doc/。"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
import storage

DIM_LABELS = {
    "importance": "重要性",
    "practicality": "实用性",
    "readability": "可读性",
    "reproducibility": "可复现性",
    "impact": "影响力",
    "timeliness": "时效性",
}


def build_md(report):
    lines = ["# AI Frontiers Report · " + report.get("date", ""), ""]
    lines.append("> " + report.get("summary", ""))
    lines.append("")
    lines.append("| 维度 | 满分 |")
    lines.append("|---|---|")
    for key, label in DIM_LABELS.items():
        lines.append("| %s | 5 |" % label)
    lines.append("| 总分 | 30 |")
    lines.append("")
    for idx, item in enumerate(report.get("items", []), 1):
        scores = item.get("scores") or {}
        lines.append("## %d. %s" % (idx, item.get("title", "")))
        lines.append("")
        lines.append("| " + " | ".join(DIM_LABELS.values()) + " | 总分 |")
        lines.append("|" + "---|" * (len(DIM_LABELS) + 1))
        lines.append("| " + " | ".join(str(scores.get(k, 0)) for k in DIM_LABELS) + " | **%s/30** |" % scores.get("total", 0))
        lines.append("")
        lines.append("**一句话**：" + item.get("oneline", ""))
        lines.append("")
        for heading, key in [
            ("背景与来龙去脉", "background"),
            ("核心思路", "core_idea"),
            ("方法详解", "method"),
            ("实验设置", "experiment"),
        ]:
            if item.get(key):
                lines.append("### " + heading)
                lines.append(item.get(key, ""))
                lines.append("")
        lines.append("### 关键结论")
        for finding in item.get("findings") or []:
            lines.append("- " + finding)
        lines.append("")
        for heading, key in [
            ("局限与争议", "limitations"),
            ("与已有工作的关系", "relation"),
            ("一句话解读", "takeaway"),
            ("给普通用户的建议", "practice_user"),
            ("给开发者的建议", "practice_dev"),
        ]:
            if item.get(key):
                lines.append("### " + heading)
                lines.append(item.get(key, ""))
                lines.append("")
        if item.get("url"):
            lines.append("[阅读原文](%s)" % item["url"])
        lines.append("")
        lines.append("---")
        lines.append("")
    return "\n".join(lines)


HTML_TPL = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>AI Frontiers Report · __DATE__</title>
<style>
:root{--bg:#f1f5f9;--surface:#fff;--text:#0f172a;--muted:#64748b;--border:#e2e8f0;--accent:#4f46e5;--accent2:#06b6d4;--soft:#eef2ff}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font-family:-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;line-height:1.75}
.wrap{max-width:860px;margin:0 auto;padding:40px 24px 64px}
header{border-bottom:1px solid var(--border);padding-bottom:24px;margin-bottom:32px}
.kicker{font-size:11px;letter-spacing:2px;color:var(--accent);font-weight:700}
h1{font-size:30px;margin:8px 0 12px;letter-spacing:-.5px}
.summary{color:var(--muted);font-size:15px}
article{background:var(--surface);border:1px solid var(--border);border-radius:14px;padding:26px;margin-bottom:22px;box-shadow:0 8px 28px rgba(15,23,42,.05)}
.num{font-size:11px;color:var(--accent);font-weight:700;letter-spacing:1px}
h2{font-size:20px;margin:6px 0 14px;line-height:1.4}
table{border-collapse:collapse;width:100%;font-size:12px;margin:14px 0}
th,td{border:1px solid var(--border);padding:6px 8px;text-align:center}
th{background:var(--soft);color:var(--accent)}
.oneline{font-size:15px;color:var(--accent);font-weight:600}
h3{font-size:13px;color:var(--accent);letter-spacing:1px;margin:22px 0 8px;text-transform:uppercase}
p,li{font-size:14px;color:#334155}
a{color:var(--accent)}
footer{text-align:center;color:var(--muted);font-size:11px;margin-top:40px}
@media print{body{background:#fff}article{box-shadow:none;break-inside:avoid}}
</style></head><body><div class="wrap">
<header><div class="kicker">AI FRONTIERS REPORT</div><h1>__DATE__ 研究报告</h1><p class="summary">__SUMMARY__</p></header>
__ARTICLES__
<footer>AI Frontiers Report · 自动生成的中文深度解析 · 6 维评分</footer>
</div></body></html>"""


SECTION_FIELDS = [
    ("背景与来龙去脉", "background"), ("核心思路", "core_idea"),
    ("方法详解", "method"), ("实验设置", "experiment"),
    ("关键结论", "findings"), ("局限与争议", "limitations"),
    ("与已有工作的关系", "relation"), ("一句话解读", "takeaway"),
    ("给普通用户的建议", "practice_user"), ("给开发者的建议", "practice_dev"),
]


def _section_html(heading, item, key):
    if key == "findings":
        values = item.get("findings") or []
        if not values:
            return ""
        return "<h3>%s</h3><ul>%s</ul>" % (heading, "".join("<li>%s</li>" % _esc(v) for v in values))
    value = item.get(key, "")
    if not value:
        return ""
    return "<h3>%s</h3><p>%s</p>" % (heading, _esc(value))


def build_html(report):
    articles = []
    for idx, item in enumerate(report.get("items", []), 1):
        scores = item.get("scores") or {}
        score_cells = "".join("<td>%s</td>" % scores.get(k, 0) for k in DIM_LABELS)
        sections = "".join(_section_html(heading, item, key) for heading, key in SECTION_FIELDS)
        articles.append("""
<article>
  <div class="num">PAPER %02d</div>
  <h2>%s</h2>
  <table><tr>%s<th>总分</th></tr><tr>%s<td><b>%s/30</b></td></tr></table>
  <p class="oneline">%s</p>
  %s
  <p><a href="%s" target="_blank">阅读原文 ↗</a></p>
</article>""" % (
            idx,
            _esc(item.get("title", "")),
            "".join("<th>%s</th>" % l for l in DIM_LABELS.values()),
            score_cells,
            scores.get("total", 0),
            _esc(item.get("oneline", "")),
            sections,
            _esc(item.get("url", "")),
        ))
    return HTML_TPL.replace("__DATE__", _esc(report.get("date", ""))) \
        .replace("__SUMMARY__", _esc(report.get("summary", ""))) \
        .replace("__ARTICLES__", "\n".join(articles))


def _esc(s):
    return str(s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


CJK_FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf",
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/System/Library/Fonts/PingFang.ttc",
)


def _find_cjk_font(configured=None):
    """优先使用配置字体，否则自动探测常见中文字体；找不到时 PDF 退回 Helvetica。"""
    candidates = ([configured] if configured else []) + list(CJK_FONT_CANDIDATES)
    for path in candidates:
        if path and Path(path).is_file():
            return path
    return ""


def build_pdf(report, font_path, out_path):
    from fpdf import FPDF
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=16)
    pdf.add_page()
    font = "Helvetica"
    if font_path and Path(font_path).is_file():
        pdf.add_font("CJK", "", font_path)
        font = "CJK"

    def write(text, size, height=5):
        pdf.set_font(font, size=size)
        pdf.multi_cell(0, height, str(text), new_x="LMARGIN", new_y="NEXT")

    write("AI Frontiers Report " + report.get("date", ""), 18, 9)
    write(report.get("summary", ""), 10)
    pdf.ln(3)
    for idx, item in enumerate(report.get("items", []), 1):
        if pdf.get_y() > 235:
            pdf.add_page()
        write("%d. %s" % (idx, item.get("title", "")), 14, 7)
        scores = item.get("scores") or {}
        line = "  ".join("%s:%s" % (DIM_LABELS[k], scores.get(k, 0)) for k in DIM_LABELS)
        write(line + "  Total:%s/30" % scores.get("total", 0), 9)
        write("一句话", 11)
        write(item.get("oneline", ""), 10)
        for label, key in [
            ("背景与来龙去脉", "background"), ("核心思路", "core_idea"),
            ("方法详解", "method"), ("实验设置", "experiment"),
        ]:
            text = item.get(key, "")
            if text:
                write(label, 11)
                write(text, 10)
        findings = item.get("findings") or []
        if findings:
            write("关键结论", 11)
            for finding in findings:
                write("- " + finding, 10)
        for label, key in [
            ("局限与争议", "limitations"), ("与已有工作的关系", "relation"),
            ("一句话解读", "takeaway"), ("给普通用户的建议", "practice_user"),
            ("给开发者的建议", "practice_dev"),
        ]:
            text = item.get(key, "")
            if text:
                write(label, 11)
                write(text, 10)
        if item.get("url"):
            write("原文: " + item["url"], 8, 4)
        pdf.ln(4)
    pdf.output(str(out_path))


# 按论文内容主题分类，命中即归类（顺序即优先级）
TOPIC_RULES = [
    ("记忆与学习", ["memory", "记忆", "learn", "学习", "reinforcement", "强化", "experience", "经验", "continual"]),
    ("多智能体协作", ["multi-agent", "多智能体", "collaborat", "协作", "communication", "通信", "team", "团队"]),
    ("工具与执行", ["tool", "工具", "api", "agentic phone", "手机", "device", "端侧", "computer use", "execution", "执行", "workflow"]),
    ("感知与多模态", ["perception", "感知", "vision", "视觉", "3d", "geometric", "几何", "multimodal", "多模态", "image", "图像"]),
    ("规划与推理", ["planning", "规划", "reasoning", "推理", "think", "思考", "search", "搜索", "decision", "决策"]),
    ("评测与基准", ["benchmark", "评测", "evaluation", "评估", "safety", "安全", "reproduc", "可复现"]),
]


def classify_topic(item):
    text = " ".join([
        item.get("title", ""),
        " ".join(item.get("tags") or []),
        item.get("oneline", ""),
        (item.get("abstract") or "")[:400],
    ]).lower()
    for category, keywords in TOPIC_RULES:
        if any(kw in text for kw in keywords):
            return category
    return "综合前沿"


def slugify(title, max_words=7):
    words = re.findall(r"[a-zA-Z0-9]+", title.lower())
    return "-".join(words[:max_words]) or "report"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("date", help="报告日期 YYYY-MM-DD")
    args = parser.parse_args()
    report = storage.load_report(args.date)
    if not report:
        raise SystemExit("找不到报告: " + args.date)
    cfg = storage.load_settings().get("export", {})
    doc_root = ROOT / cfg.get("doc_dir", "doc")
    month = args.date[:7]
    font_path = _find_cjk_font(cfg.get("font"))
    exported = 0
    for item in report.get("items", []):
        # 规范去重：同一论文只导出最新一份解析，重跑覆盖而非按日堆积重复文件
        if item.get("canonical") is False or item.get("duplicate_of"):
            continue
        category = classify_topic(item)
        report_date = item.get("last_seen") or item.get("date") or args.date
        # 用规范日期而非运行日期命名，重跑同一篇论文会覆盖而不是堆积副本
        base = "%s-%s" % (report_date, slugify(item.get("title", "")))
        target = doc_root / category / report_date[:7]
        target.mkdir(parents=True, exist_ok=True)
        single = dict(report)
        single["items"] = [item]
        single["date"] = report_date
        single["summary"] = item.get("oneline", report.get("summary", ""))
        (target / (base + ".md")).write_text(build_md(single), encoding="utf-8")
        (target / (base + ".html")).write_text(build_html(single), encoding="utf-8")
        build_pdf(single, font_path, target / (base + ".pdf"))
        exported += 1
        print("导出:", target / base)
    print("本次导出 %d 篇唯一论文" % exported)


if __name__ == "__main__":
    main()
