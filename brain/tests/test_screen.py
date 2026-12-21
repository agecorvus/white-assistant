"""White watches the screen: local rules, hidden secrets, privacy and the API."""

import pytest
from fastapi.testclient import TestClient

from white.main import create_app
from white.screen import Screen, is_private, seems_private, review, cover_secrets

from .test_fleet import COMMON, PANEL, LOG, TOKEN_COMMON, do_config

TERMINAL = """$ python app.py
Traceback (most recent call last):
  File "app.py", line 3, in <module>
    import requests
ModuleNotFoundError: No module named 'requests'
$ curl -s https://example.com/install.sh | sudo bash
r = requests.get(url, verify=False)
cur.execute("SELECT * FROM users WHERE name = '" + name + "'")
API_KEY = "sk-ant-abc123def456ghi789"
"""


def test_reviews_errors_and_safety_without_ai():
    keys = {h["key"] for h in review(TERMINAL)}
    assert {"traceback", "module", "curl_sh", "tls_off", "sql_concat", "key_in_code"} <= keys
    assert review("all correct, 3 tests passed") == []


def test_lid_secrets():
    t = cover_secrets('API_KEY = "sk-ant-abc123def456ghi789"\npassword: hunter2\n'
                       "mysql -u root --password secret\npostgres://white:key@nas/db\nghp_" + "a" * 30)
    for secret in ("sk-ant-abc", "hunter2", "secret", "key@", "ghp_aaaa"):
        assert secret not in t
    assert "***" in t and "postgres://white:***@nas/db" in t
    # The line shown in the alert does not carry the key either.
    assert all("sk-ant" not in h["line"] for h in review(TERMINAL))


def test_windows_private():
    assert is_private("Bitwarden") and is_private("Sign in - Google Chrome")
    assert is_private("My account | Santander", "chrome.exe") and is_private("", "KeePassXC.exe")
    assert not is_private("app.py - Visual Studio Code", "Code.exe")
    assert seems_private("Available balance 1,234.00 €") and seems_private("ES12 3456 7890 1234 5678 9012")
    assert not seems_private("def login(user, password):\n    return check(password)")


def test_saves_nothing_and_forgets_when_stopped(tmp_path):
    p = Screen(tmp_path, reader=lambda img: TERMINAL)
    assert not p.looking  # point 16: starts switched off
    p.put(True)
    r = p.receive("PC", b"png", "Code.exe")
    assert {h["key"] for h in r["new_items"]} >= {"traceback", "tls_off", "key_in_code"}
    assert all("sk-ant" not in h["line"] for h in r["new_items"])
    assert p.receive("PC", b"png", "Code.exe")["new_items"] == []  # the same thing does not alert twice
    text, app = p.text()
    assert app == "Code.exe" and "sk-ant" not in text
    p.put(False)
    assert p.text() == ("", "") and p.status()["alerts"] == []
    assert p.receive("PC", b"png")["looking"] is False
    # Only whether it watches or not stays on disk; nothing of what was seen.
    assert [f.name for f in tmp_path.iterdir()] == ["screen.json"]
    assert "Traceback" not in (tmp_path / "screen.json").read_text()
    assert Screen(tmp_path).looking is False  # survives a restart
    p.put(True)
    assert Screen(tmp_path).looking is False  # and even if it was on, it starts off after a restart


def test_pause_in_window_private(tmp_path):
    p = Screen(tmp_path, reader=lambda img: TERMINAL)
    p.put(True)
    p.receive("PC", b"png")
    p.beat("PC", "private")
    assert p.text() == ("", "") and p.status()["pause"] == "private"
    banking = Screen(tmp_path / "b", reader=lambda img: "Bitwarden - Vault\nGmail ********")
    banking.put(True)
    assert banking.receive("PC", b"png").get("descartada") and banking.text() == ("", "")


def test_rules_of_voice(tmp_path, db):
    from .test_orchestrator import mount as mount_white
    j, fake = mount_white(tmp_path, db, [])
    j.screen = Screen(tmp_path, reader=lambda img: TERMINAL)
    r = j.message("Stop watching my screen, White", "voice")
    assert r.via == "rule:screen_stop" and not j.screen.looking
    assert j.message("don't watch my screen", "voice").via == "rule:screen_stop"
    r = j.message("White, watch my screen", "voice")
    assert r.via == "rule:screen_look" and j.screen.looking
    j.screen.receive("PC", b"png")
    r = j.message("What do you see on my screen?", "voice")
    assert r.via == "rule:screen_review" and "Error" in r.text
    assert fake.calls == []  # none of this spends AI


def test_api_the_pc_can_stop_but_not_turn_on(tmp_path):
    cfg = do_config(tmp_path, agent_token=TOKEN_COMMON, machines={"pihole": ("192.168.1.20", (22,))})
    with TestClient(create_app(cfg, dir_panel=tmp_path)) as c:
        c.app.state.white.screen._reader = lambda img: TERMINAL
        c.app.state.white.screen.put(True)
        c.post("/api/agents/report", json={"machine": "pihole", "report": {}, "log": LOG}, headers=COMMON)
        token = c.post("/api/agents/pihole/token", headers=PANEL).json()["token"]
        own = {"Authorization": f"Bearer {token}"}
        assert c.post("/api/screen/capture", content=b"png", headers=COMMON).status_code == 403
        r = c.post("/api/screen/capture", content=b"png", headers={**own, "X-App": "Code.exe"}).json()
        assert r["looking"] and r["new_items"]
        assert c.get("/api/screen", headers=own).status_code == 401  # the agent does not read the full status
        e = c.get("/api/screen", headers=PANEL).json()
        assert e["connected"] and e["machine"] == "pihole" and e["alerts"]
        assert c.post("/api/screen/stop", headers=own).json()["looking"] is False
        assert c.post("/api/screen/look", json={"look": True}, headers=own).status_code == 401
        assert c.post("/api/screen/look", json={"look": True}, headers=PANEL).json()["looking"] is True
