"""Downloads of the desktop app and the watcher: only code, never secrets, and with a token."""

import io
import zipfile

from fastapi.testclient import TestClient

from white.downloads import pack
from white.main import create_app

from .test_api import HEADER
from .conftest import do_config

AGENT = {"Authorization": "Bearer " + "a" * 40}


def mount(tmp_path):
    root = tmp_path / "downloads"
    app = root / "desktop"
    (app / "web").mkdir(parents=True)
    (app / "web" / "mini.js").write_text("// orb")
    (app / "white_desktop.py").write_text("print('hello')")
    (app / "desktop.ini.example").write_text("[white]")
    (app / "desktop.ini").write_text("token = secret")
    (app / "watcher.env").write_text("AGENT_TOKEN=secret")
    (app / ".git").mkdir()
    (app / ".git" / "config").write_text("x")
    (app / "__pycache__").mkdir()
    (app / "__pycache__" / "a.py").write_text("x")
    return root


def test_zip_only_with_code(tmp_path):
    root = mount(tmp_path)
    z = zipfile.ZipFile(io.BytesIO(pack(root, "desktop")))
    assert sorted(z.namelist()) == ["white-desktop/desktop.ini.example",
                                    "white-desktop/web/mini.js",
                                    "white-desktop/white_desktop.py"]
    assert pack(root, "../etc") is None and pack(root, "screen") is None


def test_endpoint_with_token(tmp_path, monkeypatch):
    monkeypatch.setenv("WHITE_DOWNLOADS", str(mount(tmp_path)))
    with TestClient(create_app(do_config(tmp_path, claude_key=""), dir_panel=tmp_path / "no")) as c:
        assert c.get("/api/downloads/desktop.zip").status_code == 401
        r = c.get("/api/downloads/desktop.zip", headers=HEADER)
        assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
        assert b"secret" not in r.content
        listing = c.get("/api/downloads", headers=HEADER).json()["downloads"]
        assert {d["name"]: d["has"] for d in listing} == {"desktop": True, "screen": False, "windows_agent": False, "usb": False}
        assert c.get("/api/downloads/nothing.zip", headers=HEADER).status_code == 404


def test_usb_ya_packed(tmp_path):
    from white.downloads import path_done
    root = mount(tmp_path)
    assert path_done(root, "usb") is None                 # not been prepared yet
    (root / "usb").mkdir()
    (root / "usb" / "White-USB.zip").write_bytes(b"PK")
    assert path_done(root, "usb").name == "White-USB.zip"
    assert path_done(root, "desktop") is None and pack(root, "usb") is None


def test_software_agent_windows(tmp_path, monkeypatch):
    root = tmp_path / "downloads"
    (root / "windows_agent").mkdir(parents=True)
    (root / "windows_agent" / "windows_agent.py").write_text('VERSION = "9-windows"\ndef main(): pass\n')
    monkeypatch.setenv("WHITE_DOWNLOADS", str(root))
    with TestClient(create_app(do_config(tmp_path, claude_key="", agent_token="a" * 40), dir_panel=tmp_path / "no")) as c:
        assert c.get("/api/agents/software/windows").status_code == 401
        r = c.get("/api/agents/software/windows", headers=AGENT)
        assert r.status_code == 200
        d = r.json()
        assert d["version"] == "9-windows" and len(d["sha256"]) == 64 and "def main" in d["code"]
