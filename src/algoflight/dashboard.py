"""The local dashboard: a read-only HTTP view of `.algoflight/`.

Deliberately small and deliberately limited:

* binds to 127.0.0.1 and rejects requests whose Host header is not local
  (so a web page elsewhere cannot reach it through DNS rebinding)
* GET only; no endpoint changes state or runs a command
* serves a fixed set of static files and JSON built from recorded evidence
"""

from __future__ import annotations

import json
import re
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import __version__, api
from .build import sha256_json
from .compare import compare_records, paired_cases
from .config import Project
from .context import build_context
from .errors import AlgoFlightError
from .store import Store
from .vault import list_entries, load_entry

STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/app.css": ("app.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/charts.js": ("charts.js", "text/javascript; charset=utf-8"),
    "/logo.svg": ("logo.svg", "image/svg+xml"),
}
_LOCAL_HOSTS = re.compile(r"^(127\.0\.0\.1|localhost|\[::1\])(:\d+)?$")
_PROFILE_FILE = re.compile(r"^[A-Za-z0-9_.-]+\.html$")
_ID = re.compile(r"^[A-Za-z0-9-]+$")


def state(project: Project) -> dict:
    """Everything the overview needs in one response."""
    listing = api.list_experiments(project)
    context = build_context(project)
    profile = None
    latest = project.store_dir / "profiles" / "latest.json"
    if latest.is_file():
        try:
            profile = json.loads(latest.read_text())
        except ValueError:
            profile = None
    vault = [
        {key: entry.get(key) for key in ("id", "status", "target", "verdict", "classification", "input_bytes", "detail", "created")}
        for entry in list_entries(project)
    ]
    body = {
        "version": __version__,
        "project": project.name,
        "objective": project.objective if project.effective_mode() == "score" else "none",
        "judge": project.effective_mode(),
        "time_limit": project.time_limit,
        "ai_assistance": project.ai_policy(),
        "champion": listing["champion"],
        "next": listing["next"],
        "integrity": listing["integrity"],
        "experiments": listing["experiments"],
        "vault": vault,
        "profile": profile,
        "context": {
            "text": context["text"],
            "tokens_estimate": context["tokens_estimate"],
            "tokens_method": context["tokens_method"],
        },
    }
    body["stamp"] = sha256_json(body)[:16]
    return body


def comparison(project: Project, a: str, b: str) -> dict:
    store = Store(project.root)
    record_a, record_b = store.load_run(store.resolve(a)), store.load_run(store.resolve(b))
    result = compare_records(record_a, record_b, project.gate_alpha)
    result["pairs"] = paired_cases(record_a, record_b)
    return result


def make_handler(project: Project):
    web = resources.files("algoflight").joinpath("web")

    class Handler(BaseHTTPRequestHandler):
        server_version = "AlgoFlight"

        def log_message(self, *_args) -> None:  # keep the terminal quiet
            pass

        def _send(self, status: int, body: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; "
                "img-src 'self' data:; frame-ancestors 'none'",
            )
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _json(self, value, status: int = 200) -> None:
            self._send(status, json.dumps(value).encode("utf-8"), "application/json; charset=utf-8")

        def do_HEAD(self) -> None:
            self.do_GET()

        def do_GET(self) -> None:
            if not _LOCAL_HOSTS.match(self.headers.get("Host", "")):
                self._json({"error": "this server only answers to localhost"}, 403)
                return
            url = urlparse(self.path)
            path = url.path
            try:
                if path in STATIC:
                    name, content_type = STATIC[path]
                    self._send(200, web.joinpath(name).read_bytes(), content_type)
                elif path == "/api/state":
                    self._json(state(project))
                elif path.startswith("/api/experiment/") and _ID.match(path.rsplit("/", 1)[1]):
                    self._json(api.show(project, path.rsplit("/", 1)[1]))
                elif path == "/api/compare":
                    query = parse_qs(url.query)
                    a, b = query.get("a", [""])[0], query.get("b", [""])[0]
                    if not (_ID.match(a) and _ID.match(b)):
                        self._json({"error": "a and b must be experiment ids"}, 400)
                    else:
                        self._json(comparison(project, a, b))
                elif path.startswith("/api/vault/") and _ID.match(path.rsplit("/", 1)[1]):
                    self._json(load_entry(project, path.rsplit("/", 1)[1]))
                elif path.startswith("/profiles/") and _PROFILE_FILE.match(path.rsplit("/", 1)[1]):
                    file = project.store_dir / "profiles" / path.rsplit("/", 1)[1]
                    if file.is_file():
                        self._send(200, file.read_bytes(), "text/html; charset=utf-8")
                    else:
                        self._json({"error": "not found"}, 404)
                else:
                    self._json({"error": "not found"}, 404)
            except AlgoFlightError as exc:
                self._json({"error": str(exc)}, 404)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def _refuse(self) -> None:
            self._json({"error": "the dashboard is read-only"}, 405)

        do_POST = do_PUT = do_DELETE = do_PATCH = _refuse

    return Handler


def make_server(project: Project, port: int = 8642) -> ThreadingHTTPServer:
    server = None
    for candidate in range(port, port + 20):
        try:
            server = ThreadingHTTPServer(("127.0.0.1", candidate), make_handler(project))
            break
        except OSError:
            continue
    if server is None:
        raise AlgoFlightError(f"no free port between {port} and {port + 19}")
    server.daemon_threads = True
    return server


def serve(project: Project, port: int = 8642, open_browser: bool = True) -> int:
    server = make_server(project, port)
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    print(f"\n  AlgoFlight dashboard for {project.name}\n  {url}\n  read-only, this machine only. Ctrl-C to stop.\n")
    if open_browser:
        threading.Timer(0.3, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
    finally:
        server.server_close()
    return 0


def web_file(name: str) -> str:
    return Path(str(resources.files("algoflight").joinpath("web", name))).read_text(encoding="utf-8")
