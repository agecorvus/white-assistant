"""Workshop projects saved in the vault: versions, note, routes and rules."""

import base64
import json
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

from white.main import create_app
from white.projects import ErrorProject, Projects, clean_assembly

from .conftest import TOKEN, ClockFixed, do_config

HEADER = {"Authorization": f"Bearer {TOKEN}"}
# Minimal 1x1 PNG (what the panel sends, but small)
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")
CAPTURE = "data:image/png;base64," + base64.b64encode(PNG).decode()

LED = {
    "parts": {
        "uno": {"kind": "arduino_uno", "pos": [0, 0, 0]},
        "r1": {"kind": "resistor", "pos": [3, 0, 1], "turn": 1.5708},
        "led1": {"kind": "led", "pos": [5, 0, 1], "scale": 1.2},
    },
    "wires": [["uno.D13", "r1.a", "#ff0000"], ["r1.b", "led1.anode"], ["led1.cathode", "uno.GND"]],
}


@pytest.fixture
def own(tmp_path):
    d = tmp_path / "vault" / "80-White"
    d.mkdir(parents=True)
    return d


@pytest.fixture
def clock():
    return ClockFixed(datetime(2026, 12, 5, 18, 0, tzinfo=ZoneInfo("Europe/Madrid")))


def test_clean_assembly_normalizes_and_rejects():
    m = clean_assembly({"parts": {"uno": "arduino_uno", "l": {"kind": "led", "pos": [1, "x"], "scale": 99}},
                         "wires": [["uno.D13", "l.anode", "javascript:"]]})
    assert m["parts"]["l"] == {"kind": "led", "pos": [1.0, 0.0, 0.0], "turn": 0.0, "scale": 3.0}
    assert m["wires"][0][2] == "#00e5ff"
    for wrong in ({"parts": {}}, {"parts": {"x": "no_exists"}}, {"parts": {"A B": "led"}},
                 {"parts": {"l": "led"}, "wires": [["l.anode", "other.gnd"]]}):
        with pytest.raises(ErrorProject):
            clean_assembly(wrong)


def test_save_creates_note_versions_and_capture(own, clock):
    p = Projects(own, clock)
    r = p.save("LED traffic light", LED, CAPTURE, "first try")
    assert r["name"] == "LED traffic light" and r["version"] == "20261205-180000"
    d = own / "Workshop projects" / "LED traffic light"
    note = (d / "LED traffic light.md").read_text()
    assert "type: workshop-project" in note and "![[capture.png]]" in note
    assert "| led1 |" in note and "`uno.D13` -> `r1.a`" in note
    assert "```cpp" in note and "digitalWrite" in note
    assert "> first try" in note
    assert (d / "capture.png").read_bytes() == PNG
    assert (d / "versions" / "20261205-180000.png").exists()
    data = json.loads((d / "versions" / "20261205-180000.json").read_text())
    assert data["assembly"]["parts"]["r1"]["turn"] == 1.5708


def test_history_and_load_version(own, clock):
    p = Projects(own, clock)
    p.save("LED traffic light", LED)
    clock.now += timedelta(minutes=5)
    without_led = {"parts": {"uno": "arduino_uno"}, "wires": []}
    p.save("led traffic light", without_led, note="I remove the LED")  # same project even if written differently
    assert [x["name"] for x in p.list_all()] == ["LED traffic light"]
    assert p.list_all()[0]["versions"] == 2
    assert len(p.load("LED traffic light")["assembly"]["parts"]) == 1
    old = p.load("LED traffic light", "20261205-180000")
    assert len(old["assembly"]["parts"]) == 3
    note = (own / "Workshop projects" / "LED traffic light" / "LED traffic light.md").read_text()
    assert "20261205-180500" in note and "I remove the LED" in note and "20261205-180000" in note
    with pytest.raises(KeyError):
        p.load("LED traffic light", "../../x")


def test_same_second_does_not_overwrite(own, clock):
    p = Projects(own, clock)
    a = p.save("X", LED)["version"]
    b = p.save("X", LED)["version"]
    assert a != b and len(p.versions("X")) == 2


def test_rejects_a_capture_that_is_not_png(own, clock):
    with pytest.raises(ErrorProject):
        Projects(own, clock).save("X", LED, "data:image/png;base64," + base64.b64encode(b"hello").decode())


def test_missing_pin_is_a_project_error(own, clock):
    with pytest.raises(ErrorProject):
        Projects(own, clock).save("X", {"parts": {"l": "led"}, "wires": [["l.patita", "l.anode"]]})


def test_odd_name_does_not_escape_the_folder(own, clock):
    r = Projects(own, clock).save("../../etc/passwd", LED)
    assert (own / "Workshop projects" / r["name"]).is_dir()
    assert not r["name"].startswith(".") and "/" not in r["name"]


# ---------- API and rules ----------

@pytest.fixture
def client(tmp_path, own):
    cfg = do_config(tmp_path / "data", claude_key="", dir_vault=own.parent)
    with TestClient(create_app(cfg, dir_panel=tmp_path / "no")) as c:
        yield c


def say(client, text):
    r = client.post("/api/message", headers=HEADER, json={"text": text, "channel": "panel"})
    assert r.status_code == 200
    return r.json()


def test_api_save_list_all_load(client):
    r = client.post("/api/projects", headers=HEADER, json={"name": "Traffic light", "assembly": LED,
                                                                "capture": CAPTURE, "note": "v1"})
    assert r.status_code == 200, r.text
    assert r.json()["status"]
    listing = client.get("/api/projects", headers=HEADER).json()
    assert listing[0]["name"] == "Traffic light"
    p = client.get("/api/projects/light", headers=HEADER).json()
    assert p["assembly"]["parts"]["led1"]["kind"] == "led" and len(p["versions"]) == 1
    img = client.get("/api/projects/Traffic light/capture", headers=HEADER).json()
    assert img["image"].startswith("data:image/png;base64,")
    assert client.get("/api/projects/nothing", headers=HEADER).status_code == 404
    assert client.post("/api/projects", headers=HEADER,
                        json={"name": "x", "assembly": {"parts": {}}}).status_code == 422
    assert client.get("/api/projects").status_code == 401


def test_api_query_does_not_save(tmp_path, own):
    cfg = do_config(tmp_path / "data", claude_key="", dir_vault=own.parent, mode="query")
    with TestClient(create_app(cfg, dir_panel=tmp_path / "no")) as c:
        r = c.post("/api/projects", headers=HEADER, json={"name": "x", "assembly": LED})
        assert r.status_code == 403
        assert c.get("/api/projects", headers=HEADER).status_code == 200


def test_api_without_vault(tmp_path):
    cfg = do_config(tmp_path / "data", claude_key="")
    with TestClient(create_app(cfg, dir_panel=tmp_path / "no")) as c:
        assert c.get("/api/projects", headers=HEADER).status_code == 503


def test_rules_of_projects(client):
    r = say(client, "White, save the project as Living Room Light")
    assert r["data"]["save_project"] == "Living Room Light"
    assert "projects do i have" not in r["text"]
    assert "no workshop projects" in say(client, "what projects do I have?")["text"]
    client.post("/api/projects", headers=HEADER, json={"name": "Living Room Light", "assembly": LED})
    assert "Living Room Light" in say(client, "what projects do I have")["text"]
    r = say(client, "open the project living room light")
    assert r["data"]["project"] == "Living Room Light"
    r = say(client, "load the project robot")
    assert "I can't find" in r["text"]


def test_assemble_project_piece_by_piece(client):
    client.post("/api/projects", headers=HEADER, json={"name": "Living Room Light", "assembly": LED})
    r = say(client, "assemble the project living room light piece by piece")
    sim = r["data"]["simulation"]
    assert [p["part"] for p in sim["steps"]][0] == "arduino_uno"  # the board goes first
    assert {p["part"] for p in sim["steps"]} == {"arduino_uno", "resistor", "led"}
    assert "I can't find" in say(client, "assemble the project robot")["text"]
