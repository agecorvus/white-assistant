"""Local proxy of the desktop app: the windows load the panel through it.

- Listens on 127.0.0.1 only (random port). Nothing leaves the PC except towards the brain.
- Adds `Authorization: Bearer <token>` to everything that goes to the brain: the token **never**
  reaches the JavaScript or the WebView's disk (the panel holds a placeholder).
- Protection: a random session cookie (HttpOnly, SameSite=Strict) set when entering through
  `/_app/enter?key=...`, and the Host header must be exactly ours (against CSRF and DNS
  rebinding: another website open in the browser can't use the proxy).
- Injects `/_app/desktop.js` into the panel's `index.html` (a classic script, CSP 'self').
- Its own routes under `/_app/...` for the small window (command, ear, speaking, say, launch).
- A mailbox per window (`/_app/mailbox`, `/_app/pass_on`): that's how two workshops swap parts.

Standard library only.
"""

from __future__ import annotations

import json
import queue
import secrets
import threading
import urllib.error
import urllib.parse
import urllib.request
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

WEB = Path(__file__).resolve().parent / "web"
FILES_OWN = {"mini.html": "text/html", "mini.js": "text/javascript", "mini.css": "text/css",
                    "desktop.js": "text/javascript"}
JUMP = {"connection", "keep-alive", "transfer-encoding", "te", "trailer", "upgrade",
         "proxy-authorization", "proxy-authenticate", "content-length", "content-encoding"}
COOKIE = "white_session"
MAX_BODY = 8 * 1024 * 1024


class Proxy:
    """`app` decides (app.App, or a fake one in the tests): process, launch, speaking, say,
    status. With app=None it is only a proxy."""

    def __init__(self, url_brain: str, token: str, app=None, port: int = 0, headers=None):
        self.url = url_brain.rstrip("/")
        self.token = token
        self.headers = headers  # () -> dict: extra headers (e.g. Cloudflare Access away from home)
        self.app = app
        self.key = secrets.token_urlsafe(24)    # to get in (goes in the windows' URL)
        self.session = secrets.token_urlsafe(32)   # session cookie
        self.events: queue.Queue = queue.Queue()  # what the small window picks up by long-polling
        self.mailboxes: dict[str, queue.Queue] = {}  # what each window picks up (workshops)
        self._lock = threading.Lock()
        self.server = ThreadingHTTPServer(("127.0.0.1", port), self._handler())
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        self.host = f"127.0.0.1:{self.port}"

    # ---------- starting up and addresses ----------

    def start_up(self) -> None:
        threading.Thread(target=self.server.serve_forever, name="proxy", daemon=True).start()

    def stop(self) -> None:
        self.server.shutdown()

    def url_input(self, target: str = "/") -> str:
        """URL to open a window: gets in (sets the cookie) and goes to the target."""
        return (f"http://{self.host}/_app/enter?key={self.key}"
                f"&to={urllib.parse.quote(target, safe='')}")

    def notify(self, event: dict) -> None:
        """Send something to the small window (what was heard, the answer, "listening"...)."""
        self.events.put(event)

    def mailbox(self, window: str) -> queue.Queue:
        with self._lock:
            return self.mailboxes.setdefault(window, queue.Queue(maxsize=200))

    def to_mailbox(self, window: str, event: dict) -> bool:
        """Leave something for one window (e.g. "workshop-right"). False if it is full."""
        try:
            self.mailbox(window).put_nowait(event)
            return True
        except queue.Full:
            return False

    # ---------- to the brain ----------

    def brain(self, method: str, path: str, body: bytes | None = None,
                headers: dict | None = None, wait: float = 60) -> tuple[int, dict, bytes]:
        out = {k: v for k, v in (headers or {}).items() if k.lower() not in JUMP | {"host", "cookie", "authorization"}}
        out["Authorization"] = f"Bearer {self.token}"
        if self.headers:
            out.update(self.headers())
        request = urllib.request.Request(self.url + path, data=body, method=method, headers=out)
        try:
            with urllib.request.urlopen(request, timeout=wait) as r:
                return r.status, dict(r.headers.items()), r.read()
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers.items()), e.read()
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            msg = {"detail": f"I can't reach White's brain ({self.url}): {getattr(e, 'reason', e)}"}
            return 502, {"Content-Type": "application/json"}, json.dumps(msg).encode()

    def message(self, text: str, channel: str = "voice") -> dict:
        """POST /api/message; the answer as a dict (or {"text": error})."""
        status, _, data = self.brain("POST", "/api/message", json.dumps({"text": text, "channel": channel}).encode(),
                                        {"Content-Type": "application/json"}, wait=120)
        try:
            r = json.loads(data or b"{}")
        except ValueError:
            r = {}
        if status != 200:
            return {"text": r.get("detail") or f"The brain answered with error {status}.", "error": True}
        return r

    # ---------- server ----------

    def _handler(self):
        proxy = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):  # no console noise (and no paths in any log)
                pass

            # -- helpers --
            def _send(self, status: int, body: bytes, kind: str = "application/json", extra: dict | None = None):
                self.send_response(status)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                for k, v in (extra or {}).items():
                    self.send_header(k, v)
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(body)

            def _json(self, obj, status: int = 200):
                self._send(status, json.dumps(obj, ensure_ascii=False).encode())

            def _body(self) -> bytes:
                n = int(self.headers.get("Content-Length") or 0)
                if n > MAX_BODY:
                    raise ValueError("too big")
                return self.rfile.read(n) if n else b""

            def _leave_pass_on(self) -> bool:
                if self.headers.get("Host") != proxy.host:
                    self._send(403, b'{"detail":"host"}')
                    return False
                path = urllib.parse.urlsplit(self.path).path
                if path == "/_app/enter":
                    return True
                cookies = SimpleCookie(self.headers.get("Cookie") or "")
                if COOKIE not in cookies or not secrets.compare_digest(cookies[COOKIE].value, proxy.session):
                    self._send(403, b'{"detail":"no session"}')
                    return False
                return True

            # -- verbs --
            def do_GET(self):
                self._attend()

            def do_HEAD(self):
                self._attend()

            def do_POST(self):
                self._attend()

            def do_PUT(self):
                self._attend()

            def do_DELETE(self):
                self._attend()

            def _attend(self):
                try:
                    if not self._leave_pass_on():
                        return
                    portions = urllib.parse.urlsplit(self.path)
                    if portions.path.startswith("/_app/"):
                        self._own(portions)
                    else:
                        self._resend(portions)
                except (BrokenPipeError, ConnectionResetError):
                    pass
                except Exception as e:  # one request must never take the proxy down
                    try:
                        self._json({"detail": f"error in the app: {type(e).__name__}"}, 500)
                    except OSError:
                        pass

            # -- own routes --
            def _own(self, portions):
                name = portions.path[len("/_app/"):]
                q = urllib.parse.parse_qs(portions.query)
                if name == "enter":
                    if not secrets.compare_digest(q.get("key", [""])[0], proxy.key):
                        return self._send(403, b'{"detail":"key"}')
                    to = q.get("to", ["/"])[0]
                    if not to.startswith("/") or to.startswith("//") or "\\" in to or not to.isprintable():
                        to = "/"
                    cookie = f"{COOKIE}={proxy.session}; HttpOnly; SameSite=Strict; Path=/"
                    return self._send(302, b"", "text/plain", {"Location": to, "Set-Cookie": cookie})
                if self.command in ("GET", "HEAD") and name in FILES_OWN:
                    return self._send(200, (WEB / name).read_bytes(), FILES_OWN[name] + "; charset=utf-8")
                if name == "ear" and self.command == "GET":
                    return self._json({"events": self._collect(proxy.events, float(q.get("wait", ["25"])[0]))})
                if name == "mailbox" and self.command == "GET":
                    window = q.get("window", [""])[0][:40]
                    if not window:
                        return self._json({"detail": "window is missing"}, 400)
                    return self._json({"events": self._collect(proxy.mailbox(window), float(q.get("wait", ["25"])[0]))})
                if name == "status" and self.command == "GET":
                    return self._json(proxy.app.status() if proxy.app else {})
                if self.command != "POST":
                    return self._json({"detail": "not found"}, 404)
                data = json.loads(self._body() or b"{}")
                if name == "pass_on":
                    # Parts from one workshop to another: {"to": "workshop-right", "from": "workshop-left", "parts": [...]}
                    target = str(data.get("to", ""))[:40]
                    parts = data.get("parts")
                    if not target or not isinstance(parts, list):
                        return self._json({"detail": "to or parts missing"}, 400)
                    ok = proxy.to_mailbox(target, {"kind": "parts", "from": str(data.get("from", ""))[:40], "parts": parts[:200]})
                    return self._json({"ok": ok})
                if not proxy.app:
                    return self._json({"detail": "no app"}, 503)
                if name == "command":
                    return self._json(proxy.app.process(str(data.get("text", ""))[:2000], voice=bool(data.get("voice"))))
                if name == "launch":
                    return self._json(proxy.app.launch(data.get("window") or {}))
                if name == "speaking":
                    proxy.app.speaking(bool(data.get("yes")))
                    return self._json({"ok": True})
                if name == "say":
                    proxy.app.say(str(data.get("text", ""))[:2000])
                    return self._json({"ok": True})
                if name == "spotlight":
                    return self._json(proxy.app.spotlight(str(data.get("window", ""))[:40]))
                if name == "window":
                    return self._json(proxy.app.do_local({"action": str(data.get("action", ""))}))
                return self._json({"detail": "not found"}, 404)

            def _collect(self, source: queue.Queue, wait: float) -> list:
                try:
                    events = [source.get(timeout=max(0.0, min(wait, 30.0)))]
                except queue.Empty:
                    return []
                while True:
                    try:
                        events.append(source.get_nowait())
                    except queue.Empty:
                        return events

            # -- to the brain --
            def _resend(self, portions):
                body = self._body() if self.command in ("POST", "PUT", "DELETE") else None
                path = portions.path + (f"?{portions.query}" if portions.query else "")
                status, got, data = proxy.brain(self.command, path, body, dict(self.headers.items()))
                kind = got.get("Content-Type") or got.get("content-type") or "application/octet-stream"
                if portions.path in ("/", "/index.html") and status == 200 and "html" in kind:
                    data = data.replace(b"</head>", b'<script src="/_app/desktop.js"></script></head>', 1)
                extra = {k: v for k, v in got.items()
                         if k.lower() not in JUMP | {"content-type", "cache-control", "set-cookie", "server", "date"}}
                self._send(status, data, kind, extra)

        return Handler
