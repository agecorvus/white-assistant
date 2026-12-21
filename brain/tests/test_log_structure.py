"""Point 18: each action leaves its full line, without secrets, with retention and undo by id."""

import json
import sqlite3
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from white.db import BaseData
from white.log import LogActions, pin_down_command, drop_command, add_up_ai

from .conftest import do_config
from .test_undo import mount

FIELDS = {"hour", "who", "channel", "command", "action", "parameters", "result",
          "reversible", "id_undo", "ai", "cost"}


def _lines(path):
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def test_the_line_has_every_field(tmp_path, db):
    reg = LogActions(db, tmp_path / "a.jsonl")
    reg.note("turn_on_light", "user", "voice", {"living_room": "living room"}, "done", True, command="turn on the light")
    line = _lines(tmp_path / "a.jsonl")[0]
    assert FIELDS <= set(line)
    assert line["command"] == "turn on the light" and line["result"] == "ok"
    assert line["ai"] == "none" and line["cost"] == 0.0


def test_the_secrets_are_masked_in_database_and_file(tmp_path, db):
    reg = LogActions(db, tmp_path / "a.jsonl")
    secret = "sk-ant-api03-ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    reg.note("config", "user", "panel", {"token": "tok-12345678", "password": "hunter2hunter2",
                                              "key": secret, "name": "ok"},
               f"use {secret}", True, command=f"save the key {secret}")
    text = (tmp_path / "a.jsonl").read_text(encoding="utf-8")
    dumped = json.dumps([dict(f) for f in db._conn.execute("SELECT * FROM actions")])
    for wrong in (secret, "tok-12345678", "hunter2hunter2"):
        assert wrong not in text and wrong not in dumped
    assert _lines(tmp_path / "a.jsonl")[0]["parameters"]["token"] == "***"


def test_status_simulated_and_failure(tmp_path, db):
    reg = LogActions(db, tmp_path / "a.jsonl")
    reg.note("turn_off_pc (trial)", "user", "panel", {}, "simulated", True)
    reg.note("x", "user", "panel", {}, "bad", False)
    a, b = _lines(tmp_path / "a.jsonl")
    assert a["result"] == "simulated" and b["result"] == "failure"
    assert [f["action"] for f in reg.search(10, True)] == ["x"]


def test_ai_and_command_by_context(tmp_path, db):
    reg = LogActions(db, tmp_path / "a.jsonl")
    marks = pin_down_command("what time is it")
    try:
        add_up_ai("claude", 0.0003)
        reg.note("hour", "user", "telegram", {}, "ok", True)
    finally:
        drop_command(marks)
    reg.note("other", "user", "telegram", {}, "ok", True)
    a, b = _lines(tmp_path / "a.jsonl")
    assert (a["command"], a["ai"], a["cost"]) == ("what time is it", "claude", 0.0003)
    assert (b["command"], b["ai"]) == ("", "none")


def test_purge_retention_in_base_and_file(tmp_path, db):
    reg = LogActions(db, tmp_path / "a.jsonl")
    reg.note("fresh", "user", "panel", {}, "ok", True)
    old = (datetime.now(ZoneInfo("Europe/Madrid")) - timedelta(days=200)).isoformat(timespec="seconds")
    with db.cursor() as cur:
        cur.execute("UPDATE actions SET ts = ?", (old,))
    reg.note("recent", "user", "panel", {}, "ok", True)
    # Rewrites the first line of the file with an old date.
    ls = _lines(tmp_path / "a.jsonl")
    ls[0]["hour"] = ls[0]["ts"] = old
    (tmp_path / "a.jsonl").write_text("\n".join(json.dumps(x) for x in ls) + "\n", encoding="utf-8")
    reg.purge(90)
    assert [f["action"] for f in reg.latest(10)] == ["recent"]
    assert [x["action"] for x in _lines(tmp_path / "a.jsonl")] == ["recent"]


def test_migration_of_an_old_database(tmp_path):
    path = tmp_path / "old.sqlite3"
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE actions (id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, who TEXT, "
                "channel TEXT, action TEXT, parameters TEXT, result TEXT, ok INTEGER)")
    conn.execute("INSERT INTO actions (ts,who,channel,action,parameters,result,ok) "
                "VALUES ('2026-01-01T10:00:00','u','panel','a','{}','r',0)")
    conn.commit()
    conn.close()
    reg = LogActions(BaseData(path), tmp_path / "a.jsonl")
    f = reg.latest(5)[0]
    assert f["status"] == "failure" and f["ai"] == "none" and f["reversible"] is False


def test_undo_by_id_from_the_log(tmp_path, db):
    j, _, _ = mount(tmp_path, db)
    j.message("remind me tomorrow at 9 to call the plumber", "panel")
    row = next(a for a in j.log.latest(20) if a["reversible"])
    assert row["command"].startswith("remind me")
    ok, text = j.undo.apply(j._ctx("user", "panel"), int(row["id_undo"]))
    assert ok and "Undone" in text and j.reminders.active() == []
    ok2, text2 = j.undo.apply(j._ctx("user", "panel"), int(row["id_undo"]))
    assert not ok2 and "already" in text2
