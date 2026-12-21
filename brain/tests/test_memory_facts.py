"""Memory that learns (point 22): remember, know, forget."""

import pytest
from fastapi.testclient import TestClient

from white.db import BaseData
from white.main import create_app
from white.fact_memory import MemoryFacts

from .conftest import TOKEN, do_config

HEADER = {"Authorization": f"Bearer {TOKEN}"}


@pytest.fixture
def mh(tmp_path):
    return MemoryFacts(BaseData(tmp_path / "j.db"))


def test_remember_and_summary(mh):
    ok, _ = mh.remember("my cat is called Miso")
    assert ok
    assert "Miso" in mh.summary()


def test_duplicated(mh):
    mh.remember("I live in Madrid")
    _, msg = mh.remember("I live in  Madrid")
    assert "already kn" in msg.lower()


def test_empty(mh):
    ok, _ = mh.remember("   ")
    assert not ok


def test_forget_last_and_by_text(mh):
    mh.remember("I like tea")
    mh.remember("my sister is Ana")
    n, _ = mh.forget("ana")
    assert n == 1
    assert "Ana" not in mh.summary()
    n, _ = mh.forget()
    assert n == 1
    assert "anything yet" in mh.summary()


def test_summary_empty(mh):
    assert "anything yet" in mh.summary()


@pytest.fixture
def client(tmp_path):
    cfg = do_config(tmp_path / "data", claude_key="")
    with TestClient(create_app(cfg, dir_panel=tmp_path / "no")) as c:
        yield c


def say(client, text):
    r = client.post("/api/message", headers=HEADER, json={"text": text, "channel": "panel"})
    assert r.status_code == 200
    return r.json()


def test_by_rule(client):
    r = say(client, "remember that my car is blue")
    assert "recuerdo" in r["text"].lower()
    r = say(client, "what do you know about me")
    assert "car is blue" in r["text"]
    r = say(client, "forget this")
    assert "forg" in r["text"].lower()
    assert "anything yet" in say(client, "what do you know about me")["text"]
