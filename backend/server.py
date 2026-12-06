"""轻量 HTTP 服务：API + 静态文件。仅监听 127.0.0.1，供 Tailscale Funnel 代理。"""
import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import storage


class Handler(BaseHTTPRequestHandler):
    def _json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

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
        body = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"

        if path == "/api/reports":
            return self._json(storage.list_reports())
        if path == "/api/topics":
            return self._json(storage.get_topics())
        if path == "/api/catalog":
            return self._json(storage.all_items())
        if path == "/api/leaderboard":
            query = parse_qs(parsed.query)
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
            return self._json(storage.category_items(parse_qs(parsed.query).get("name", [""])[0]))
        if path == "/api/stats":
            return self._json(storage.stats())
        if path == "/api/special-reports":
            return self._json(storage.special_reports())
        if path.startswith("/api/report"):
            parts = path.split("/")
            candidate = parts[2] if len(parts) > 2 else ""
            if candidate and all(c.isdigit() or c == "-" for c in candidate):
                date = candidate
            else:
                date = parse_qs(parsed.query).get("date", [""])[0]
            report = storage.load_report(date)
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
