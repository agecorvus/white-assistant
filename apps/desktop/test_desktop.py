"""Tests of the desktop app, with no screen or microphone."""

import json
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import monitors
import winget
from commands import command_local, filter_ear, greeting, program_to_install, program_to_uninstall
from ear import MIN_PHRASE, SILENCE_END, Cutter
from proxy import Proxy
from white_desktop import App, read_config

TOKEN = "test-token-123456789"


# ---------- orders and monitors ----------

def test_filter_ear():
    assert filter_ear("Hey White, open the 3D workshop", False) == "open the 3d workshop"
    assert filter_ear("White", False) == "white"
    assert filter_ear("open the workshop", False) is None
    assert filter_ear("fine, and you?", True) == "fine and you"
    assert filter_ear("Subtitles by the Amara.org community", True) is None


def test_command_local_and_greeting():
    apps = {"calculator": "cmd:calc.exe"}
    assert command_local("enlarge it", apps) == {"action": "enlarge"}
    assert command_local("move it to the other monitor", apps) == {"action": "move"}
    assert command_local("open the calculator", apps)["window"]["app"] == "calculator"
    assert command_local("close the door", apps) is None
    assert command_local("what's the weather like", apps) is None
    assert greeting("Sam", datetime(2026, 12, 6, 9)) == "Hello, I'm White. Good morning, Sam, how are you?"


def test_monitors():
    two = [monitors.screen(0, 0, 1920, 1080), monitors.screen(1920, 0, 2560, 1440)]
    assert monitors.choose_free(two, [0]) == 1
    assert monitors.choose_free(two, [0], preferred=0) == 0
    assert monitors.other_monitor(1, two) == 0
    assert monitors.monitor_of(2000, 10, two) == 1


# ---------- ear (cuts by energy, no microphone) ----------

def test_cutter_phrase_and_noise():
    c = Cutter(threshold=0.01)
    for _ in range(20):
        assert c.meter(0.001, "s") is None
    for _ in range(MIN_PHRASE + 5):
        assert c.meter(0.2, "v") is None
    phrase = None
    for _ in range(SILENCE_END):
        phrase = c.meter(0.001, "s") or phrase
    assert phrase and phrase.count("v") == MIN_PHRASE + 5 and phrase[0] == "s"  # with what came before
    # A short knock is not a phrase.
    c2 = Cutter(threshold=0.01)
    c2.meter(0.3, "v")
    assert all(c2.meter(0.0, "s") is None for _ in range(SILENCE_END))


# ---------- proxy against a fake brain ----------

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
        if data["text"].startswith("open the workshop"):
            r = {"text": "Opening the 3D workshop on the other monitor.",
                 "data": {"window": {"view": "workshop", "monitor": "free"}}}
        else:
            r = {"text": "Fine, thanks.", "data": {}}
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
    request = urllib.request.Request(url, data=data, headers=headers or {})
    opener = urllib.request.build_opener(WithoutRedirect)
    try:
        with opener.open(request, timeout=10) as r:
            return r.status, dict(r.headers.items()), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers.items()), e.read()


def enter(p):
    status, headers, _ = ask(p.url_input("/?view=workshop"))
    assert status == 302 and headers["Location"] == "/?view=workshop"
    cookie = headers["Set-Cookie"]
    assert "HttpOnly" in cookie and "SameSite=Strict" in cookie
    return cookie.split(";")[0]


def test_proxy_adds_the_token_without_showing_it():
    p, brain = mount()
    try:
        base = f"http://{p.host}"
        assert ask(base + "/api/status")[0] == 403                         # no session
        cookie = enter(p)
        assert ask(base + "/_app/enter?key=bad")[0] == 403
        status, _, body = ask(base + "/api/status", {"Cookie": cookie, "Authorization": "Bearer placeholder"})
        assert status == 200 and json.loads(body) == {"ok": True}
        _, auth, sent_cookie = Brain.seen[-1]
        assert auth == f"Bearer {TOKEN}" and sent_cookie is None             # the real one; no cookie leaves
        # The index carries the app's script; the token appears in nothing the page sees.
        _, _, html = ask(base + "/", {"Cookie": cookie})
        assert b'<script src="/_app/desktop.js"></script></head>' in html and TOKEN.encode() not in html
        status, _, js = ask(base + "/_app/desktop.js", {"Cookie": cookie})
        assert status == 200 and TOKEN.encode() not in js
        # Another website trying to use it (DNS rebinding): different Host -> out.
        assert ask(base + "/api/status", {"Cookie": cookie, "Host": "wrong.example:80"})[0] == 403
        # Redirects only to our own paths.
        for bad in ("//wrong.example", "/%5Cwrong.example", "https://wrong.example"):
            _, headers, _ = ask(f"{base}/_app/enter?key={p.key}&to={bad}")
            assert headers["Location"] == "/", bad
    finally:
        p.stop()
        brain.shutdown()


# ---------- the app: orders end to end (no real windows) ----------

class Event:
    def __iadd__(self, f):
        return self


class WindowFake:
    def __init__(self):
        self.done = []
        self.events = type("E", (), {"closed": Event(), "shown": Event()})()

    def __getattr__(self, n):
        return lambda *a: self.done.append(n)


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
    cfg = read_config(tmp_path / "missing.ini")
    p, brain = mount()
    wv = WebviewFake()
    app = App(cfg, p, wv)
    p.app = app
    try:
        app.create_mini()
        r = app.process("Hey White, open the workshop", voice=True)
        assert r["text"].startswith("Opening the 3D workshop")
        _, url, k = wv.created[-1]
        assert k["x"] >= 1920 and "view%3Dworkshop" in url and TOKEN not in url   # free monitor
        app.process("White open the workshop", voice=True)
        assert len(wv.created) == 2                                              # no second window
        assert app.process("enlarge it")["text"] == "Done."
        assert app.process("move it to the other monitor")["text"] == "On the other monitor."
        assert app.process("this is not for you", voice=True)["ignored"]
        assert app.process("open the fortnite application")["text"] == "Fine, thanks."  # not in the ini: brain
    finally:
        p.stop()
        brain.shutdown()


def test_config_by_default_and_apps(tmp_path):
    ini = tmp_path / "e.ini"
    ini.write_text("[white]\nname = Sam\nmonitor_workshop = 2\near = no\nlanguage = en-GB\n"
                   "[apps]\nCalculator = cmd:calc.exe\n", encoding="utf-8")
    cfg = read_config(ini)
    assert cfg["name"] == "Sam" and cfg["monitor"] == 1 and cfg["ear"] is False and cfg["language"] == "en-GB"
    assert cfg["apps"] == {"Calculator": "cmd:calc.exe"} and cfg["spoken_yes"] is False
    app = App(cfg, None, None)
    assert "I don't know" in app.launch({"app": "photoshop"})["text"]


def test_example_ini_is_read_by_the_code():
    from pathlib import Path
    cfg = read_config(Path(__file__).resolve().parent / "desktop.ini.example")
    assert cfg["name"] == "Sam" and cfg["update"] and cfg["greet"] and cfg["ear"]
    assert not cfg["audio_local"] and not cfg["spoken_yes"] and cfg["microphone"] is None
    assert cfg["model"] == "small" and "calculator" in cfg["apps"]


# ---------- two workshops ----------

def test_commands_of_two_workshops():
    two = {"action": "two_workshops"}
    assert command_local("open two workshops", {}) == two
    assert command_local("open the workshop on the left monitor", {})["window"]["side"] == "left"
    assert command_local("open a workshop on the right", {})["window"]["side"] == "right"
    assert command_local("pass it to the other workshop", {}) == {"action": "pass_on"}
    assert command_local("merge the workshops", {}) == {"action": "merge"}
    assert command_local("move it to the other monitor", {}) == {"action": "move"}


def test_sides_and_half():
    two = [monitors.screen(1920, 0), monitors.screen(0, 0)]
    assert monitors.sides(two) == (1, 0)
    one = [monitors.screen()]
    assert monitors.sides(one) == (0, 0)
    assert monitors.half(one[0], "right")[:3] == (960, 0, 960)


def test_two_workshops_share_parts(tmp_path):
    cfg = read_config(tmp_path / "missing.ini")
    p, brain = mount()
    wv = WebviewFake()
    app = App(cfg, p, wv)
    p.app = app
    try:
        app.create_mini()
        assert app.process("pass it to the other workshop")["ok"] is False      # there aren't two yet
        r = app.process("White, open two workshops", voice=True)
        assert "one on each monitor" in r["text"]
        left, right = wv.created[-2], wv.created[-1]
        assert left[2]["x"] < 1920 <= right[2]["x"]
        assert "window%3Dworkshop-left" in left[1] and "window%3Dworkshop-right" in right[1]
        # You touch the right workshop and ask to pass the part: the right one is told to send it.
        cookie = enter(p)
        base = f"http://{p.host}"
        headers = {"Cookie": cookie, "Content-Type": "application/json"}
        ask(base + "/_app/spotlight", headers, json.dumps({"window": "workshop-right"}).encode())
        assert app.process("pass it to the other workshop")["ok"]
        _, _, d = ask(base + "/_app/mailbox?window=workshop-right&wait=1", headers)
        assert json.loads(d)["events"] == [{"kind": "send", "to": "workshop-left", "everything": False}]
        # The right one sends the part; it reaches the left one.
        part = [{"kind": "arduino_uno", "turn": 1.57, "scale": 1}]
        body = json.dumps({"to": "workshop-left", "from": "workshop-right", "parts": part}).encode()
        _, _, d = ask(base + "/_app/pass_on", headers, body)
        assert json.loads(d)["ok"]
        _, _, d = ask(base + "/_app/mailbox?window=workshop-left&wait=1", headers)
        assert json.loads(d)["events"][0]["parts"] == part
        # Merge: everything goes to the workshop in use (the right one), so the left one is told.
        assert app.process("merge the workshops")["ok"]
        _, _, d = ask(base + "/_app/mailbox?window=workshop-left&wait=1", headers)
        assert json.loads(d)["events"][0] == {"kind": "send", "to": "workshop-right", "everything": True}
        # Without a session nothing can be left in the mailboxes.
        assert ask(base + "/_app/pass_on", {"Content-Type": "application/json"}, b"{}")[0] == 403
    finally:
        p.stop()
        brain.shutdown()


# ---------- installing programs on the PC (winget) ----------

def test_program_to_install_and_winget_table():
    assert program_to_install("install VLC on my PC") == "vlc"
    assert program_to_install("install htop on the server") is None
    assert program_to_uninstall("uninstall VLC from my PC") == "vlc"
    table = ("Name                Id                   Version  Match       Source\r\n"
             "------------------------------------------------------------------\r\n"
             "VLC media player    VideoLAN.VLC         3.0.21   Moniker: vlc winget\r\n"
             "VLC UWP             9NBLGGH4VVNH         Unknown              msstore\r\n")
    assert winget.read_table(table)[0] == {"name": "VLC media player", "id": "VideoLAN.VLC", "version": "3.0.21"}


def test_installing_on_the_pc_asks_for_a_typed_yes(tmp_path, monkeypatch):
    installed = []
    monkeypatch.setattr(winget, "available", lambda: True)
    monkeypatch.setattr(winget, "search", lambda n: [{"name": "VLC media player", "id": "VideoLAN.VLC", "version": "3.0.21"}])
    monkeypatch.setattr(winget, "install", lambda i: (installed.append(i), (True, "ok"))[1])
    p, brain = mount()
    app = App(read_config(tmp_path / "no.ini"), p, None)
    try:
        r = app.process("White, install VLC on my PC", voice=True)
        assert "VideoLAN.VLC" in r["text"] and 'Type "yes"' in r["text"]
        app.end_speaks = time.time()                     # White has just spoken: conversation open
        assert "type" in app.process("yes", voice=True)["text"] and not installed   # not by voice
        assert app.process("yes")["text"].startswith("Installing VLC")
        for _ in range(50):
            if installed:
                break
            time.sleep(0.05)
        assert installed == ["VideoLAN.VLC"]
    finally:
        p.stop()
        brain.shutdown()


# ---------- commands ----------

class FakeProxy:
    def __init__(self):
        self.alerts = []

    def notify(self, d):
        self.alerts.append(d)

    def message(self, *a, **k):
        return {"text": "brain"}


def test_running_on_the_pc_asks_for_a_typed_yes(tmp_path):
    proxy = FakeProxy()
    app = App(read_config(tmp_path / "no.ini"), proxy, None)
    r = app.process("run echo hello")
    assert "echo hello" in r["text"] and app.pending_run == "echo hello"
    assert "type" in app.process("yes", ear=True)["text"] and app.pending_run   # spoken is not enough
    assert app.process("yes")["text"].startswith("Running")
    for _ in range(50):
        if proxy.alerts:
            break
        time.sleep(0.1)
    assert proxy.alerts and "Done" in proxy.alerts[0]["text"] and app.pending_run is None
    app.process("run ls")
    assert "won't run" in app.process("no")["text"]


def test_spoken_yes_is_opt_in(tmp_path):
    ini = tmp_path / "e.ini"
    ini.write_text("[white]\nspoken_yes = yes\n", encoding="utf-8")
    app = App(read_config(ini), FakeProxy(), None)
    app.process("run echo hi")
    assert app.process("yes", ear=True)["text"].startswith("Running")


def test_commands_of_tab_and_window():
    for f, a in [("close this tab", "close"), ("minimize this tab", "shrink"), ("hide the window", "shrink"),
                 ("minimize the workshop", "shrink"), ("maximize this window", "enlarge")]:
        assert command_local(f, {}) == {"action": a}, f


# ---------- local audio is off unless asked for ----------

def test_audio_local_off_by_default(tmp_path):
    cfg = read_config(tmp_path / "missing.ini")
    assert cfg["audio_local"] is False
    app = App(cfg, None, None)
    assert app.status()["audio_local"] is False
    app.say("hello")          # must not touch the speakers
    app.start_up_ear()
    assert "Local audio is off" in app.alert_ear
    ini = tmp_path / "e.ini"
    ini.write_text("[white]\naudio_local = yes\n", encoding="utf-8")
    assert read_config(ini)["audio_local"] is True


# ---------- portable White (USB) ----------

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
