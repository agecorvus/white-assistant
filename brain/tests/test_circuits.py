"""Connection validator and guides."""

import pytest

from white.circuits import GUIDES, MODELS, ErrorAssembly, search_guide, catalog, for_validation, validate


def messages(r):
    return " | ".join(p["message"] for p in r["problems"])


@pytest.mark.parametrize("name", list(GUIDES))
def test_the_guides_son_correct(name):
    """The guides White shows cannot have errors or warnings."""
    r = validate(*for_validation(GUIDES[name]))
    assert r["ok"] and r["alerts"] == 0, messages(r)


def test_pins_of_the_guides_exist_in_the_catalog():
    for g in GUIDES.values():
        kinds = {p["id"]: p["kind"] for p in g["parts"]}
        for step in g["steps"]:
            for tip_end in step["wire"]:
                part, pin = tip_end.split(".")
                assert MODELS[kinds[part]].pin(pin), tip_end


def test_5v_on_an_esp32_pin_is_an_error():
    r = validate({"uno": "arduino_uno", "esp": "esp32"},
                [("uno.5V", "esp.GPIO4"), ("uno.GND", "esp.GND")])
    assert not r["ok"]
    assert "3.3 V and receives 5 V" in messages(r)


def test_short_circuit_5v_to_gnd():
    r = validate({"uno": "arduino_uno"}, [("uno.5V", "uno.GND")])
    assert not r["ok"] and "Short circuit" in messages(r)


def test_short_circuit_between_voltages():
    r = validate({"uno": "arduino_uno"}, [("uno.5V", "uno.3V3")])
    assert "Short circuit" in messages(r)


def test_led_without_resistor_warns():
    r = validate({"uno": "arduino_uno", "led1": "led"},
                [("uno.D13", "led1.anode"), ("led1.cathode", "uno.GND")])
    assert r["ok"] and r["alerts"] >= 1
    assert "no series resistor" in messages(r)


def test_reversed_led():
    r = validate({"uno": "arduino_uno", "r1": "resistor", "led1": "led"},
                [("uno.D13", "r1.a"), ("r1.b", "led1.cathode"), ("led1.anode", "uno.GND")])
    assert not r["ok"] and "backwards" in messages(r)


def test_servo_without_gnd_and_on_3v3():
    r = validate({"uno": "arduino_uno", "s": "servo"},
                [("s.vcc", "uno.3V3"), ("s.signal", "uno.D9")])
    text = messages(r)
    assert "GND is not connected" in text
    assert "recibe 3.3 V" in text


def test_servo_in_pin_without_pwm_warns():
    r = validate({"uno": "arduino_uno", "s": "servo"},
                [("s.vcc", "uno.5V"), ("s.gnd", "uno.GND"), ("s.signal", "uno.D7")])
    assert r["ok"] and "without PWM" in messages(r)


def test_analog_sensor_on_a_digital_pin_is_an_error():
    r = validate({"uno": "arduino_uno", "t": "tmp36"},
                [("t.vcc", "uno.5V"), ("t.gnd", "uno.GND"), ("t.output", "uno.D2")])
    assert not r["ok"] and "cannot read it" in messages(r)


def test_esp32_adc2_warns_about_wifi():
    r = validate({"esp": "esp32", "t": "tmp36"},
                [("t.vcc", "esp.3V3"), ("t.gnd", "esp.GND"), ("t.output", "esp.GPIO25")])
    assert r["ok"] and "wifi" in messages(r)


def test_two_boards_without_gnd_common():
    r = validate({"uno": "arduino_uno", "esp": "esp32"},
                [("uno.D2", "esp.GPIO4"), ("uno.GND", "uno.GND2")])
    assert "common GND" in messages(r)
    r2 = validate({"uno": "arduino_uno", "esp": "esp32"},
                 [("uno.D2", "esp.GPIO4"), ("uno.GND", "esp.GND")])
    assert "common GND" not in messages(r2)
    assert "5 V and 3.3 V" in messages(r2)  # mixed logic levels


def test_part_o_pin_nonexistent():
    with pytest.raises(ErrorAssembly):
        validate({"uno": "arduino_uno"}, [("uno.D99", "uno.GND")])
    with pytest.raises(ErrorAssembly):
        validate({"x": "nevera"}, [])


def test_search_guide():
    assert search_guide("show me how to connect an led") == "led_uno"
    assert search_guide("and the servo?") == "servo_uno"
    assert search_guide("temperature sensor with the esp32") == "temperature_esp32"
    assert search_guide("a fridge") is None


def test_catalog_serializable():
    data = catalog()
    assert {d["kind"] for d in data} >= {"arduino_uno", "esp32", "led", "resistor",
                                          "servo", "tmp36", "protoboard"}
    assert all(d["pins"] for d in data)


# ---------- rule, tool and API ----------

from fastapi.testclient import TestClient  # noqa: E402

from white.main import create_app  # noqa: E402

from .conftest import TOKEN, do_config  # noqa: E402

CAB = {"Authorization": f"Bearer {TOKEN}"}


def test_rule_show_me_how_to_connect(tmp_path):
    with TestClient(create_app(do_config(tmp_path, claude_key=""), dir_panel=tmp_path / "no")) as c:
        r = c.post("/api/message", headers=CAB, json={"text": "White, show me how to connect a servo"}).json()
        assert r["via"] == "rule:guide" and r["tokens"] == 0
        assert r["data"]["guide"] == "servo_uno"
        g = c.get("/api/circuits/guides/servo_uno", headers=CAB).json()
        assert len(g["steps"]) == 3
        v = c.post("/api/circuits/validate", headers=CAB,
                   json={"parts": {"uno": "arduino_uno"}, "wires": [["uno.5V", "uno.GND"]]}).json()
        assert not v["ok"]
        assert c.post("/api/circuits/validate", headers=CAB,
                      json={"parts": {"uno": "arduino_uno"}, "wires": [["uno.X", "uno.GND"]]}).status_code == 422
        assert len(c.get("/api/circuits/catalog", headers=CAB).json()) >= 27
