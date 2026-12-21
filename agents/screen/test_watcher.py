"""Pruebas del vigía de pantalla (sin pantalla: se simulan la ventana, la captura y el cerebro)."""

import struct
import zlib

import screen_watcher as v


def test_png_valid():
    rgb = bytes([255, 0, 0] * 4 + [0, 0, 255] * 4)       # 4×2
    data = v.png(4, 2, rgb)
    assert data.startswith(b"\x89PNG\r\n\x1a\n")
    width, height = struct.unpack(">II", data[16:24])
    assert (width, height) == (4, 2)
    idat = data[data.index(b"IDAT") + 4: data.index(b"IEND") - 8]
    raw = zlib.decompress(idat)
    assert raw == b"\x00" + rgb[:12] + b"\x00" + rgb[12:]


def test_bgra_to_rgb():
    assert v.bgra_a_rgb(bytes([1, 2, 3, 255, 4, 5, 6, 255])) == bytes([3, 2, 1, 6, 5, 4])


def test_private():
    assert v.is_private("Bitwarden") and v.is_private("Iniciar sesión – Cuenta de Google")
    assert v.is_private("Banca online | BBVA") and v.is_private("", "KeePassXC")
    assert not v.is_private("main.py - Visual Studio Code", "Code.exe")


class BrainFake:
    def __init__(self, looking=True):
        self.looking, self.captures, self.latidos, self.stops = looking, [], [], 0

    def heartbeat(self, pause=""):
        self.latidos.append(pause)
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
    monkeypatch.setattr(v, "window_enabled", lambda: v.Window(title, process, (0, 0, 100, 100)))
    monkeypatch.setattr(v, "grab", lambda ven: (2, 1, bytes(6)))
    return vig


def test_captures_without_repeating(monkeypatch):
    vig = prepare(monkeypatch)
    vig.step()          # primero pregunta si mira
    vig.step()
    vig.step()          # misma imagen: solo latido
    assert len(vig.brain.captures) == 1 and vig.brain.captures[0] == (b"\x89PNG\r\n\x1a\n", "Code.exe")
    states = [vig.status.get_nowait() for _ in range(vig.status.qsize())]
    assert any(e[2] == "⚠ chmod 777 no" for e in states)


def test_window_private_does_not_capture(monkeypatch):
    vig = prepare(monkeypatch, title="Bitwarden", process="Bitwarden.exe")
    for _ in range(3):
        vig.step()
    assert vig.brain.captures == [] and vig.brain.latidos[-1] == "private"


def test_window_unknown_does_not_capture(monkeypatch):
    vig = prepare(monkeypatch, title=None)
    vig.step()
    vig.step()
    assert vig.brain.captures == []


def test_stop_is_immediate_and_does_not_come_back_alone(monkeypatch):
    vig = prepare(monkeypatch)
    vig.step()
    vig.stop()
    vig._stop_remote()           # (en la app va en un hilo)
    vig.brain.looking = True    # aunque el cerebro dijera «mirando» enseguida...
    vig.step()
    assert vig.looking is False and vig.brain.captures == [] and vig.brain.stops >= 1
