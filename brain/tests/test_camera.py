"""Server camera seen from the brain: settings, rules and API."""

import pytest
from fastapi.testclient import TestClient

from white import camera as module
from white.main import create_app

from .test_fleet import PANEL, do_config


def test_settings_are_saved_and_validated(tmp_path):
    c = module.Camera("http://camera:8600", "t", tmp_path)
    assert c.settings() == {"turn": 0, "flip_h": False, "flip_v": False, "size": 1}
    c.adjust({"turn": 180, "flip_h": True})
    assert module.Camera("http://x", "t", tmp_path).settings() == {"turn": 180, "flip_h": True, "flip_v": False, "size": 1}
    with pytest.raises(ValueError):
        c.adjust({"turn": 45})


def test_by_voice_and_by_the_api(tmp_path, monkeypatch):
    requested_items = []
    status = {"lit": False}

    def fake(self, path, method="GET"):
        requested_items.append(path)
        if path == "/photo.jpg":
            if not status["lit"]:
                raise module.WithoutCamera("apagada")
            return b"jpeg"
        if path != "/status":
            status["lit"] = path == "/turn_on"
        return b'{"lit": true}' if status["lit"] else b'{"lit": false}'

    monkeypatch.setattr(module.Camera, "_ask", fake)
    monkeypatch.setenv("WHITE_CAMERA", "http://camera:8600")
    with TestClient(create_app(do_config(tmp_path), dir_panel=tmp_path)) as c:
        assert c.get("/api/camera").status_code == 401
        assert c.get("/api/camera/photo").status_code == 401
        assert c.get("/api/camera/photo", headers=PANEL).status_code == 503
        c.post("/api/message", json={"text": "White, turn on the camera", "channel": "voice"}, headers=PANEL)
        assert status["lit"]
        assert c.get("/api/camera/photo", headers=PANEL).content == b"jpeg"
        c.post("/api/message", json={"text": "turn off the camera", "channel": "voice"}, headers=PANEL)
        assert not status["lit"]


def test_no_camera_in_query_mode(tmp_path, monkeypatch):
    monkeypatch.setenv("WHITE_CAMERA", "http://camera:8600")
    with TestClient(create_app(do_config(tmp_path, mode="query"), dir_panel=tmp_path)) as c:
        assert c.get("/api/camera", headers=PANEL).status_code == 403


def test_size_valid_and_by_voice_in_silence(tmp_path, monkeypatch):
    status = {"lit": True}
    monkeypatch.setattr(module.Camera, "_ask", lambda self, path, *a, **k: b'{"lit": true}')
    monkeypatch.setenv("WHITE_CAMERA", "http://camera:8600")
    with TestClient(create_app(do_config(tmp_path), dir_panel=tmp_path)) as c:
        assert c.post("/api/camera/settings", json={"size": 9}, headers=PANEL).status_code == 422
        r = c.post("/api/message", json={"text": "make the camera bigger", "channel": "voice"}, headers=PANEL)
        assert r.json()["text"] == ""            # by voice, without saying anything
        assert c.get("/api/camera", headers=PANEL).json()["settings"]["size"] == 2
        r = c.post("/api/message", json={"text": "put the camera in full screen", "channel": "voice"}, headers=PANEL)
        assert c.get("/api/camera", headers=PANEL).json()["settings"]["size"] == 4
