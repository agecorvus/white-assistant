"""Point 18: denied accesses and Telegram failures leave a trace, without secrets."""

import threading

import pytest
from fastapi.testclient import TestClient

from white import auth
from white.main import create_app
from white.telegram import Telegram

from .conftest import TOKEN, do_config


@pytest.fixture
def client(tmp_path):
    auth._LAST_DENIAL.clear()
    with TestClient(create_app(do_config(tmp_path, claude_key=""), dir_panel=tmp_path / "no")) as c:
        yield c


def _denied_ones(client):
    return [a for a in client.app.state.white.log.latest(100) if a["action"] == "access_denied"]


def test_token_wrong_remaining_noted_without_the_token(client):
    wrong = "x" * 30
    assert client.get("/api/status", headers={"Authorization": f"Bearer {wrong}"}).status_code == 401
    d = _denied_ones(client)
    assert d and not d[0]["ok"]
    assert wrong not in str(d)


def test_repeated_denials_are_grouped(client):
    for _ in range(5):
        client.get("/api/status", headers={"Authorization": "Bearer bad"})
    assert len(_denied_ones(client)) == 1


class _White:
    def __init__(self, log):
        self.log = log


def test_telegram_foreign_chat_and_send_failure(client):
    bot = Telegram(_White(client.app.state.white.log), "tok", "42", threading.Event())
    bot.attend({"chat": {"id": 99}, "text": "someone else's secret message"})
    bot._call = lambda *a, **k: (_ for _ in ()).throw(OSError("no network"))
    bot.send("hello")
    actions = client.app.state.white.log.latest(100)
    names = {a["action"] for a in actions}
    assert {"access_denied", "telegram_sending_fallido"} <= names
    assert "someone else's secret message" not in str(actions)
