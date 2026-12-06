"""从 arXiv 抓取与 Agent 相关的最新论文（仅用 requests + 标准库）。"""
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))
import storage

ATOM = "{http://www.w3.org/2005/Atom}"
ARXIV_API = "http://export.arxiv.org/api/query"


def build_query(topics):
    cfg = topics.get("arxiv", {})
    cats = cfg.get("categories") or ["cs.AI"]
    kws = cfg.get("keywords") or ["agent"]
    cat_part = " OR ".join("cat:" + c for c in cats)
    kw_part = " OR ".join('all:"%s"' % k for k in kws)
    return "(%s) AND (%s)" % (cat_part, kw_part)


def fetch(topics=None):
    topics = topics or storage.get_topics()
    cfg = topics.get("arxiv", {})
    params = {
        "search_query": build_query(topics),
        "start": 0,
        "max_results": max(10, int(cfg.get("max_papers_per_day", 3)) * 5),
        "sortBy": cfg.get("sort_by", "submittedDate"),
        "sortOrder": "descending",
    }
    resp = requests.get(ARXIV_API, params=params, timeout=40)
    resp.raise_for_status()
    root = ET.fromstring(resp.text)
    papers = []
    for entry in root.findall(ATOM + "entry"):
        title = " ".join(entry.findtext(ATOM + "title", default="").split())
        abstract = " ".join(entry.findtext(ATOM + "summary", default="").split())
        published = entry.findtext(ATOM + "published", default="")[:10]
        link = ""
        for candidate in entry.findall(ATOM + "link"):
            if candidate.get("rel") == "alternate":
                link = candidate.get("href", "")
                break
        paper_id = entry.findtext(ATOM + "id", default="").rsplit("/", 1)[-1]
        authors = [a.findtext(ATOM + "name", default="") for a in entry.findall(ATOM + "author")]
        papers.append({
            "id": paper_id,
            "title": title,
            "abstract": abstract,
            "authors": authors,
            "published": published,
            "url": link,
            "categories": [c.get("term", "") for c in entry.findall(ATOM + "category")],
        })
    return filter_papers(papers, topics)


def filter_papers(papers, topics):
    cfg = topics.get("arxiv", {})
    kws = [k.lower() for k in cfg.get("keywords", [])]
    excl = [k.lower() for k in cfg.get("exclude_keywords", [])]
    scored = []
    for paper in papers:
        text = (paper["title"] + " " + paper["abstract"]).lower()
        if any(k in text for k in excl):
            continue
        paper["score"] = sum(1 for k in kws if k in text)
        scored.append(paper)
    scored.sort(key=lambda p: p["published"], reverse=True)
    scored.sort(key=lambda p: p["score"], reverse=True)
    return scored[: max(1, int(cfg.get("max_papers_per_day", 3)))]


if __name__ == "__main__":
    for paper in fetch():
        print(paper["id"], paper["score"], paper["title"][:80])
