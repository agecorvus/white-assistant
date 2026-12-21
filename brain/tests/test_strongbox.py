"""Encrypted strongbox."""

import stat

import pytest
from fastapi.testclient import TestClient

from white import welcome
from white.strongbox import HEADER, FILE, StrongboxStrong, ErrorStrongbox, generate_key, main, seems_secret
from white.main import create_app

from .conftest import TOKEN, do_config
from .test_tools import do_white

ADMIN = {"Authorization": f"Bearer {TOKEN}"}


def strongbox(tmp_path, key=None):
    return StrongboxStrong(tmp_path, key or generate_key())


def test_save_and_use(tmp_path):
    c = strongbox(tmp_path)
    assert c.save("router", "s3cr3to!", "admin", "Read the devices") is False
    assert c.use("router", "trial") == ("admin", "s3cr3to!")
    e = c.listing()[0]
    assert e["name"] == "router" and e["usages"] == 1 and "secret" not in e
    assert c.save("router", "other") is True  # reemplaza


def test_the_file_is_encrypted_with_permissions_600(tmp_path):
    c = strongbox(tmp_path)
    c.save("router", "s3cr3t-very-visible")
    raw = (tmp_path / FILE).read_bytes()
    assert raw.startswith(HEADER) and b"s3cr3to" not in raw and b"router" not in raw
    assert stat.S_IMODE((tmp_path / FILE).stat().st_mode) == 0o600


def test_key_wrong_o_file_touched(tmp_path):
    c = strongbox(tmp_path)
    c.save("router", "x")
    with pytest.raises(ErrorStrongbox):
        strongbox(tmp_path).listing()  # another key
    path = tmp_path / FILE
    data = bytearray(path.read_bytes())
    data[-1] ^= 1
    path.write_bytes(bytes(data))
    with pytest.raises(ErrorStrongbox):
        c.listing()


def test_without_key_and_key_bad(tmp_path):
    assert not StrongboxStrong(tmp_path, "").configured
    with pytest.raises(ErrorStrongbox):
        StrongboxStrong(tmp_path, "").save("a", "b")
    with pytest.raises(ErrorStrongbox):
        StrongboxStrong(tmp_path, "And29ydGE=").save("a", "b")  # 5 bytes


def test_invalid_names_and_removal(tmp_path):
    c = strongbox(tmp_path)
    with pytest.raises(ErrorStrongbox):
        c.save("../x", "s")
    with pytest.raises(ErrorStrongbox):
        c.use("nothing", "trial")
    c.save("pc", "s")
    assert c.remove("pc") and not c.remove("pc") and c.listing() == []


@pytest.mark.parametrize("phrase", [
    "my password is hello1234",
    "the router key is abc",
    "save the wifi password: potato99",
    "My password: x9",
    "the card pin is 1234",
])
def test_seems_secret(phrase):
    assert seems_secret(phrase)


@pytest.mark.parametrize("phrase", [
    "what is in the strongbox?",
    "save the router password",
    "change the wifi key tomorrow",
    "note down buy resistors",
    "what is the best password?",
    "the key is that it works",
    "my code is very slow",
])
def test_does_not_look_like_a_secret(phrase):
    assert not seems_secret(phrase)


def test_the_chat_does_not_save_the_password(tmp_path, db):
    j = do_white(tmp_path, db)
    r = j.message("my router password is potato99", "panel")
    assert r.via == "rule:secret" and "strongbox.sh" in r.text
    history = str(j.conversation.latest(50))
    with db.cursor() as cur:
        rows = [tuple(f) for f in cur.execute("SELECT * FROM conversation").fetchall()]
        actions = [tuple(f) for f in cur.execute("SELECT * FROM actions").fetchall()]
    assert "patata99" not in str(rows) + str(actions) + history
    assert (tmp_path / "actions.jsonl").exists() is False or "patata99" not in (tmp_path / "actions.jsonl").read_text()


def test_by_chat_listing_without_secrets(tmp_path, db):
    j = do_white(tmp_path, db)
    r = j.message("what is in the strongbox?", "panel")
    assert r.via == "rule:strongbox" and "is not open" in r.text
    j.strongbox = strongbox(tmp_path)
    j.strongbox.save("router", "s3cr3to", "admin", "Read the router")
    r = j.message("what is in the strongbox?", "panel")
    assert "router" in r.text and "s3cr3to" not in r.text and "s3cr3to" not in str(r.data)
    r = j.message("save the router password", "panel")
    assert r.via == "rule:save_in_strongbox" and "strongbox.sh" in r.text


def test_welcome(tmp_path, db):
    j = do_white(tmp_path, db)
    assert {p["name"]: p["status"] for p in welcome.check(j)}["Strongbox"] == "later"
    j.strongbox = strongbox(tmp_path)
    assert {p["name"]: p["status"] for p in welcome.check(j)}["Strongbox"] == "ok"


def test_api_only_names(tmp_path):
    key = generate_key()
    StrongboxStrong(tmp_path, key).save("router", "s3cr3to", "admin")
    with TestClient(create_app(do_config(tmp_path, strongbox_key=key), dir_panel=tmp_path / "no")) as c:
        d = c.get("/api/strongbox", headers=ADMIN).json()
        assert c.get("/api/strongbox").status_code == 401
    assert d["configured"] and d["inputs"][0]["name"] == "router" and "s3cr3to" not in str(d)


def test_command_line(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("WHITE_DATA", str(tmp_path))
    monkeypatch.setenv("STRONGBOX_KEY", generate_key())
    monkeypatch.setattr("sys.stdin", __import__("io").StringIO("s3cr3to\n"))
    assert main(["save", "router", "--user", "admin"]) == 0
    assert main(["listing"]) == 0
    output = capsys.readouterr().out
    assert "router" in output and "s3cr3to" not in output
