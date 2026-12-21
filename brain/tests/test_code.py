"""Workshop .ino code generator."""

import pytest
from fastapi.testclient import TestClient

from white.circuits import GUIDES, ErrorAssembly, generate_code, for_validation
from white.main import create_app

from .conftest import TOKEN, do_config

CAB = {"Authorization": f"Bearer {TOKEN}"}


def test_uno_led_uses_the_wired_pin():
    r = generate_code({"uno": "arduino_uno", "r1": "resistor", "led1": "led"},
                       [("uno.D7", "r1.a"), ("r1.b", "led1.anode"), ("led1.cathode", "uno.GND")])
    assert r["ok"] and r["board"] == "uno"
    assert "const int PIN_LED1 = 7;" in r["code"]
    assert "pinMode(PIN_LED1, OUTPUT);" in r["code"]
    assert "delay(" not in r["code"]  # everything with millis()
    assert r["code"].count("{") == r["code"].count("}")


def test_led_wired_by_the_cathode_turns_on_with_low():
    r = generate_code({"uno": "arduino_uno", "r1": "resistor", "l": "led"},
                       [("uno.5V", "l.anode"), ("l.cathode", "r1.a"), ("r1.b", "uno.D4")])
    assert "turns on with LOW" in r["code"]
    assert "? LOW : HIGH" in r["code"]


def test_servo_and_sensor_in_the_esp32():
    r = generate_code({"esp": "esp32", "s": "servo", "t": "tmp36"},
                       [("s.signal", "esp.GPIO18"), ("s.vcc", "esp.5V"), ("s.gnd", "esp.GND"),
                        ("t.vcc", "esp.3V3"), ("t.gnd", "esp.GND2"), ("t.output", "esp.GPIO34")])
    c = r["code"]
    assert "#include <ESP32Servo.h>" in c and "const int PIN_S = 18;" in c
    assert "const int PIN_T = 34;" in c and "analogReadMilliVolts" in c and "115200" in c
    assert any("ESP32Servo" in n for n in r["notes"])


def test_uno_sensor_uses_a0_and_the_5v_reference():
    r = generate_code({"uno": "arduino_uno", "t1": "tmp36"},
                       [("t1.vcc", "uno.5V"), ("t1.gnd", "uno.GND"), ("t1.output", "uno.A0")])
    assert "const int PIN_T1 = A0;" in r["code"]
    assert "5000.0 / 1023.0" in r["code"] and "Serial.begin(9600);" in r["code"]


def test_parts_loose_ones_and_errors_remaining_in_the_notes():
    r = generate_code({"uno": "arduino_uno", "led1": "led", "s": "servo"},
                       [("uno.5V", "uno.GND"), ("s.signal", "uno.D9")])
    assert not r["ok"]
    notes = " ".join(r["notes"])
    assert '"led1" does not go to any pin' in notes and "error" in notes
    assert "PIN_LED1" not in r["code"] and "PIN_S = 9" in r["code"]


def test_led_on_an_input_only_pin_warns():
    r = generate_code({"esp": "esp32", "r": "resistor", "l": "led"},
                       [("esp.GPIO35", "r.a"), ("r.b", "l.anode"), ("l.cathode", "esp.GND")])
    assert any("input only" in n for n in r["notes"])


def test_without_board_o_pin_nonexistent():
    with pytest.raises(ErrorAssembly):
        generate_code({"led1": "led"}, [])
    with pytest.raises(ErrorAssembly):
        generate_code({"uno": "arduino_uno"}, [("uno.D99", "uno.GND")])


def test_identifiers_odd_ones():
    r = generate_code({"uno": "arduino_uno", "1-led": "led"}, [("uno.D2", "1-led.anode")])
    assert "PIN_P_1_LED" in r["code"]


@pytest.mark.parametrize("name", list(GUIDES))
def test_the_guides_generate_all_code(name):
    parts, wires = for_validation(GUIDES[name])
    r = generate_code(parts, wires)
    assert r["ok"] and "void loop()" in r["code"]


def test_api_and_tool(tmp_path):
    with TestClient(create_app(do_config(tmp_path, claude_key=""), dir_panel=tmp_path / "no")) as c:
        body = {"parts": {"uno": "arduino_uno", "s": "servo"},
                  "wires": [["s.signal", "uno.D9"], ["s.vcc", "uno.5V"], ["s.gnd", "uno.GND"]]}
        r = c.post("/api/circuits/code", headers=CAB, json=body)
        assert r.status_code == 200 and "#include <Servo.h>" in r.json()["code"]
        assert c.post("/api/circuits/code", headers=CAB, json={"parts": {"l": "led"}, "wires": []}).status_code == 422
        assert c.post("/api/circuits/code", json=body).status_code == 401
