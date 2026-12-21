""""Undo the last thing" and warning about the irreversible ones (robustness)."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from white.agents import ReportsAgents
from white.alerts import Notifier
from white.conversation import Conversation
from white.devices import Devices
from white.spending import ControlSpending
from white.core import White
from white.pending_items import PendingItems
from white.reminders import Reminders
from white.log import LogActions

from .conftest import ClockFixed, do_config

ZONE = "Europe/Madrid"


def mount(tmp_path, db):
    clock = ClockFixed(datetime(2026, 12, 5, 18, 0, tzinfo=ZoneInfo(ZONE)))
    cfg = do_config(tmp_path, claude_key="")
    disp = Devices(db, ZONE, "192.168.1.0/24", {}, clock)
    j = White(cfg, ControlSpending(cfg, db), LogActions(db, tmp_path / "a.jsonl"),
               PendingItems(db, ZONE, 10), Conversation(db, ZONE),
               agents=ReportsAgents(db, ZONE, clock, devices=disp),
               notifier=Notifier(db, ZONE, "", clock),
               reminders=Reminders(db, ZONE, {}, clock))
    j.undo.clock = clock
    return j, clock, disp


def test_undo_create_reminder(tmp_path, db):
    j, _, _ = mount(tmp_path, db)
    j.message("remind me tomorrow at 9 to call the plumber", "panel")
    assert len(j.reminders.active()) == 1
    r = j.message("undo the last thing", "panel")
    assert r.via == "rule:undo" and "Undone" in r.text
    assert j.reminders.active() == []
    # There is no redo: a second time there is nothing left.
    assert "I have nothing to undo" in j.message("undo", "panel").text


def test_undo_remove_reminder(tmp_path, db):
    j, _, _ = mount(tmp_path, db)
    j.message("remind me tomorrow at 9 to call the plumber", "panel")
    id_ = j.reminders.active()[0]["id"]
    j.message(f"remove the reminder {id_}", "panel")
    assert j.reminders.active() == []
    j.message("undo it", "panel")
    assert [r["id"] for r in j.reminders.active()] == [id_]


def test_undo_silence(tmp_path, db):
    j, _, _ = mount(tmp_path, db)
    j.run("silence_alerts", {"minutes": 60}, "user", "panel")
    assert j.notifier.silence()["active"]
    j.message("undo the last thing", "panel")
    assert not j.notifier.silence()["active"]


def test_undo_name_of_device(tmp_path, db):
    j, _, disp = mount(tmp_path, db)
    disp.update("TrueNAS", [{"ip": "192.168.1.80", "mac": "00:11:22:33:44:80", "interface": "eno1"}])
    before = disp.search("192.168.1.80")
    res, _ = j.run("name_device", {"device": "192.168.1.80", "name": "tele"}, "user", "panel")
    assert res.ok and "undo" not in res.data   # the recipe does not reach the panel
    assert disp.search("192.168.1.80")["status"] == "known"
    j.message("undo the last thing", "panel")
    afterwards = disp.search("192.168.1.80")
    assert afterwards["status"] == before["status"] and afterwards["name"] == before["name"]


def test_undoes_only_it_last_and_in_command(tmp_path, db):
    j, _, _ = mount(tmp_path, db)
    j.message("remind me tomorrow at 9 to call the plumber", "panel")
    j.message("remind me tomorrow at 10 to buy bread", "panel")
    j.message("undo the last thing", "panel")
    assert [r["text"] for r in j.reminders.active()] == ["call the plumber"]


def test_older_than_24_hours_is_not_undone(tmp_path, db):
    j, clock, _ = mount(tmp_path, db)
    j.run("silence_alerts", {"minutes": 60}, "user", "panel")
    clock.now += timedelta(hours=25)
    assert "nothing to undo" in j.message("undo the last thing", "panel").text


def test_irreversible_is_announced_when_asking_for_confirmation(tmp_path, db):
    j, _, _ = mount(tmp_path, db)
    res, _ = j.run("delete_history", {}, "user", "panel")
    assert "cannot be undone" in res.text


def test_undo_remaining_in_the_log(tmp_path, db):
    j, _, _ = mount(tmp_path, db)
    j.run("silence_alerts", {"minutes": 30}, "user", "panel")
    j.message("undo the last thing", "panel")
    assert j.log.latest()[0]["action"] == "undo_last"
