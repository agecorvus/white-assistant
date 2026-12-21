"""Daily report (point 15): 10 lines at most, API, order without AI and undo test."""

from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from white import daily_report
from white.main import create_app

from .conftest import TOKEN, do_config
from .test_undo import mount

CAB = {"Authorization": f"Bearer {TOKEN}"}
NOW = datetime(2026, 12, 5, 18, 0, tzinfo=ZoneInfo("Europe/Madrid"))


class RegFake:
    def __init__(self, rows):
        self.rows = rows

    def latest(self, n):
        return self.rows


class SpendingFake:
    def summary(self):
        return {"claude": {"today_usd": 0.0123}, "gemini": {"today_usd": 0.0}}


def _row(action, ok=True):
    return {"ts": "2026-12-05T10:00:00", "action": action, "ok": ok, "result": "x" * 200}


def _cards(n):
    return [{"icon": "🟢", "name": f"pc{i}", "text": "okay", "reasons": [], "status": "green"} for i in range(n)]


def test_report_maximum_ten_lines():
    rows = [_row("a", False) for _ in range(5)] + [_row(f"b{i}") for i in range(9)]
    inf = daily_report.build(NOW, RegFake(rows), _cards(8), SpendingFake(),
                                   [{"id": 1}], weekly=True)
    assert len(inf["lines"]) <= daily_report.MAX_LINES
    assert "Failures today: 5" in inf["text"]
    assert "0.0123" in inf["text"]


def test_report_day_calm():
    inf = daily_report.build(NOW, RegFake([]), [], SpendingFake(), [])
    assert "none" in inf["text"] and "No pending confirmations" in inf["text"]


def test_api_report_and_saved(tmp_path):
    with TestClient(create_app(do_config(tmp_path, claude_key=""), dir_panel=tmp_path / "no")) as c:
        assert c.get("/api/report").status_code in (401, 403)
        r = c.get("/api/report", headers=CAB)
        assert r.status_code == 200
        d = r.json()
        assert len(d["lines"]) <= 10 and d["hour_configured"] == "08:00"
        r = c.post("/api/message", json={"text": "give me the report of the day"}, headers=CAB)
        assert r.status_code == 200 and "Failures today" in r.json()["text"]


def test_undo_action_harmless_returns_to_status_initial(tmp_path, db):
    j, clock, disp = mount(tmp_path, db)
    before = j.notifier.silence()["active"]
    j.run("silence_alerts", {"minutes": 60}, "user", "panel")
    assert j.notifier.silence()["active"] is True
    j.message("undo the last thing", "panel")
    assert j.notifier.silence()["active"] == before
