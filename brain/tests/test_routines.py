"""YAML routines (point 6)."""

import pytest

from white.routines import Routines, run, read, to_yaml

SLEEP = """
name: going to sleep
phrases: [i am going to sleep, good night white]
mode_simulation: false
steps:
  - action: alerts_summary
  - action: silence_alerts
    parameters: {hours: 8}
    reversible: true
  - action: turn_on_pc
"""


def test_reads_the_routine_of_example():
    r = read(SLEEP)
    assert r.name == "going to sleep"
    assert [p.action for p in r.steps] == ["alerts_summary", "silence_alerts", "turn_on_pc"]
    assert r.steps[1].parameters == {"hours": 8}
    assert r.steps[2].asks_confirmation and not r.steps[0].asks_confirmation


def test_simulation_by_default_does_not_call_the_runner():
    r = read(SLEEP.replace("mode_simulation: false\n", ""))
    calls = []
    res = run(r, lambda a, p: calls.append(a) or (True, "", False))
    assert res.ok and res.simulated and not calls
    assert "would ask for confirmation" in res.text


@pytest.mark.parametrize("wrong", [
    "name: x\nsteps:\n  - action: delete_everything\n",
    "name: x\n",
    "phrases: [a]\nsteps:\n  - action: date_time\n",
    "name: x\nsteps:\n  - action: use_credential\n",
])
def test_rejects_routines_invalid_ones(wrong):
    with pytest.raises(ValueError):
        read(wrong)


def test_stops_at_the_first_failure_and_says_why():
    r = read(SLEEP)
    seen = []

    def ej(a, p):
        seen.append(a)
        return (a != "silence_alerts", "not allowed", False)
    res = run(r, ej)
    assert not res.ok and res.stopped_in == 2 and "not allowed" in res.reason
    assert seen == ["alerts_summary", "silence_alerts"]


def test_stops_if_a_step_waits_for_confirmation():
    r = read(SLEEP)
    res = run(r, lambda a, p: (True, "ok", a == "silence_alerts"))
    assert res.stopped_in == 2 and "confirmation" in res.reason


def test_notes_down_each_step():
    r = read(SLEEP)
    notes = []
    run(r, lambda a, p: (True, "ok", False), lambda *a: notes.append(a))
    assert len(notes) == 3


def test_save_and_search_by_phrase(tmp_path):
    alm = Routines(tmp_path / "routines")
    r = read(SLEEP)
    assert read(to_yaml(r)).steps[1].parameters == {"hours": 8}
    alm.save(r)
    assert alm.search("Buenas noches, White").name == "going to sleep"
    assert alm.search("something else") is None


def test_a_broken_routine_does_not_break_the_others(tmp_path):
    alm = Routines(tmp_path)
    alm.save(read(SLEEP))
    (tmp_path / "broken.yaml").write_text("name: x\nsteps:\n  - action: nope\n")
    ok, errors = alm.all_of()
    assert len(ok) == 1 and "broken.yaml" in errors
