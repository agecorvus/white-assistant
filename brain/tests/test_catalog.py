"""Parts catalogue in the database, the finder and the simulator."""

import pytest
from fastapi.testclient import TestClient

from white.circuits import MODELS, Model, finder, generate_code, validate
from white.circuits.catalog import record
from white.circuits.store import StoreParts, seed
from white.main import create_app

from .conftest import TOKEN, do_config

CAB = {"Authorization": f"Bearer {TOKEN}"}


def levels(r, level):
    return [p["message"] for p in r["problems"] if p["level"] == level]


@pytest.fixture
def without_soil():
    """Leaves MODELS as it was even if the test adds parts."""
    before = dict(MODELS)
    yield
    MODELS.clear()
    MODELS.update(before)


def part_fresh(**changes):
    base = dict(kind="sensor_trial", name="Test sensor", category="sensor",
                size=(1.5, 0.3, 1.2), color="#336699",
                function="measure test things", voltage=(3.3,), verified=False,
                source="https://example.invalid/leaf.pdf",
                pins=[{"name": "vcc", "kind": "vcc"}, {"name": "gnd", "kind": "gnd"}])
    base.update(changes)
    return Model.since_dict(base)


# ---------- store ----------

def test_seed_idempotent(db):
    a = StoreParts(db)
    r1 = a.load_seed()
    assert r1["new"] == len(seed()) and r1["updated"] == 0
    assert a.load_seed() == {"new": 0, "updated": 0}
    assert len(a.all_of()) == len(seed()) >= 27


def test_catalog_length_and_note_purpose_the_vault(db, tmp_path):
    from white.memory import Vault
    a = StoreParts(db)
    a.load_seed()
    assert len(seed()) >= 100
    note = a.note_markdown()
    assert "## Sensors" in note and "`mq2`" in note and "MQ-2" in note
    root = tmp_path / "vault"
    (root / "80-White").mkdir(parents=True)
    b = Vault(root, "80-White", tmp_path, "Europe/Madrid")
    assert b.rewrite("Workshop/Parts catalog.md", note)
    assert not b.rewrite("Workshop/Parts catalog.md", note)  # no changes, no rewrite
    assert (root / "80-White" / "Workshop" / "Parts catalog.md").read_text(encoding="utf-8") == note
    with pytest.raises(PermissionError):
        b.rewrite("../20-Areas/Wrong.md", "x")


def test_round_trip_of_every_sheet():
    for m in seed():
        assert Model.since_dict(m.a_dict()) == m, m.kind


def test_the_seed_does_not_overwrite_user_parts(db, without_soil):
    a = StoreParts(db)
    a.load_seed()
    led = MODELS["led"]
    own = Model.since_dict({**led.a_dict(), "name": "Mi LED", "source": "my drawer"})
    a.save(own, "user")
    a.load_seed()
    row = next(f for f in a.all_of() if f["kind"] == "led")
    assert row["origin"] == "user" and row["name"] == "Mi LED"


def test_part_of_internet_without_verify(db, without_soil):
    a = StoreParts(db)
    with pytest.raises(ValueError):
        a.save(part_fresh(verified=True), "internet")
    with pytest.raises(ValueError):
        a.save(part_fresh(source=""), "internet")
    with pytest.raises(ValueError):
        a.save(part_fresh(kind="With Spaces"), "user")
    a.save(part_fresh(), "internet")
    MODELS.pop("sensor_trial")
    assert a.apply() == 1 and not MODELS["sensor_trial"].verified


def test_basic_part_is_not_replaced_by_an_unverified_one(db, without_soil):
    with pytest.raises(ValueError):
        StoreParts(db).save(part_fresh(kind="esp32"), "internet")


def test_simulator_stamp_parts_without_verify(without_soil):
    record(part_fresh())
    r = validate({"esp": "esp32", "s": "sensor_trial"}, [("esp.3V3", "s.vcc"), ("esp.GND", "s.gnd")])
    assert not r["ok"] and not r["verified"]
    assert any("unverified" in m for m in levels(r, "alert"))


# ---------- finder ----------

@pytest.mark.parametrize("text, kind", [
    ("put an HC-SR04", "hc_sr04"),
    ("un servo SG90", "servo"),
    ("arduino nano", "arduino_nano"),
    ("the oled screen", "oled_ssd1306"),
    ("un esp32", "esp32"),
])
def test_by_name(text, kind):
    assert finder.by_name(text) == kind


def test_by_name_without_match():
    assert finder.by_name("give me one of those") is None


def test_by_function():
    assert finder.by_function("something to measure distance")[0]["kind"] == "hc_sr04"
    assert "pir" in [p["kind"] for p in finder.by_function("detect people moving")]
    # At 3.3 V the HC-SR04 (5 V only) is left out.
    assert "hc_sr04" not in [p["kind"] for p in finder.by_function("measure distance at 3.3 V")]
    assert finder.voltage_requested("that works at 3.3 V") == 3.3
    # "measure" alone is not enough: the accelerometer does not show up when asking for distance.
    distance = [p["kind"] for p in finder.by_function("something to measure distance")]
    assert distance[:2] == ["hc_sr04", "vl53l0x"] and "adxl345" not in distance and "mpu6050" not in distance


def test_compatibility():
    assert finder.compatibility("hc_sr04", ["esp32"])
    assert not finder.compatibility("hc_sr04", ["arduino_uno"])


# ---------- simulator ----------

def test_5v_echo_into_the_esp32_is_an_error():
    r = validate({"esp": "esp32", "us": "hc_sr04"},
                [("esp.5V", "us.vcc"), ("esp.GND", "us.gnd"), ("esp.GPIO5", "us.trig"), ("esp.GPIO18", "us.echo")])
    assert r["status"] == "does not work"
    assert any("divider" in m for m in levels(r, "error"))


def test_motor_straight_to_a_pin_is_a_current_error():
    r = validate({"uno": "arduino_uno", "m": "motor_dc"}, [("uno.D3", "m.a"), ("uno.GND", "m.b")])
    assert r["status"] == "does not work"
    assert any(c["pin"].endswith("D3") and c["ma"] >= 200 for c in r["currents"])


def test_i2c_on_the_wrong_uno_pins():
    r = validate({"uno": "arduino_uno", "o": "oled_ssd1306"},
                [("uno.5V", "o.vcc"), ("uno.GND", "o.gnd"), ("uno.D2", "o.sda"), ("uno.A5", "o.scl")])
    assert levels(r, "error")


def test_i2c_correct_works():
    r = validate({"uno": "arduino_uno", "o": "oled_ssd1306"},
                [("uno.5V", "o.vcc"), ("uno.GND", "o.gnd"), ("uno.A4", "o.sda"), ("uno.A5", "o.scl")])
    assert r["status"] == "works", r["problems"]


def test_bmp280_on_5v_warns():
    r = validate({"uno": "arduino_uno", "b": "bmp280"},
                [("uno.5V", "b.vcc"), ("uno.GND", "b.gnd"), ("uno.A4", "b.sda"), ("uno.A5", "b.scl")])
    assert r["status"] != "works"


def test_current_ma_of_led():
    r = validate({"uno": "arduino_uno", "r": "resistor", "l": "led"},
                [("uno.D13", "r.a"), ("r.b", "l.anode"), ("l.cathode", "uno.GND")])
    assert r["status"] == "works", r["problems"]
    assert any(10 < c["ma"] < 20 for c in r["currents"])


def test_code_purpose_the_nano():
    r = generate_code({"n": "arduino_nano", "r": "resistor", "l": "led"},
                       [("n.D9", "r.a"), ("r.b", "l.anode"), ("l.cathode", "n.GND")])
    assert "9" in r["code"] and r["board"]


# ---------- rule and API ----------

def test_rule_put_me_and_paths(tmp_path, without_soil):
    with TestClient(create_app(do_config(tmp_path, claude_key=""), dir_panel=tmp_path / "no")) as c:
        r = c.post("/api/message", headers=CAB, json={"text": "White, put an HC-SR04"}).json()
        assert r["via"] == "rule:part" and r["tokens"] == 0 and r["data"]["part"] == "hc_sr04"
        r = c.post("/api/message", headers=CAB, json={"text": "I need something to measure distance"}).json()
        assert r["via"] == "rule:part" and r["data"]
        r = c.post("/api/message", headers=CAB, json={"text": "I need something to measure distance at 3.3 V"}).json()
        assert r["via"] == "rule:part" and "vl53l0x" in str(r["data"])
        r = c.post("/api/message", headers=CAB, json={"text": "I need something to detect smoke at 3.3 V"}).json()
        assert r["via"] == "rule:part" and "3.3 V no tengo" in r["text"].replace(",", ".")
        # What the catalogue does not know is not solved by the rule.
        r = c.post("/api/message", headers=CAB, json={"text": "play a jazz song"}).json()
        assert r["via"] != "rule:part"

        b = c.get("/api/circuits/parts/search", headers=CAB, params={"q": "servo"}).json()
        assert b["part"] == "servo"
        b = c.get("/api/circuits/parts/search", headers=CAB, params={"q": "measure temperature"}).json()
        assert b["part"] is None and b["alternatives"]

        sheet = part_fresh().a_dict()
        g = c.post("/api/circuits/parts", headers=CAB, json={**sheet, "origin": "internet"})
        assert g.status_code == 200 and g.json()["verified"] is False
        assert any(p["kind"] == "sensor_trial" for p in c.get("/api/circuits/catalog", headers=CAB).json())
        assert c.post("/api/circuits/parts", headers=CAB, json={"kind": "x"}).status_code == 422

        k = c.post("/api/circuits/compatibility", headers=CAB,
                   json={"kind": "hc_sr04", "boards": ["esp32"]}).json()
        assert k["alerts"]


def test_mode_query_does_not_save_parts(tmp_path, without_soil):
    with TestClient(create_app(do_config(tmp_path, mode="query"), dir_panel=tmp_path / "no")) as c:
        assert c.post("/api/circuits/parts", headers=CAB, json=part_fresh().a_dict()).status_code == 403


# ---------- parts brought from the internet and verification ----------

VL53 = {"kind": "vl53l1x", "name": "VL53L1X laser distance sensor", "category": "sensor",
        "function": "measure distance with a laser up to 2 m", "voltage": [3.3, 5],
        "source": "https://www.st.com/resource/en/datasheet/vl53l0x.pdf",
        "pins": [{"name": "VIN", "kind": "vcc", "range_of": [2.6, 5.5]}, {"name": "GND", "kind": "gnd"},
                  {"name": "SCL", "kind": "scl"}, {"name": "SDA", "kind": "sda"}]}


def test_sheet_fresh_places_pins_and_rejects_errors():
    from white.circuits import sheet_fresh
    m = sheet_fresh(VL53)
    assert not m.verified and m.voltage == (3.3, 5.0) and m.color and m.size[0] >= 1.5
    xs = [p.x for p in m.pins]
    assert xs == sorted(xs) and len(set(xs)) == 4 and m.pin("VIN").range_of == (2.6, 5.5)
    with pytest.raises(ValueError):
        sheet_fresh({**VL53, "pins": [{"name": "X", "kind": "magia"}]})
    with pytest.raises(ValueError):
        sheet_fresh({**VL53, "pins": [{"name": "A", "kind": "gnd"}, {"name": "A", "kind": "gnd"}]})


def test_register_from_internet_and_verify_with_yes(tmp_path, without_soil):
    with TestClient(create_app(do_config(tmp_path, claude_key=""), dir_panel=tmp_path / "no")) as c:
        j = c.app.state.white
        res, pend = j.run("save_part", dict(VL53), "user", "panel")
        assert res.ok and pend is None and res.data["fresh"] and not MODELS["vl53l1x"].verified
        # Does not overwrite an existing part or accept one without a source.
        assert not j.run("save_part", {**VL53, "kind": "servo"}, "user", "panel")[0].ok
        assert not j.run("save_part", {**VL53, "kind": "other", "source": ""}, "user", "panel")[0].ok
        # Unverified, the simulator does not approve the assembly.
        r = validate({"u": "arduino_uno", "s": "vl53l1x"},
                    [("u.5V", "s.VIN"), ("u.GND", "s.GND"), ("u.A4", "s.SDA"), ("u.A5", "s.SCL")])
        assert r["status"] != "works"

        r = c.post("/api/message", headers=CAB, json={"text": "verify the part VL53L1X"}).json()
        assert r["via"] == "rule:verify_part" and r["pending_items"]
        r = c.post("/api/message", headers=CAB, json={"text": "yes"}).json()
        assert r["data"]["verified"] == "vl53l1x" and MODELS["vl53l1x"].verified
        row = next(f for f in c.app.state.parts.all_of() if f["kind"] == "vl53l1x")
        assert row["origin"] == "user" and row["verified"]


def test_path_verify(tmp_path, without_soil):
    with TestClient(create_app(do_config(tmp_path, claude_key=""), dir_panel=tmp_path / "no")) as c:
        assert c.post("/api/circuits/parts", headers=CAB, json={**VL53, "origin": "internet"}).status_code == 200
        assert c.post("/api/circuits/parts/vl53l1x/verify", headers=CAB).json()["verified"]
        assert MODELS["vl53l1x"].verified
        assert c.post("/api/circuits/parts/no_exists/verify", headers=CAB).status_code == 404
    with TestClient(create_app(do_config(tmp_path, mode="query"), dir_panel=tmp_path / "no")) as c:
        assert c.post("/api/circuits/parts/vl53l1x/verify", headers=CAB).status_code == 403


def test_parts_of_drones_in_the_catalog():
    kinds = {m.kind for m in seed()}
    for t in ("motor_brushless_2207", "propeller_5045", "esc_4in1_45a", "flight_controller_f4",
              "battery_lipo_4s", "chassis_quad_5", "plane_fixed_wing", "helicopter_rc"):
        assert t in kinds
