"""Trial mode by default the first time a tool that acts on machines is used."""

from .test_tools import FleetFake, do_white


def test_first_time_simulates_and_asks_for_another_yes(tmp_path, db):
    fl = FleetFake()
    j = do_white(tmp_path, db, fleet=fl, trial_first_time=True)
    _, pend = j.run("turn_on_pc", {}, "user", "panel")
    res = j.confirm(pend, "user", "panel")
    assert res.ok and res.data["trial"] is True
    assert "first time" in res.text and "without touching anything" in res.text
    assert [a["action"] for a in j.log.latest()] == ["turn_on_pc (trial)"]
    # The real action waits for another "yes".
    fresh = res.data["pending"]
    assert fresh != pend and j.pending_items.open_ones()[0]["id"] == fresh
    # Second confirmation: now the real tool runs.
    res2 = j.confirm(fresh, "user", "panel")
    assert "trial" not in res2.data
    # The fleet got the trial first and then the real order, with the MAC.
    assert [(c["action"], c["trial"]) for c in fl.calls] == [
        ("turn_on_machine", True), ("turn_on_machine", False)]
    assert fl.calls[0]["params"]["mac"] == "aa:bb:cc:dd:ee:ff"


def test_only_the_first_time(tmp_path, db):
    j = do_white(tmp_path, db, trial_first_time=True)
    _, p1 = j.run("turn_on_pc", {}, "user", "panel")
    j.confirm(p1, "user", "panel")
    _, p2 = j.run("turn_on_pc", {}, "user", "panel")
    res = j.confirm(p2, "user", "panel")
    assert "first time" not in res.text


def test_no_premiere_without_simulate(tmp_path, db):
    # delete_history does not act on machines: it has no trial mode.
    j = do_white(tmp_path, db, trial_first_time=True)
    j.conversation.note("user", "hello", "panel")
    _, pend = j.run("delete_history", {}, "user", "panel")
    assert "deleted" in j.confirm(pend, "user", "panel").text


def test_can_deactivate(tmp_path, db):
    j = do_white(tmp_path, db, trial_first_time=False)
    _, pend = j.run("turn_on_pc", {}, "user", "panel")
    assert "first time" not in j.confirm(pend, "user", "panel").text


def test_the_yes_in_chat_returns_the_new_pending(tmp_path, db):
    j = do_white(tmp_path, db, trial_first_time=True)
    j.run("turn_on_pc", {}, "user", "panel")
    r = j.message("yes", "panel")
    assert "first time" in r.text and len(r.pending_items) == 1
    r2 = j.message("yes", "panel")
    assert "first time" not in r2.text
