"""Tests of the screen watcher (no screen: the window, the capture and the brain are faked)."""

import struct
import zlib

import images
import privacy
import watcher as v
from window import Window


def test_png_valid():
    rgb = bytes([255, 0, 0] * 4 + [0, 0, 255] * 4)       # 4x2
    data = images.png(4, 2, rgb)
    assert data.startswith(b"\x89PNG\r\n\x1a\n")
    width, height = struct.unpack(">II", data[16:24])
    assert (width, height) == (4, 2)
    idat = data[data.index(b"IDAT") + 4: data.index(b"IEND") - 8]
    raw = zlib.decompress(idat)
    assert raw == b"\x00" + rgb[:12] + b"\x00" + rgb[12:]


def test_bgra_to_rgb():
    assert images.bgra_to_rgb(bytes([1, 2, 3, 255, 4, 5, 6, 255])) == bytes([3, 2, 1, 6, 5, 4])


def test_private():
    assert privacy.is_private("Bitwarden") and privacy.is_private("Sign in - Google Accounts")
    assert privacy.is_private("Online banking | BBVA") and privacy.is_private("", "KeePassXC")
    assert not privacy.is_private("main.py - Visual Studio Code", "Code.exe")


def test_private_words_of_your_own():
    extra = privacy.extra_words(" My Credit Union , ")
    assert privacy.is_private("My credit union - Home", extra=extra)
    assert not privacy.is_private("main.py", extra=extra)


class BrainFake:
    def __init__(self, looking=True):
        self.looking, self.captures, self.beats, self.stops = looking, [], [], 0

    def heartbeat(self, pause=""):
        self.beats.append(pause)
        return {"looking": self.looking}

    def capture(self, image, app):
        self.captures.append((image[:8], app))
        return {"looking": self.looking, "new_items": [{"kind": "safety", "advice": "chmod 777 no"}]}

    def stop(self):
        self.stops += 1
        self.looking = False
        return {"looking": False}


def prepare(monkeypatch, title="main.py - VS Code", process="Code.exe", looking=True):
    vig = v.Watcher({"AGENT_TOKEN": "x"})
    vig.brain = BrainFake(looking)
    monkeypatch.setattr(v.capture, "active_window", lambda: Window(title, process, (0, 0, 100, 100)))
    monkeypatch.setattr(v.capture, "grab", lambda w: (2, 1, bytes(6)))
    return vig


def test_captures_without_repeating(monkeypatch):
    vig = prepare(monkeypatch)
    vig.step()          # first it asks whether it should look
    vig.step()
    vig.step()          # same image: heartbeat only
    assert len(vig.brain.captures) == 1 and vig.brain.captures[0] == (b"\x89PNG\r\n\x1a\n", "Code.exe")
    states = [vig.status.get_nowait() for _ in range(vig.status.qsize())]
    assert any(e[2] == "⚠ chmod 777 no" for e in states)


def test_window_private_does_not_capture(monkeypatch):
    vig = prepare(monkeypatch, title="Bitwarden", process="Bitwarden.exe")
    for _ in range(3):
        vig.step()
    assert vig.brain.captures == [] and vig.brain.beats[-1] == "private"


def test_window_unknown_does_not_capture(monkeypatch):
    vig = prepare(monkeypatch, title=None)
    vig.step()
    vig.step()
    assert vig.brain.captures == []


def test_stop_is_immediate_and_does_not_come_back_alone(monkeypatch):
    vig = prepare(monkeypatch)
    vig.step()
    vig.stop()
    vig._stop_remote()           # (in the app it runs in a thread)
    vig.brain.looking = True    # even if the brain said "looking" right away...
    vig.step()
    assert vig.looking is False and vig.brain.captures == [] and vig.brain.stops >= 1
