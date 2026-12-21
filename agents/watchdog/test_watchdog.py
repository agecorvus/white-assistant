"""Pruebas del vigilante (sin red ni Docker: todo simulado)."""

from datetime import datetime, timedelta, timezone

import watchdog as v

NOW = datetime(2026, 12, 5, 20, 0, tzinfo=timezone(timedelta(hours=1)))


def cfg(restart=False):
    return {"services": {"brain": ("http://x/health", "white-brain"),
                          "query": ("http://y/health", "white-query")},
            "restart": restart, "failures_restart": 3, "max_restarts_hour": 2}


def health(down):
    return lambda url: (False, "ConnectionRefusedError") if any(c in url for c in down) else (True, "")


def test_everything_okay():
    e, lines = v.sweep(cfg(), {}, NOW, health([]), lambda c: "running")
    assert all(s["ok"] for s in e["services"].values()) and lines == []


def test_outage_and_recovery_are_noted():
    e, lines = v.sweep(cfg(), {}, NOW, health(["y/"]), lambda c: "running")
    assert not e["services"]["query"]["ok"] and "no responde" in lines[0]
    e2, lines2 = v.sweep(cfg(), e, NOW + timedelta(minutes=10), health([]), lambda c: "running")
    assert e2["outages"][0]["service"] == "query" and "vuelve a responder" in lines2[0]
    # Una caída que sigue no se vuelve a anotar en cada pasada.
    e3, l3 = v.sweep(cfg(), e, NOW + timedelta(minutes=5), health(["y/"]), lambda c: "running")
    assert l3 == [] and e3["services"]["query"]["failures"] == 2


def test_does_not_restart_if_not_allowed():
    facts = []
    e = {}
    for i in range(5):
        e, _ = v.sweep(cfg(False), e, NOW + timedelta(minutes=5 * i), health(["x/"]), lambda c: "running",
                        lambda c: facts.append(c) or (True, ""))
    assert facts == []


def test_restarts_after_three_failures_with_a_cap():
    facts = []
    e = {}
    for i in range(12):
        e, _ = v.sweep(cfg(True), e, NOW + timedelta(minutes=5 * i), health(["x/"]), lambda c: "running",
                        lambda c: facts.append(c) or (True, ""))
    # 3.ª, 6.ª... pasada; como mucho 2 por hora (12 pasadas = 55 min).
    assert facts == ["white-brain", "white-brain"]


def test_does_not_start_what_was_stopped_by_hand():
    facts = []
    e = {}
    for i in range(4):
        e, _ = v.sweep(cfg(True), e, NOW + timedelta(minutes=5 * i), health(["x/"]), lambda c: "exited",
                        lambda c: facts.append(c) or (True, ""))
    assert facts == [] and e["services"]["brain"]["error"]


def test_save_and_note(tmp_path):
    path = tmp_path / "watchdog.json"
    v.save_json(str(path), {"a": 1})
    assert path.read_text().strip().startswith("{")
    note = tmp_path / "Watchdog.md"
    v.note_vault(str(note), ["- línea 1"])
    v.note_vault(str(note), ["- línea 2"])
    text = note.read_text()
    assert text.startswith("# Vigilante") and "línea 1" in text and "línea 2" in text
    v.note_vault(str(tmp_path / "no" / "exists.md"), ["x"])   # sin carpeta: no hace nada


def test_read_config(tmp_path):
    f = tmp_path / "v.env"
    f.write_text("REINICIAR=si\nSERVICIOS=cerebro|http://a/salud|c1,voz|http://b/salud\n")
    c = v.read_config(str(f))
    assert c["restart"] and c["services"] == {"brain": ("http://a/health", "c1"), "voice": ("http://b/health", "")}
