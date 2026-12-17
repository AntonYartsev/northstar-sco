"""Northstar read-only report adapter. Local-only by default.
Hosted mode requires explicit host allowlist and trusted HTTPS ingress.
"""
import argparse
import mimetypes
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from native_report import read_native_report
from reports import csv_bytes, json_bytes, render_html
from operations import PREFIX, BadQuery, read_operation

SITE = Path(__file__).resolve().parents[1] / "northstar" / "site"
STATIC = frozenset(("index.html", "app.js", "evolution-data.js", "evolution-preview.js",
    "locales.js", "localization.js", "locations-source.js", "styles.css",
    "us-state-boundaries.js", "warehouse-hierarchy.js", "supplier-report.js", "operations.js", "connection.js", "supplier-selection.js"))
API = "/api/hr/v1/analytics/supplier-report"
CSV_API = API + ".csv"

class LocalHTTPServer(HTTPServer):
    # Keep request handling serial; allow browser asset connection bursts.
    request_queue_size = 64

def handler(provider=read_native_report, site=SITE, operation_provider=read_operation, allowed_hosts=None):
    # Exact Host header matching; never trust X-Forwarded-Host.
    hosts = frozenset(h.lower() for h in allowed_hosts) if allowed_hosts is not None else None
    class Handler(BaseHTTPRequestHandler):
        timeout = 15
        def log_message(self, *args):
            pass
        def send_body(self, status, content_type, body):
            self.send_response(status)
            if status == 405:
                self.send_header("Allow", "GET")
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Frame-Options", "SAMEORIGIN")
            self.end_headers()
            self.wfile.write(body)
        def do_POST(self):
            self.send_body(405, "text/plain", b"Method not allowed")
        do_PUT = do_PATCH = do_DELETE = do_POST
        def do_GET(self):
            accepted = hosts if hosts is not None else frozenset((f"127.0.0.1:{self.server.server_port}",))
            if (self.headers.get("Host") or "").lower() not in accepted:
                self.send_body(400, "text/plain", b"Invalid host")
                return
            if self.headers.get("Sec-Fetch-Site") == "cross-site":
                self.send_body(403, "text/plain", b"Cross-site requests unavailable")
                return
            path = self.path.split("?", 1)[0]
            if path.startswith(PREFIX):
                try:
                    code, body = operation_provider(path, self.path.partition("?")[2])
                    self.send_body(code, "application/json; charset=utf-8", json_bytes(body))
                except BadQuery:
                    self.send_body(400, "application/json; charset=utf-8", b'{"status":"invalid"}')
                except (ValueError, RuntimeError, OSError, KeyError, TypeError, OverflowError):
                    self.send_body(503, "application/json; charset=utf-8", b'{"status":"unavailable","message":"Native SCO operation unavailable; no fallback values"}')
                return
            if path in (API, CSV_API, "/supplier-report.html"):
                try:
                    report = provider()
                    if report["mode"] != "native":
                        raise ValueError("unexpected report mode")
                    if path == API:
                        self.send_body(200, "application/json; charset=utf-8", json_bytes(report))
                    elif path == CSV_API:
                        self.send_body(200, "text/csv; charset=utf-8", csv_bytes(report))
                    else:
                        self.send_body(200, "text/html; charset=utf-8", render_html(report).encode("utf-8"))
                except (ValueError, RuntimeError, OSError, KeyError, TypeError):
                    self.send_body(503, "application/json; charset=utf-8", b'{"status":"unavailable","message":"Native SCO report unavailable; no fallback metrics"}')
                return
            name = "index.html" if path == "/" else path[1:]
            if name not in STATIC:
                self.send_body(404, "text/plain", b"Not found")
                return
            try:
                file = site / name
                if file.is_symlink():
                    raise OSError("unexpected symbolic link")
                data = file.read_bytes()
            except OSError:
                self.send_body(404, "text/plain", b"Not found")
                return
            self.send_body(200, mimetypes.guess_type(name)[0] or "application/octet-stream", data)
    return Handler

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, default=8515)
    p.add_argument("--hosted", action="store_true", help="Explicitly enable pod-network binding behind trusted HTTPS ingress")
    args = p.parse_args()
    raw_hosts = os.environ.get("HR_NORTHSTAR_ALLOWED_HOSTS", "")
    if args.hosted:
        entries = [h.strip().lower() for h in raw_hosts.split(",")]
        if any(not h or h == "*" or "/" in h or " " in h or "@" in h for h in entries):
            p.error("hosted mode requires explicit comma-separated HR_NORTHSTAR_ALLOWED_HOSTS (no wildcards)")
        bind = os.environ.get("HR_NORTHSTAR_BIND", "0.0.0.0")
        if bind not in ("0.0.0.0", "127.0.0.1"):
            p.error("HR_NORTHSTAR_BIND must be 0.0.0.0 or 127.0.0.1")
        allowed = entries
    else:
        if raw_hosts or os.environ.get("HR_NORTHSTAR_BIND"):
            p.error("host/bind environment settings require --hosted")
        bind, allowed = "127.0.0.1", None
    with LocalHTTPServer((bind, args.port), handler(allowed_hosts=allowed)) as server:
        print(f"Northstar adapter listening on {bind}:{server.server_port} ({'hosted' if args.hosted else 'local'} mode)", flush=True)
        server.serve_forever()
