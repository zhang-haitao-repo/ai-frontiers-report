"""轻量 HTTP 服务：API + 静态文件。仅监听 127.0.0.1，供 Tailscale Funnel 代理。"""
import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import storage


API_DOCS = {
    "name": "AI Frontiers Report API",
    "version": "2.1",
    "description": "Agent 领域论文中文深度解析；按 arXiv 规范编号去重，统计基于唯一论文。",
    "endpoints": [
        {"path": "/api/reports", "desc": "日报列表（日期、摘要、条目数）"},
        {"path": "/api/report?date=YYYY-MM-DD", "desc": "单日报告；条目带 canonical / duplicate_of 标记"},
        {"path": "/api/catalog", "desc": "规范去重后的全部论文，含版本历史 alternate_analyses 与 provenance"},
        {"path": "/api/paper/<id>", "desc": "单篇规范解析（支持精确 id 或 arXiv 编号），含 BibTeX 与深链"},
        {"path": "/api/bibtex/<id>", "desc": "单篇 BibTeX 文本（text/plain）"},
        {"path": "/api/search?q=<keyword>", "desc": "全文检索（含解析正文）"},
        {"path": "/api/stats", "desc": "全局统计（基于规范去重论文；trend 为每日首次收录）"},
        {"path": "/api/topics", "desc": "选题配置、受控词表、评分 rubric 与溯源声明"},
        {"path": "/api/categories", "desc": "按规范标签聚合的分类"},
        {"path": "/api/category?name=<tag>", "desc": "某标签下的全部解析"},
        {"path": "/api/leaderboard?sort=total&period=all&limit=100", "desc": "按维度排行"},
        {"path": "/api/special-reports", "desc": "专题报告"},
        {"path": "/api/feed.xml", "desc": "RSS 2.0 订阅（application/rss+xml）"},
        {"path": "/api/docs", "desc": "本 API 说明"},
    ],
    "provenance": storage.PROVENANCE_DISCLAIMER,
}


class Handler(BaseHTTPRequestHandler):
    def _send(self, body, ctype, status=200, cache="no-store"):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data, status=200):
        self._send(json.dumps(data, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8", status)

    def _text(self, text, ctype="text/plain; charset=utf-8"):
        self._send(text.encode("utf-8"), ctype)

    def _file(self, rel):
        base = storage.frontend_dir().resolve()
        target = (base / rel).resolve()
        if base not in target.parents and target != base:
            return self._json({"error": "forbidden"}, 403)
        if not target.is_file():
            target = base / "index.html"
        ctype, _ = mimetypes.guess_type(str(target))
        ctype = ctype or "application/octet-stream"
        if ctype.startswith("text/"):
            ctype += "; charset=utf-8"
        self._send(target.read_bytes(), ctype)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        query = parse_qs(parsed.query)

        if path == "/api/reports":
            return self._json(storage.list_reports())
        if path == "/api/topics":
            return self._json(storage.get_topics())
        if path == "/api/catalog":
            return self._json(storage.all_items())
        if path == "/api/stats":
            return self._json(storage.stats())
        if path == "/api/search":
            return self._json(storage.search(query.get("q", [""])[0], query.get("limit", ["50"])[0]))
        if path == "/api/feed.xml":
            base_url = storage.public_base_url(
                self.headers.get("Host"),
                self.headers.get("X-Forwarded-Proto"),
            )
            return self._text(
                storage.rss_feed(query.get("limit", ["30"])[0], base_url=base_url),
                "application/rss+xml; charset=utf-8",
            )
        if path == "/api/docs":
            return self._json(API_DOCS)
        if path == "/api/leaderboard":
            try:
                limit = int(query.get("limit", ["100"])[0])
            except ValueError:
                limit = 100
            return self._json(storage.leaderboard(
                sort=query.get("sort", ["total"])[0],
                period=query.get("period", ["all"])[0],
                limit=limit,
            ))
        if path == "/api/categories":
            return self._json(storage.categories())
        if path == "/api/category":
            return self._json(storage.category_items(query.get("name", [""])[0]))
        if path == "/api/special-reports":
            return self._json(storage.special_reports())
        if path.startswith("/api/paper/"):
            pid = path[len("/api/paper/"):]
            item = storage.paper_by_id(pid)
            if not item:
                return self._json({"error": "not found"}, 404)
            return self._json({**item, "bibtex": storage.bibtex(item)})
        if path.startswith("/api/bibtex/"):
            item = storage.paper_by_id(path[len("/api/bibtex/"):])
            if not item:
                return self._json({"error": "not found"}, 404)
            return self._text(storage.bibtex(item))
        if path.startswith("/api/report"):
            parts = path.split("/")
            candidate = parts[2] if len(parts) > 2 else ""
            if candidate and all(c.isdigit() or c == "-" for c in candidate):
                date = candidate
            else:
                date = query.get("date", [""])[0]
            report = storage.daily_report(date)
            if report:
                return self._json(report)
            return self._json({"error": "not found"}, 404)
        if path.startswith("/api/"):
            return self._json({"error": "not found"}, 404)

        return self._file(path.lstrip("/") or "index.html")


def main():
    settings = storage.load_settings()
    host = settings.get("server", {}).get("host", "127.0.0.1")
    port = int(settings.get("server", {}).get("port", 8001))
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"serving on http://{host}:{port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
