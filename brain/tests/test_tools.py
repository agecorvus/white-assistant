"""Tools, confirmations and rules."""

import socket
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from white.conversation import Conversation
from white.spending import ControlSpending
from white.tools import LOG, load_all_of
from white.main import create_app
from white.core import White
from white.pending_items import PendingItems
from white.log import LogActions

from .conftest import TOKEN, do_config

HEADER = {"Authorization": f"Bearer {TOKEN}"}


class FleetFake:
    """Fake fleet: notes what is asked and says it is done."""

    def __init__(self):
        self.calls = []

    def order(self, machine, action, params, trial, who, channel):
        self.calls.append({"machine": machine, "action": action, "params": params, "trial": trial})
        return [len(self.calls)]

    def wait_for(self, ids):
        return [{"id": i, "machine": self.calls[i - 1]["machine"], "action": self.calls[i - 1]["action"],
                 "params": self.calls[i - 1]["params"], "trial": self.calls[i - 1]["trial"],
                 "status": "done", "output": "ok"} for i in ids]


def do_white(tmp_path, db, clock=None, fleet=None, **changes):
    cfg = do_config(tmp_path, claude_key="", **changes)
    spending = ControlSpending(cfg, db)
    log = LogActions(db, tmp_path / "actions.jsonl")
    pend = PendingItems(db, cfg.zone_hourly, cfg.minutes_pending, clock)
    return White(cfg, spending, log, pend, Conversation(db, cfg.zone_hourly), fleet=fleet)


# ---------- tool registry ----------

def test_tools_registered():
    names = set(load_all_of())
    assert {"date_time", "show_spending", "delete_history",
            "machines_status", "turn_on_pc", "open_panel"} <= names


@pytest.mark.parametrize("name", ["turn_on_pc", "delete_history"])
def test_actions_delicate_ask_for_confirmation(name):
    h = load_all_of()[name]
    assert h.confirm and h.control


def test_schemas_valid_for_claude():
    for h in load_all_of().values():
        e = h.schema_claude()
        assert e["name"] == h.name and e["description"]
        assert e["input_schema"]["type"] == "object"


def test_validate_parameters():
    h = load_all_of()["date_time"]
    assert h.validate({}) is None
    assert "Unknown" in h.validate({"x": 1})


# ---------- machine status ----------

def test_machines_status_detects_online_and_offline(tmp_path, db):
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen()
    port = server.getsockname()[1]
    free = socket.socket(); free.bind(("127.0.0.1", 0)); closed = free.getsockname()[1]; free.close()
    j = do_white(tmp_path, db, machines={
        "alive": ("127.0.0.1", (port,)), "muerto": ("127.0.0.1", (closed,))})
    res, pend = j.run("machines_status", {}, "user", "api")
    server.close()
    assert pend is None
    status = {e["name"]: e["online"] for e in res.data["machines"]}
    assert status == {"alive": True, "muerto": False}
    assert "Off" in res.text


# ---------- confirmations ----------

def test_turn_on_pc_stays_pending_and_does_not_run(tmp_path, db):
    j = do_white(tmp_path, db)
    res, pend = j.run("turn_on_pc", {}, "user", "panel")
    assert pend and "confirmation" in res.text
    assert j.log.latest() == []  # nothing run yet
    assert j.pending_items.open_ones()[0]["tool"] == "turn_on_pc"


def test_turn_on_pc_sends_trial_and_then_the_real_packet(tmp_path, db):
    fleet = FleetFake()
    j = do_white(tmp_path, db, fleet=fleet)
    _, pend = j.run("turn_on_pc", {}, "user", "panel")
    j.confirm(pend, "user", "panel")
    assert [(c["machine"], c["action"], c["trial"]) for c in fleet.calls] == [
        ("pihole", "turn_on_machine", True), ("pihole", "turn_on_machine", False)]
    assert all(c["params"] == {"mac": "aa:bb:cc:dd:ee:ff"} for c in fleet.calls)


def test_turn_on_pc_without_fleet_does_not_available(tmp_path, db):
    j = do_white(tmp_path, db)
    _, pend = j.run("turn_on_pc", {}, "user", "panel")
    assert not j.confirm(pend, "user", "panel").ok


def test_turn_on_pc_without_mac_says_what_missing(tmp_path, db):
    j = do_white(tmp_path, db, fleet=FleetFake(), pc_mac="")
    _, pend = j.run("turn_on_pc", {}, "user", "panel")
    res = j.confirm(pend, "user", "panel")
    assert not res.ok and "PC_MAC" in res.text


def test_confirm_runs_only_once_and_records(tmp_path, db):
    j = do_white(tmp_path, db)
    j.conversation.note("user", "hello", "panel")
    _, pend = j.run("delete_history", {}, "user", "panel")
    res = j.confirm(pend, "user", "panel")
    assert res.ok and "1 message" in res.text
    assert not j.confirm(pend, "user", "panel").ok  # second time: no
    actions = j.log.latest()
    assert [a["action"] for a in actions] == ["delete_history"]


def test_cancel(tmp_path, db):
    j = do_white(tmp_path, db)
    _, pend = j.run("delete_history", {}, "user", "panel")
    assert j.cancel(pend, "user", "panel").ok
    assert not j.confirm(pend, "user", "panel").ok
    assert j.pending_items.open_ones() == []


def test_pending_expires(tmp_path, db, clock):
    j = do_white(tmp_path, db, clock=clock)
    _, pend = j.run("delete_history", {}, "user", "panel")
    clock.now += timedelta(minutes=11)
    assert j.pending_items.open_ones() == []
    assert not j.confirm(pend, "user", "panel").ok


def test_mode_query_blocks_control(tmp_path, db):
    j = do_white(tmp_path, db, mode="query")
    res, pend = j.run("turn_on_pc", {}, "user", "panel")
    assert pend is None and not res.ok
    assert "turn_on_pc" not in [h.name for h in j.available()]
    assert "machines_status" in [h.name for h in j.available()]


# ---------- rules (0 tokens) ----------

@pytest.mark.parametrize("text,via", [
    ("How are my mini PCs, the NAS and the bot?", "rule:machines"),
    ("White, turn on the PC", "rule:turn_on_pc"),
    ("What time is it?", "rule:hour"),
    ("White, open the panel", "rule:panel"),
    ("delete the history", "rule:delete_history"),
    ("hello white", "rule:hello"),
])
def test_rules_without_tokens(tmp_path, db, text, via):
    j = do_white(tmp_path, db)
    r = j.message(text, "panel")
    assert r.via == via and r.tokens == 0


def test_yes_confirms_the_last_pending(tmp_path, db):
    j = do_white(tmp_path, db, fleet=FleetFake())
    r = j.message("turn on the pc", "panel")
    assert r.pending_items
    r2 = j.message("Yes", "panel")
    assert r2.via == "rule:yes" and j.pending_items.open_ones() == []
    assert j.pending_items.open_ones() == []


def test_no_means_cancel(tmp_path, db):
    j = do_white(tmp_path, db)
    j.message("turn on the pc", "panel")
    assert "Cancelled" in j.message("no", "panel").text


def test_yes_without_anything_pending(tmp_path, db):
    j = do_white(tmp_path, db)
    assert "There is nothing" in j.message("yes", "panel").text


def test_history_common_and_alternating(tmp_path, db):
    j = do_white(tmp_path, db)
    j.message("hello", "panel")
    j.message("what time is it?", "telegram")
    roles = [m["role"] for m in j.conversation.for_claude()]
    assert roles == ["user", "assistant", "user", "assistant"]


# ---------- API ----------

def test_api_confirm_and_mode_query(tmp_path):
    cfg = do_config(tmp_path, claude_key="")
    with TestClient(create_app(cfg, dir_panel=tmp_path / "no")) as c:
        r = c.post("/api/message", headers=HEADER, json={"text": "turn on the pc", "channel": "panel"})
        pend = r.json()["pending_items"][0]
        assert c.get("/api/pending_items", headers=HEADER).json()[0]["id"] == pend
        assert c.post(f"/api/pending_items/{pend}/cancel", headers=HEADER).json()["ok"]

    cfg2 = do_config(tmp_path, claude_key="", mode="query")
    with TestClient(create_app(cfg2, dir_panel=tmp_path / "no")) as c:
        assert c.post("/api/pending_items/1/confirm", headers=HEADER).status_code == 403


def test_panel_static_and_headers(tmp_path):
    panel = tmp_path / "panel"
    panel.mkdir()
    (panel / "index.html").write_text("<h1>White</h1>")
    with TestClient(create_app(do_config(tmp_path, claude_key=""), dir_panel=panel)) as c:
        r = c.get("/")
        assert r.status_code == 200 and "White" in r.text
        assert "default-src 'self'" in r.headers["content-security-policy"]
        assert c.get("/api/status").status_code == 401  # the API is still protected
