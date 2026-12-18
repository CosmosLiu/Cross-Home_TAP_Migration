"""Run from the repository root with python -m migration_web."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import argparse
import json
import webbrowser

from .adapter import handle

STATIC = Path(__file__).with_name("static")
ASSETS = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/style.css": ("style.css", "text/css"), "/homes.svg": ("homes.svg", "image/svg+xml")}


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, content, mime="application/json"):
        if isinstance(content, dict):
            content = json.dumps(content, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path not in ASSETS:
            return self.reply(404, {})
        filename, mime = ASSETS[path]
        self.reply(200, (STATIC / filename).read_bytes(), mime)

    def do_POST(self):
        host = self.headers.get("Host")
        allowed = {f"{addr}:{self.server.server_port}" for addr in ("127.0.0.1", "localhost")}
        if host not in allowed or self.headers.get("Origin", "http://" + host) != "http://" + host:
            return self.reply(403, {})
        if self.path != "/api" or self.headers.get_content_type() != "application/json":
            return self.reply(400, {})
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 10 * 1024 * 1024:
                raise ValueError("请求大小超限")
            payload = json.loads(self.rfile.read(size))
            self.reply(200, handle(payload))
        except (UnicodeError, RecursionError, TypeError, OverflowError, KeyError, AttributeError):
            self.reply(400, {"error": "请检查输入文件的编码和字段格式"})
        except ValueError as exc:
            self.reply(400, {"error": str(exc)[:300]})


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--open", action="store_true")
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print("SRGM", url, flush=True)
        if args.open:
            webbrowser.open(url)
        server.serve_forever()


if __name__ == "__main__":
    main()
