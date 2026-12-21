"""Job queue (point 23)."""
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from white.job_queue import QueueJobs
from white.main import create_app

from .conftest import TOKEN, do_config

HEADER = {"Authorization": f"Bearer {TOKEN}"}
STEPS = [{"tool": "a", "params": {}}, {"tool": "b", "params": {}}]


@pytest.fixture
def queue(db, clock):
    return QueueJobs(db, "Europe/Madrid", clock)


def test_runs_in_simulation_until_finish(queue):
    id_ = queue.enqueue("trial", STEPS, "age", "panel")
    t = queue.run(id_)
    assert t["status"] == "finished"
    assert all(p["done"] for p in queue.one(id_)["steps"])


def test_without_steps_fails(queue):
    with pytest.raises(ValueError):
        queue.enqueue("empty", [], "age", "panel")


def test_cancel(queue):
    assert queue.cancel()[0] is False
    id_ = queue.enqueue("x", STEPS, "age", "panel")
    ok, _ = queue.cancel()
    assert ok and queue.one(id_)["status"] == "cancelled"
    assert "was already" in queue.cancel(id_)[1]
    assert "does not exist" in queue.cancel(99)[1]


def test_time_limit(queue, clock):
    id_ = queue.enqueue("x", STEPS, "age", "panel", limit_seg=10)

    def slow(h, p):
        clock.now += timedelta(seconds=20)
        return True, "ok", 0.0

    t = queue.run(id_, slow)
    assert t["status"] == "interrupted" and "time" in t["reason"]


def test_limit_of_spending(queue):
    id_ = queue.enqueue("x", STEPS, "age", "panel", limit_spending=0.5)
    t = queue.run(id_, lambda h, p: (True, "ok", 0.6))
    assert t["status"] == "interrupted" and "spending" in t["reason"]


def test_failure_and_resume_without_repeat(queue):
    id_ = queue.enqueue("x", STEPS, "age", "panel")
    calls = []

    def fails_b(h, p):
        calls.append(h)
        return (h != "b"), "r", 0.0

    assert queue.run(id_, fails_b)["status"] == "interrupted"
    assert queue.resume(id_)[0]
    calls.clear()
    assert queue.run(id_, lambda h, p: (calls.append(h) or True, "r", 0.0))["status"] == "finished"
    assert calls == ["b"]
    assert not queue.resume(id_)[0]


def test_recover_and_alerts_urgent_ones(queue, db):
    id_ = queue.enqueue("x", STEPS, "age", "panel")
    with db.cursor() as c:
        c.execute("UPDATE jobs SET status='in_course' WHERE id=?", (id_,))
    assert queue.recover_to_start_up() == 1
    av = queue.alerts()
    assert len(av) == 1 and av[0]["priority"] == "urgent"


@pytest.fixture
def client(tmp_path):
    cfg = do_config(tmp_path / "data", claude_key="")
    with TestClient(create_app(cfg, dir_panel=tmp_path / "no")) as c:
        yield c


def say(client, text):
    r = client.post("/api/message", headers=HEADER, json={"text": text, "channel": "panel"})
    assert r.status_code == 200
    return r.json()


def test_rules_of_voice(client):
    assert "There are no jobs" in say(client, "what jobs are there")["text"]
    assert "active" in say(client, "cancel the job")["text"]
    assert "99" in say(client, "resume the job 99")["text"]
