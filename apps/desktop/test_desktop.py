"""Pruebas de la app de escritorio sin pantalla ni micrófono (se ejecutan en el TrueNAS).

    sudo docker run --rm --entrypoint sh -v "$PWD/apps/escritorio:/a:ro" white-pruebas:local \
        -c "cd /tmp && cp -r /a/* . && python -m pytest -q -p no:cacheprovider"
"""

import json
import threading
import urllib.error
import urllib.request
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import monitors
from white_desktop import App, read_config
from ear import MIN_PHRASE, SILENCE_END, Cutter
from commands import filter_ear, command_local, greeting
from proxy import Proxy

TOKEN = "token-de-trial-123456789"


# ---------- órdenes y monitores ----------

def test_filter_ear():
    assert filter_ear("Oye White, abre el taller 3D", False) == "abre el taller 3d"
    assert filter_ear("White", False) == "white"
    assert filter_ear("abre el taller", False) is None
    assert filter_ear("bien, ¿y tú?", True) == "bien y tu"
    assert filter_ear("Subtítulos realizados por la comunidad de Amara.org", True) is None


def test_command_local_and_greeting():
    apps = {"calculator": "cmd:calc.exe"}
    assert command_local("amplíalo", apps) == {"action": "enlarge"}
    assert command_local("llévalo al otro monitor", apps) == {"action": "move"}
    assert command_local("ábreme la calculadora", apps)["window"]["app"] == "calculator"
    assert command_local("cierra la puerta", apps) is None
    assert command_local("qué tiempo hace", apps) is None
    assert greeting("Sam", datetime(2026, 12, 6, 9)) == "Hola, soy White. Buenos días, Sam, ¿qué tal estás?"


def test_monitors():
    two = [monitors.screen(0, 0, 1920, 1080), monitors.screen(1920, 0, 2560, 1440)]
    assert monitors.choose_free(two, [0]) == 1
    assert monitors.choose_free(two, [0], preferred=0) == 0
    assert monitors.other_monitor(1, two) == 0
    assert monitors.monitor_of(2000, 10, two) == 1


# ---------- oído (cortes por energía, sin micrófono) ----------

def test_cutter_phrase_and_noise():
    c = Cutter(threshold=0.01)
    for _ in range(20):
        assert c.meter(0.001, "s") is None
    for _ in range(MIN_PHRASE + 5):
        assert c.meter(0.2, "v") is None
    phrase = None
    for _ in range(SILENCE_END):
        phrase = c.meter(0.001, "s") or phrase
    assert phrase and phrase.count("v") == MIN_PHRASE + 5 and phrase[0] == "s"  # con lo de antes
    # Un golpe corto no es una frase.
    c2 = Cutter(threshold=0.01)
    c2.meter(0.3, "v")
    assert all(c2.meter(0.0, "s") is None for _ in range(SILENCE_END))


# ---------- proxy contra un cerebro falso ----------

class Brain(BaseHTTPRequestHandler):
    seen: list = []

    def log_message(self, *a):
        pass

    def _resp(self, status, body, kind="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        Brain.seen.append((self.path, self.headers.get("Authorization"), self.headers.get("Cookie")))
        if self.path == "/":
            return self._resp(200, b"<html><head><title>x</title></head><body></body></html>", "text/html")
        self._resp(200, b'{"ok": true}')

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        data = json.loads(self.rfile.read(n))
        Brain.seen.append((self.path, self.headers.get("Authorization"), data))
        if data["text"].startswith("abre el taller"):
            r = {"text": "Abro el taller 3D en el otro monitor.", "data": {"window": {"view": "workshop", "monitor": "free"}}}
        else:
            r = {"text": "Bien, gracias.", "data": {}}
        self._resp(200, json.dumps(r).encode())


def mount(app=None):
    brain = ThreadingHTTPServer(("127.0.0.1", 0), Brain)
    threading.Thread(target=brain.serve_forever, daemon=True).start()
    p = Proxy(f"http://127.0.0.1:{brain.server_address[1]}", TOKEN, app)
    p.start_up()
    return p, brain


class WithoutRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def ask(url, headers=None, data=None):
    pet = urllib.request.Request(url, data=data, headers=headers or {})
    opener = urllib.request.build_opener(WithoutRedirect)
    try:
        with opener.open(pet, timeout=10) as r:
            return r.status, dict(r.headers.items()), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers.items()), e.read()


def enter(p):
    status, cab, _ = ask(p.url_input("/?view=workshop"))
    assert status == 302 and cab["Location"] == "/?view=workshop"
    cookie = cab["Set-Cookie"]
    assert "HttpOnly" in cookie and "SameSite=Strict" in cookie
    return cookie.split(";")[0]


def test_proxy_adds_the_token_without_showing_it():
    p, brain = mount()
    try:
        base = f"http://{p.host}"
        assert ask(base + "/api/status")[0] == 403                         # sin sesión
        cookie = enter(p)
        assert ask(base + "/_app/enter?key=bad")[0] == 403
        status, _, body = ask(base + "/api/status", {"Cookie": cookie, "Authorization": "Bearer relleno"})
        assert status == 200 and json.loads(body) == {"ok": True}
        path, auth, cookie = Brain.seen[-1]
        assert auth == f"Bearer {TOKEN}" and cookie is None                  # el real; la cookie no sale
        # El índice lleva el script de la app; el token no aparece en nada de lo que ve la página.
        status, _, html = ask(base + "/", {"Cookie": cookie})
        assert b'<script src="/_app/escritorio.js"></script></head>' in html and TOKEN.encode() not in html
        status, _, js = ask(base + "/_app/desktop.js", {"Cookie": cookie})
        assert status == 200 and TOKEN.encode() not in js
        # Otra web que intente usarlo (DNS rebinding): Host distinto → fuera.
        assert ask(base + "/api/status", {"Cookie": cookie, "Host": "wrong.example:80"})[0] == 403
        # Redirección solo a rutas propias.
        status, cab, _ = ask(f"http://{p.host}/_app/enter?key={p.key}&ir=//wrong.example")
        assert cab["Location"] == "/"
    finally:
        p.stop()
        brain.shutdown()


# ---------- la app: órdenes de punta a punta (sin ventanas) ----------

class WindowFake:
    def __init__(self):
        self.fact = []
        self.events = type("E", (), {"closed": Event(), "shown": Event()})()

    def __getattr__(self, n):
        return lambda *a: self.fact.append(n)


class Event:
    def __iadd__(self, f):
        return self


class WebviewFake:
    screens = [type("S", (), {"x": 0, "y": 0, "width": 1920, "height": 1080})(),
               type("S", (), {"x": 1920, "y": 0, "width": 1920, "height": 1080})()]

    def __init__(self):
        self.created = []

    def create_window(self, title, url, **k):
        v = WindowFake()
        self.created.append((title, url, k))
        return v


def test_opens_the_workshop_on_the_other_monitor(tmp_path):
    cfg = read_config(tmp_path / "no-exists.ini")
    p, brain = mount()
    wv = WebviewFake()
    app = App(cfg, p, wv)
    p.app = app
    try:
        app.create_mini()
        r = app.process("Oye White, abre el taller 3D", voice=True)
        assert r["text"].startswith("Abro el taller")
        title, url, k = wv.created[-1]
        assert k["x"] >= 1920 and "view%3Dtaller" in url and TOKEN not in url   # monitor libre
        # Otra vez: no abre una segunda ventana.
        app.process("White abre el taller", voice=True)
        assert len(wv.created) == 2
        assert app.process("amplíalo")["text"] == "Fact."
        assert app.process("llévalo al otro monitor")["text"] == "Al otro monitor."
        assert app.process("esto no va contigo", voice=True)["ignorado"]
        assert app.process("ábreme la aplicación de fortnite")["text"] == "Bien, gracias."  # no está en el ini: al cerebro
    finally:
        p.stop()
        brain.shutdown()


def test_config_by_default_and_apps(tmp_path):
    ini = tmp_path / "e.ini"
    ini.write_text("[white]\nnombre = Sam\nmonitor_taller = 2\noido = no\n[apps]\nCalculadora = cmd:calc.exe\n", encoding="utf-8")
    cfg = read_config(ini)
    assert cfg["name"] == "Sam" and cfg["monitor"] == 1 and cfg["ear"] is False
    assert cfg["apps"] == {"Calculator": "cmd:calc.exe"} and cfg["url"].startswith("http://192.168.1.10")
    app = App(cfg, None, None)
    assert "No conozco" in app.launch({"app": "photoshop"})["text"]


# ---------- dos talleres ----------

def test_commands_of_two_workshops():
    assert command_local("ábreme 2 talleres, uno en el monitor izquierdo y otro en el derecho", {}) == {"action": "two_workshops"}
    assert command_local("abre dos talleres", {}) == {"action": "two_workshops"}
    assert command_local("abre el taller en el monitor de la izquierda", {})["window"]["side"] == "left"
    assert command_local("ponme un taller a la derecha", {})["window"]["side"] == "der"
    assert command_local("pásala al otro taller", {}) == {"action": "pass_on"}
    assert command_local("pasa esta pieza al taller de la derecha", {}) == {"action": "pass_on"}
    assert command_local("junta los talleres", {}) == {"action": "merge"}
    assert command_local("llévalo al otro monitor", {}) == {"action": "move"}


def test_sides_and_half():
    two = [monitors.screen(1920, 0), monitors.screen(0, 0)]
    assert monitors.sides(two) == (1, 0)
    one = [monitors.screen()]
    assert monitors.sides(one) == (0, 0)
    assert monitors.half(one[0], "der")[:3] == (960, 0, 960)


def test_two_workshops_share_parts(tmp_path):
    cfg = read_config(tmp_path / "no-exists.ini")
    p, brain = mount()
    wv = WebviewFake()
    app = App(cfg, p, wv)
    p.app = app
    try:
        app.create_mini()
        assert app.process("pásala al otro taller")["ok"] is False      # aún no hay dos
        r = app.process("White, ábreme dos talleres, uno en cada monitor", voice=True)
        assert "uno en cada monitor" in r["text"]
        left, der = wv.created[-2], wv.created[-1]
        assert left[2]["x"] < 1920 <= der[2]["x"]
        assert "window%3Dtaller-left" in left[1] and "window%3Dtaller-der" in der[1]
        # El usuario toca el taller derecho y pide pasar la pieza: se le pide al derecho que la mande.
        cookie = enter(p)
        base = f"http://{p.host}"
        cab = {"Cookie": cookie, "Content-Type": "application/json"}
        ask(base + "/_app/spotlight", cab, json.dumps({"window": "workshop-der"}).encode())
        assert app.process("pásala al otro taller")["text"] == "Al taller izquierdo."
        _, _, d = ask(base + "/_app/mailbox?window=workshop-der&wait=1", cab)
        assert json.loads(d)["events"] == [{"kind": "send", "a": "workshop-left", "everything": False}]
        # El derecho manda la pieza; le llega al izquierdo.
        part = [{"kind": "arduino_uno", "turn": 1.57, "scale": 1}]
        _, _, d = ask(base + "/_app/pass_on", cab, json.dumps({"a": "workshop-left", "de": "workshop-der", "parts": part}).encode())
        assert json.loads(d)["ok"]
        _, _, d = ask(base + "/_app/mailbox?window=workshop-left&wait=1", cab)
        assert json.loads(d)["events"][0]["parts"] == part
        # Juntar: todo va al taller en uso (el derecho), así que se le pide al izquierdo.
        assert app.process("junta los talleres")["text"] == "Junto todo en el taller derecho."
        _, _, d = ask(base + "/_app/mailbox?window=workshop-left&wait=1", cab)
        assert json.loads(d)["events"][0] == {"kind": "send", "a": "workshop-der", "everything": True}
        # Sin sesión no se puede dejar nada en los buzones.
        assert ask(base + "/_app/pass_on", {"Content-Type": "application/json"}, b"{}")[0] == 403
    finally:
        p.stop()
        brain.shutdown()


# ---------- instalar programas en el PC (winget) ----------

def test_program_to_install_and_winget_table():
    from commands import program_a_install
    import winget
    assert program_a_install("instálame VLC en el PC") == "vlc"
    assert program_a_install("instala el programa 7zip") == "7zip"
    assert program_a_install("instálale htop al pihole") is None
    assert program_a_install("instala la app jellyfin en el truenas") is None
    table = ("Name                Id                   Version  Match       Source\r\n"
             "------------------------------------------------------------------\r\n"
             "VLC media player    VideoLAN.VLC         3.0.21   Moniker: vlc winget\r\n"
             "VLC UWP             9NBLGGH4VVNH         Unknown              msstore\r\n")
    assert winget.read_table(table)[0] == {"name": "VLC media player", "id": "VideoLAN.VLC", "version": "3.0.21"}


def test_installing_on_the_pc_asks_for_a_written_yes(tmp_path, monkeypatch):
    import winget
    installed = []
    monkeypatch.setattr(winget, "available", lambda: True)
    monkeypatch.setattr(winget, "search", lambda n: [{"name": "VLC media player", "id": "VideoLAN.VLC", "version": "3.0.21"}])
    monkeypatch.setattr(winget, "install", lambda i: (installed.append(i), (True, "ok"))[1])
    p, brain = mount()
    app = App(read_config(tmp_path / "no.ini"), p, None)
    try:
        r = app.process("White, instálame VLC en el PC", voice=True)
        assert "VideoLAN.VLC" in r["text"] and "Escribe «sí»" in r["text"]
        import time
        app.end_speaks = time.time()                     # White acaba de hablar: conversación abierta
        assert "writes" in app.process("sí", voice=True)["text"] and not installed   # de voz, no
        assert app.process("sí")["text"].startswith("Instalando VLC")
        for _ in range(50):
            if installed:
                break
            time.sleep(0.05)
        assert installed == ["VideoLAN.VLC"]
    finally:
        p.stop()
        brain.shutdown()


# ---------- White portátil (USB) ----------

def test_token_encrypted_with_the_password(tmp_path, monkeypatch):
    import pytest
    pytest.importorskip("cryptography")
    import portable
    strongbox = portable.encrypt(TOKEN, "password-long", n=2 ** 10)
    assert TOKEN not in json.dumps(strongbox)
    assert portable.decrypt(strongbox, "password-long") == TOKEN
    assert portable.decrypt(strongbox, "other-password") is None
    monkeypatch.setenv("WHITE_USB", str(tmp_path))
    import white_desktop
    assert white_desktop.folder_config() == tmp_path / "data"


def test_uninstall_program_of_pc():
    from commands import program_a_uninstall
    assert program_a_uninstall("desinstala VLC del PC") == "vlc"
    assert program_a_uninstall("elimina la app Spotify") == "spotify"
    assert program_a_uninstall("desinstala vlc en el pihole") is None


def test_running_on_the_pc_asks_for_a_written_yes(tmp_path):
    cfg = {"apps": {}, "name": "Sam", "greet": False}
    alerts = []
    class P:
        def notify(self, d): alerts.append(d)
        def message(self, *a, **k): return {"text": "brain"}
    app = App(cfg, P(), None)
    r = app.process("ejecuta echo hola")
    assert "echo hola" in r["text"] and app.by_run == "echo hola"
    assert "Running" in app.process("sí", voice=False, ear=True)["text"]   # también vale dicho
    import time
    for _ in range(50):
        if alerts: break
        time.sleep(0.1)
    assert alerts and "Fact" in alerts[0]["text"] and app.by_run is None
    assert "no ejecuto" in (app.process("ejecuta ls") and app.process("no"))["text"].lower()


def test_commands_of_tab_and_window():
    from commands import command_local
    for f, a in [("cierra esta pestaña", "close"), ("minimiza esta pestaña", "shrink"), ("oculta la ventana", "shrink"),
                 ("minimiza el taller", "shrink"), ("maximiza esta ventana", "enlarge")]:
        assert command_local(f, {}) == {"action": a}, f


# ---------- Punto 16: la voz va solo por el TrueNAS ----------

def test_audio_local_off_state_by_default(tmp_path):
    cfg = read_config(tmp_path / "no-exists.ini")
    assert cfg["audio_local"] is False
    app = App(cfg, None, None)
    assert app.status()["audio_local"] is False
    app.say("hello")          # no debe tocar altavoces (no falla ni suena)
    app.start_up_ear()
    assert "Audio local desactivado" in app.alert_ear
    ini = tmp_path / "e.ini"
    ini.write_text("[white]\naudio_local = si\n", encoding="utf-8")
    assert read_config(ini)["audio_local"] is True
