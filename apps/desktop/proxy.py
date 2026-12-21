"""Proxy local de la app de escritorio: las ventanas cargan el panel a través de él.

- Escucha solo en 127.0.0.1 (puerto al azar). Nada sale del PC salvo hacia el cerebro.
- Añade `Authorization: Bearer <token>` a todo lo que va al cerebro: el token **nunca** llega
  al JavaScript ni al disco de la WebView (el panel lleva un token de relleno).
- Protección: cookie de sesión aleatoria (HttpOnly, SameSite=Strict) que se pone al entrar con
  `/_app/entrar?clave=…`, y la cabecera Host tiene que ser exactamente la nuestra (contra CSRF y
  DNS rebinding: otra web abierta en el navegador no puede usar el proxy).
- Al `index.html` del panel le inyecta `/_app/escritorio.js` (script clásico, cumple la CSP 'self').
- Rutas propias en `/_app/…` para la ventana mini (orden, oído, hablando, decir, abrir).
- Buzones por ventana (`/_app/buzon`, `/_app/pasar`): así dos talleres se pasan piezas.

Solo biblioteca estándar.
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
COOKIE = "jz_session"
MAX_BODY = 8 * 1024 * 1024


class Proxy:
    """`app` es quien decide (white_escritorio.App o uno falso en las pruebas): procesar, abrir,
    hablando, decir, estado. Con app=None solo hace de proxy."""

    def __init__(self, url_brain: str, token: str, app=None, port: int = 0, headers=None):
        self.url = url_brain.rstrip("/")
        self.token = token
        self.headers = headers  # () -> dict: cabeceras de más (p. ej. Cloudflare Access fuera de casa)
        self.app = app
        self.key = secrets.token_urlsafe(24)    # para entrar (va en la URL de las ventanas)
        self.session = secrets.token_urlsafe(32)   # cookie de sesión
        self.events: queue.Queue = queue.Queue()  # lo que la mini recoge por long-poll
        self.mailboxes: dict[str, queue.Queue] = {}  # lo que recoge cada ventana (talleres)
        self._lock = threading.Lock()
        self.server = ThreadingHTTPServer(("127.0.0.1", port), self._handler())
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        self.host = f"127.0.0.1:{self.port}"

    # ---------- arrancar y direcciones ----------

    def start_up(self) -> None:
        threading.Thread(target=self.server.serve_forever, name="proxy", daemon=True).start()

    def stop(self) -> None:
        self.server.shutdown()

    def url_input(self, target: str = "/") -> str:
        """URL para abrir una ventana: entra (pone la cookie) y va al destino."""
        return (f"http://{self.host}/_app/enter?key={self.key}"
                f"&ir={urllib.parse.quote(target, safe='')}")

    def notify(self, event: dict) -> None:
        """Manda algo a la ventana mini (lo oído, la respuesta, «escuchando»…)."""
        self.events.put(event)

    def mailbox(self, window: str) -> queue.Queue:
        with self._lock:
            return self.mailboxes.setdefault(window, queue.Queue(maxsize=200))

    def to_mailbox(self, window: str, event: dict) -> bool:
        """Deja algo para una ventana concreta (p. ej. «taller-der»). False si está llena."""
        try:
            self.mailbox(window).put_nowait(event)
            return True
        except queue.Full:
            return False

    # ---------- al cerebro ----------

    def brain(self, method: str, path: str, body: bytes | None = None,
                headers: dict | None = None, wait: float = 60) -> tuple[int, dict, bytes]:
        cab = {k: v for k, v in (headers or {}).items() if k.lower() not in JUMP | {"host", "cookie", "authorization"}}
        cab["Authorization"] = f"Bearer {self.token}"
        if self.headers:
            cab.update(self.headers())
        pet = urllib.request.Request(self.url + path, data=body, method=method, headers=cab)
        try:
            with urllib.request.urlopen(pet, timeout=wait) as r:
                return r.status, dict(r.headers.items()), r.read()
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers.items()), e.read()
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            msg = {"detail": f"No llego al cerebro de White ({self.url}): {getattr(e, 'reason', e)}"}
            return 502, {"Content-Type": "application/json"}, json.dumps(msg).encode()

    def message(self, text: str, channel: str = "voice") -> dict:
        """POST /api/mensaje y la respuesta como dict (o {"texto": error})."""
        status, _, data = self.brain("POST", "/api/message", json.dumps({"text": text, "channel": channel}).encode(),
                                        {"Content-Type": "application/json"}, wait=120)
        try:
            r = json.loads(data or b"{}")
        except ValueError:
            r = {}
        if status != 200:
            return {"text": r.get("detail") or f"El cerebro ha contestado con un error {status}.", "error": True}
        return r

    # ---------- servidor ----------

    def _handler(self):
        proxy = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):  # sin ruido en la consola (y sin rutas en ningún registro)
                pass

            # -- utilidades --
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
                    raise ValueError("demasiado grande")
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
                    self._send(403, b'{"detail":"sin sesion"}')
                    return False
                return True

            # -- verbos --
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
                except Exception as e:  # nunca tumbar el proxy por una petición
                    try:
                        self._json({"detail": f"error en la app: {type(e).__name__}"}, 500)
                    except OSError:
                        pass

            # -- rutas propias --
            def _own(self, portions):
                name = portions.path[len("/_app/"):]
                q = urllib.parse.parse_qs(portions.query)
                if name == "enter":
                    if not secrets.compare_digest(q.get("key", [""])[0], proxy.key):
                        return self._send(403, b'{"detail":"clave"}')
                    ir = q.get("ir", ["/"])[0]
                    if not ir.startswith("/") or ir.startswith("//"):
                        ir = "/"
                    cookie = f"{COOKIE}={proxy.session}; HttpOnly; SameSite=Strict; Path=/"
                    return self._send(302, b"", "text/plain", {"Location": ir, "Set-Cookie": cookie})
                if self.command in ("GET", "HEAD") and name in FILES_OWN:
                    return self._send(200, (WEB / name).read_bytes(), FILES_OWN[name] + "; charset=utf-8")
                if name == "ear" and self.command == "GET":
                    return self._json({"events": self._collect(proxy.events, float(q.get("wait", ["25"])[0]))})
                if name == "mailbox" and self.command == "GET":
                    window = q.get("window", [""])[0][:40]
                    if not window:
                        return self._json({"detail": "falta ventana"}, 400)
                    return self._json({"events": self._collect(proxy.mailbox(window), float(q.get("wait", ["25"])[0]))})
                if name == "status" and self.command == "GET":
                    return self._json(proxy.app.status() if proxy.app else {})
                if self.command != "POST":
                    return self._json({"detail": "no existe"}, 404)
                data = json.loads(self._body() or b"{}")
                if name == "pass_on":
                    # Piezas de un taller a otro: {"a": "taller-der", "de": "taller-izq", "piezas": [...]}
                    a = str(data.get("a", ""))[:40]
                    parts = data.get("parts")
                    if not a or not isinstance(parts, list):
                        return self._json({"detail": "faltan a o piezas"}, 400)
                    ok = proxy.to_mailbox(a, {"kind": "parts", "de": str(data.get("de", ""))[:40], "parts": parts[:200]})
                    return self._json({"ok": ok})
                if not proxy.app:
                    return self._json({"detail": "sin app"}, 503)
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
                return self._json({"detail": "no existe"}, 404)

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

            # -- al cerebro --
            def _resend(self, portions):
                body = self._body() if self.command in ("POST", "PUT", "DELETE") else None
                path = portions.path + (f"?{portions.query}" if portions.query else "")
                status, cab, data = proxy.brain(self.command, path, body, dict(self.headers.items()))
                kind = cab.get("Content-Type") or cab.get("content-type") or "application/octet-stream"
                if portions.path in ("/", "/index.html") and status == 200 and "html" in kind:
                    data = data.replace(b"</head>", b'<script src="/_app/escritorio.js"></script></head>', 1)
                extra = {k: v for k, v in cab.items()
                         if k.lower() not in JUMP | {"content-type", "cache-control", "set-cookie", "server", "date"}}
                self._send(status, data, kind, extra)

        return Handler
