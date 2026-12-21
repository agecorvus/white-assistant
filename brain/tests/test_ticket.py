"""Single-use ticket to open the panel on the PC without passing the token in the URL."""

import pytest
from fastapi.testclient import TestClient

from white import auth
from white.main import create_app

from .conftest import TOKEN, do_config


@pytest.fixture(autouse=True)
def clean():
    auth._TICKETS.clear()
    auth._FAILURES.clear()


def test_ticket_spends_once():
    t = auth.emit_ticket()
    assert auth.redeem_ticket(t) is True
    assert auth.redeem_ticket(t) is False


def test_ticket_expires():
    t = auth.emit_ticket(now=100.0)
    assert auth.redeem_ticket(t, now=100.0 + auth.TICKET_SECONDS + 1) is False


def test_too_many_failures_block_all():
    for _ in range(auth._MAX_FAILURES):
        assert auth.redeem_ticket("wrong", now=5.0) is False
    assert auth.redeem_ticket(auth.emit_ticket(now=5.0), now=6.0) is None


def test_endpoint_redeems_and_rejects(tmp_path):
    with TestClient(create_app(do_config(tmp_path, claude_key=""), dir_panel=tmp_path / "no")) as c:
        assert c.post("/api/ticket/redeem", json={"ticket": "wrong"}).status_code == 401
        t = auth.emit_ticket()
        r = c.post("/api/ticket/redeem", json={"ticket": t})
        assert r.status_code == 200 and r.json()["token"] == TOKEN
        assert c.post("/api/ticket/redeem", json={"ticket": t}).status_code == 401


def test_endpoint_without_ticket_ni_body(tmp_path):
    with TestClient(create_app(do_config(tmp_path, claude_key=""), dir_panel=tmp_path / "no")) as c:
        assert c.post("/api/ticket/redeem", content=b"x").status_code == 401


def test_agent_without_token_does_not_ask_for_a_ticket(tmp_path):
    with TestClient(create_app(do_config(tmp_path, claude_key=""), dir_panel=tmp_path / "no")) as c:
        assert c.post("/api/agents/ticket", json={}).status_code == 401
