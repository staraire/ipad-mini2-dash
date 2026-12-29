"""Lightweight local HTTP API server for receiving host pushes (tmpfs cache only)."""
import json
import os
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from PyQt6.QtCore import QObject, pyqtSignal

from .theme import THEMES

MAX_BODY_BYTES = 256 * 1024


def cache_path(filename: str) -> str:
    if os.name == "posix" and os.path.isdir("/tmp"):
        return os.path.join("/tmp", filename)
    return os.path.join(tempfile.gettempdir(), filename)


AI_CACHE_FILE = cache_path("ipad-dash-ai-usage.json")
TODO_CACHE_FILE = cache_path("ipad-dash-todos.json")
PUSHED_TODO_CACHE_FILE = cache_path("ipad-dash-pushed-todos.json")


def load_tmp_json(path: str):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def save_tmp_json(path: str, data) -> None:
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=os.path.dirname(path), delete=False
        ) as f:
            tmp = f.name
            json.dump(data, f, ensure_ascii=False)
        os.replace(tmp, path)
    except Exception:
        if tmp is not None:
            try:
                os.unlink(tmp)
            except OSError:
                pass


def load_pushed_todos(*, migrate_legacy=False):
    items = load_tmp_json(PUSHED_TODO_CACHE_FILE)
    if isinstance(items, list):
        return items
    # Older releases stored pushed lists at the path now used for MCP snapshots.
    items = load_tmp_json(TODO_CACHE_FILE)
    if not isinstance(items, list):
        return None
    if migrate_legacy:
        save_tmp_json(PUSHED_TODO_CACHE_FILE, items)
    return items


class DashApiBridge(QObject):
    """Thread-safe Qt signal bridge from HTTP worker threads to UI thread."""

    ai_usage_received = pyqtSignal(dict)
    city_change_requested = pyqtSignal(str, object, object)
    theme_change_requested = pyqtSignal(str)
    todos_received = pyqtSignal(list)


class DashApiServer:
    """Minimal JSON HTTP server on LAN port (default 17832)."""

    def __init__(self, port: int, bridge: DashApiBridge, state_getter):
        self.port = int(port)
        self.bridge = bridge
        self.state_getter = state_getter
        self._server = None
        self._thread = None

    def start(self):
        bridge = self.bridge
        state_getter = self.state_getter

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, format, *args):
                # Silence per-request stdout noise in /var/log/ipad-dash.log
                return

            def _send_json(self, code: int, obj: dict):
                body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(body)

            def _read_json(self):
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    return None, "invalid Content-Length"
                if length <= 0 or length > MAX_BODY_BYTES:
                    return None, f"body size out of range: {length}"
                raw = self.rfile.read(length)
                try:
                    return json.loads(raw.decode("utf-8")), None
                except Exception as e:
                    return None, f"invalid JSON: {e}"

            def do_GET(self):
                path = self.path.split("?", 1)[0]
                if path == "/v1/health":
                    st = state_getter() if state_getter else {}
                    self._send_json(200, {"ok": True, **st})
                    return
                if path == "/v1/todos":
                    items = load_pushed_todos() or []
                    self._send_json(200, {"ok": True, "items": items})
                    return
                self._send_json(404, {"ok": False, "error": "not found"})

            def do_PUT(self):
                path = self.path.split("?", 1)[0]
                payload, err = self._read_json()
                if err:
                    self._send_json(400, {"ok": False, "error": err})
                    return

                if path == "/v1/theme":
                    name = payload.get("theme") if isinstance(payload, dict) else None
                    if not isinstance(name, str) or name not in THEMES:
                        self._send_json(400, {"ok": False, "error": "unknown theme", "themes": list(THEMES)})
                        return
                    bridge.theme_change_requested.emit(name)
                    self._send_json(200, {"ok": True, "theme": name})
                    return

                if path == "/v1/ai-usage":
                    if not isinstance(payload, dict) or (
                        "windows" not in payload and "quotas" not in payload
                    ):
                        self._send_json(400, {"ok": False, "error": "expected object with windows or quotas"})
                        return
                    payload["received_epoch"] = time.time()
                    save_tmp_json(AI_CACHE_FILE, payload)
                    bridge.ai_usage_received.emit(payload)
                    self._send_json(200, {"ok": True, "received_epoch": payload["received_epoch"]})
                    return

                if path == "/v1/weather/city":
                    if not isinstance(payload, dict) or not str(payload.get("city", "")).strip():
                        self._send_json(400, {"ok": False, "error": "missing city"})
                        return
                    city = str(payload["city"]).strip()
                    lat = payload.get("lat")
                    lon = payload.get("lon")
                    bridge.city_change_requested.emit(city, lat, lon)
                    self._send_json(200, {"ok": True, "city": city})
                    return

                if path == "/v1/todos":
                    items = payload.get("items") if isinstance(payload, dict) else payload
                    if not isinstance(items, list):
                        self._send_json(400, {"ok": False, "error": "expected list of items"})
                        return
                    cleaned = items[:50]
                    save_tmp_json(PUSHED_TODO_CACHE_FILE, cleaned)
                    bridge.todos_received.emit(cleaned)
                    self._send_json(200, {"ok": True, "count": len(cleaned)})
                    return

                self._send_json(404, {"ok": False, "error": "not found"})

        try:
            self._server = ThreadingHTTPServer(("0.0.0.0", self.port), Handler)
            self._server.daemon_threads = True
            self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
            self._thread.start()
            return True
        except OSError as e:
            print(f"[http_api] failed to bind port {self.port}: {e}", flush=True)
            return False

    def stop(self):
        if self._server:
            try:
                self._server.shutdown()
                self._server.server_close()
            except Exception:
                pass
            self._server = None
