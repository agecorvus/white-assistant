"""Memory in the vault (phase 3): notes, daily, search and summary."""

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from white.tools.memory import content_weekly
from white.main import create_app
from white.memory import Vault, key_project, chunk

from .conftest import TOKEN, ClockFixed, do_config

HEADER = {"Authorization": f"Bearer {TOKEN}"}
MADRID = ZoneInfo("Europe/Madrid")


@pytest.fixture
def vault_dir(tmp_path):
    root = tmp_path / "vault"
    (root / "20-Areas").mkdir(parents=True)
    (root / "20-Areas" / "Router.md").write_text(
        "# Router\n\nRouter at 192.168.1.1.\n\n## Wifi\n\nMain network on 5 GHz.\n")
    (root / ".obsidian").mkdir()
    (root / ".obsidian" / "secret.md").write_text("do not index this: password")
    (root / "80-White").mkdir()
    return root


@pytest.fixture
def client(tmp_path, vault_dir):
    cfg = do_config(tmp_path / "data", claude_key="", dir_vault=vault_dir)
    with TestClient(create_app(cfg, dir_panel=tmp_path / "no")) as c:
        yield c


def say(client, text):
    r = client.post("/api/message", headers=HEADER, json={"text": text, "channel": "panel"})
    assert r.status_code == 200
    return r.json()


def test_key_project():
    assert key_project("the Trading Bot") == key_project("bot trading") == key_project("TRADING BOT")
    assert key_project("Jarvís") == "white"


def test_chunk_removes_metadata():
    assert chunk("---\ntype: service\n---\n# T\n\nhello") == [("T", "hello")]


def test_chunk_respects_sections():
    chunks = chunk("# A\n\none\n\n## B\n\n" + "x" * 1500)
    assert chunks[0] == ("A", "one")
    assert [t for t, _ in chunks[1:]] == ["B", "B", "B"]


def test_note_this_down_keeps_accents(client, vault_dir):
    r = say(client, "White, note this down: buy 220 Ω resistors and a relay")
    assert r["via"] == "rule:jot" and r["tokens"] == 0
    notes = list((vault_dir / "80-White" / "Notes").glob("*.md"))
    assert len(notes) == 1
    assert "buy 220 Ω resistors and a relay _(panel)_" in notes[0].read_text()


def test_daily_and_where_was_i(client, vault_dir):
    say(client, "diary trading bot: adjusted the stop loss to 2%")
    say(client, "diary of the trading bot: tested on paper with BTC")
    files = list((vault_dir / "80-White" / "Daily").glob("*.md"))
    assert [a.name for a in files] == ["Trading bot.md"]  # the same project
    text = files[0].read_text()
    assert text.count("## ") == 1 and "tested on paper with BTC" in text

    r = say(client, "Where did I leave off with the bot?")
    assert r["via"] == "rule:where"
    assert "stop loss to 2%" in r["text"] and "paper with BTC" in r["text"]


def test_search_in_notes_da_fragments(client):
    r = say(client, "search my notes for the wifi")
    assert r["via"] == "rule:search"
    assert "20-Areas/Router" in r["text"] and "\"5" not in r["text"]
    assert '"Wifi"' in r["text"] or "Wifi" in r["text"]


def test_does_not_index_obsidian(client):
    r = client.get("/api/notes/search", params={"q": "password"}, headers=HEADER).json()
    assert r == []


def test_lookup_without_syntax_fts_injected(client):
    r = client.get("/api/notes/search", params={"q": 'router" OR text:*'}, headers=HEADER)
    assert r.status_code == 200 and r.json()[0]["note"] == "20-Areas/Router"


def test_the_lookup_ve_notes_new(client, vault_dir):
    assert say(client, "search my notes for toaster")["text"].startswith("I can't find")
    (vault_dir / "20-Areas" / "Toaster.md").write_text("The toaster is in the workshop.")
    assert "Toaster" in say(client, "search my notes for toaster")["text"]


def test_only_writes_in_its_folder(tmp_path, vault_dir):
    b = Vault(vault_dir, "80-White", tmp_path, "Europe/Madrid")
    with pytest.raises(PermissionError):
        b._write(vault_dir / "80-White" / ".." / "20-Areas" / "Router.md", "", "wrong")
    name = b.note_daily("../../20-Areas/Router", "odd attempt")
    assert (vault_dir / "80-White" / "Daily" / f"{name}.md").exists()
    assert "odd attempt" not in (vault_dir / "20-Areas" / "Router.md").read_text()


def test_mode_query_does_not_write(tmp_path, vault_dir):
    cfg = do_config(tmp_path / "d", claude_key="", dir_vault=vault_dir, mode="query")
    with TestClient(create_app(cfg, dir_panel=tmp_path / "no")) as c:
        r = say(c, "note this down: something")
        assert "only look things up" in r["text"]
        assert not (vault_dir / "80-White" / "Notes").exists()
        assert "Router" in say(c, "search my notes for router")["text"]  # reading, yes


def test_without_vault(tmp_path):
    with TestClient(create_app(do_config(tmp_path, claude_key=""), dir_panel=tmp_path / "no")) as c:
        assert "is not connected" in say(c, "note this down: hello")["text"]


def test_weekly_summary(tmp_path, vault_dir, db):
    from white.spending import ControlSpending
    clock = ClockFixed(datetime(2026, 12, 2, 18, 0, tzinfo=MADRID))  # Wednesday
    b = Vault(vault_dir, "80-White", tmp_path, "Europe/Madrid", clock)
    b.note_daily("White", "phase 2 finished")
    b.jot("buy cables")
    spending = ControlSpending(do_config(tmp_path), db, clock)
    spending.record("claude", "claude-opus-5-5", 1000, 500, "trial")

    clock.now = datetime(2026, 12, 6, 21, 30, tzinfo=MADRID)  # Sunday
    path = b.write_weekly(content_weekly(b, spending))
    text = (vault_dir / path).read_text()
    assert path.endswith("2026-W49.md")
    assert "[[White]]" in text and "2026-12-02: 18:00 phase 2 finished" in text
    assert "1 note" in text and "claude: 0.01 $ (1500 tokens)" in text
    assert b.write_weekly(content_weekly(b, spending)) is None  # only once
