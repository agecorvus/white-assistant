""""Show me how to wire it" guides.

Each guide is just a list of parts and wires with one sentence per step: little
text and zero tokens. The panel animates it part by part and wire by wire.
"""

GUIDES: dict[str, dict] = {
    "led_uno": {
        "title": "Blinking LED with Arduino Uno",
        "words": ["led", "blink", "blinking", "light"],
        "parts": [
            {"id": "uno", "kind": "arduino_uno", "pos": [0, 0, 0]},
            {"id": "r1", "kind": "resistor", "pos": [-1.2, 0, -4.2]},
            {"id": "led1", "kind": "led", "pos": [1.4, 0, -4.2]},
        ],
        "steps": [
            {"wire": ["uno.D13", "r1.a"], "color": "#ffb000",
             "text": "From pin 13 to the 220 Ω resistor: it limits the LED current."},
            {"wire": ["r1.b", "led1.anode"], "color": "#ffb000",
             "text": "From the resistor to the long leg of the LED (anode, +)."},
            {"wire": ["led1.cathode", "uno.GND"], "color": "#222222",
             "text": "From the short leg (cathode) to GND to close the circuit."},
        ],
        "code": "void setup(){ pinMode(13, OUTPUT); }\n"
                  "void loop(){ digitalWrite(13, HIGH); delay(500); digitalWrite(13, LOW); delay(500); }",
    },
    "servo_uno": {
        "title": "SG90 servo with Arduino Uno",
        "words": ["servo", "motor", "sg90"],
        "parts": [
            {"id": "uno", "kind": "arduino_uno", "pos": [0, 0, 0]},
            {"id": "servo1", "kind": "servo", "pos": [0, 0, -5]},
        ],
        "steps": [
            {"wire": ["servo1.gnd", "uno.GND"], "color": "#5a3a1a",
             "text": "Brown servo wire to GND."},
            {"wire": ["servo1.vcc", "uno.5V"], "color": "#d01818",
             "text": "Red wire to 5V: the servo needs between 4.8 and 6 V."},
            {"wire": ["servo1.signal", "uno.D9"], "color": "#ff8c00",
             "text": "Orange wire (signal) to pin 9, which has PWM."},
        ],
        "code": "#include <Servo.h>\nServo s;\nvoid setup(){ s.attach(9); }\n"
                  "void loop(){ s.write(0); delay(1000); s.write(180); delay(1000); }",
    },
    "temperature_esp32": {
        "title": "TMP36 temperature sensor with ESP32",
        "words": ["temperature", "tmp36", "sensor", "termometro"],
        "parts": [
            {"id": "esp", "kind": "esp32", "pos": [0, 0, 0]},
            {"id": "t1", "kind": "tmp36", "pos": [0, 0, -3.5]},
        ],
        "steps": [
            {"wire": ["t1.vcc", "esp.3V3"], "color": "#d01818",
             "text": "Left leg of the TMP36 to 3V3: the ESP32 does not tolerate 5 V on its pins."},
            {"wire": ["t1.gnd", "esp.GND"], "color": "#222222",
             "text": "Right leg to GND."},
            {"wire": ["t1.output", "esp.GPIO34"], "color": "#2fbf71",
             "text": "Middle leg (analog output) to GPIO34, which is ADC1 and works with wifi."},
        ],
        "code": "void setup(){ Serial.begin(115200); analogReadResolution(12); }\n"
                  "void loop(){ float mv = analogReadMilliVolts(34); Serial.println((mv - 500) / 10.0); delay(1000); }",
    },
}


def search_guide(text: str) -> str | None:
    """Returns the name of the guide that best matches the text."""
    text = text.lower()
    best, points = None, 0
    for name, g in GUIDES.items():
        p = sum(1 for word in g["words"] if word in text)
        if "esp32" in text and "esp32" in name:
            p += 1
        if ("arduino" in text or "uno" in text) and name.endswith("_uno"):
            p += 1
        if p > points:
            best, points = name, p
    return best


def for_validation(guide: dict) -> tuple[dict[str, str], list[tuple[str, str]]]:
    parts = {p["id"]: p["kind"] for p in guide["parts"]}
    wires = [tuple(step["wire"]) for step in guide["steps"]]
    return parts, wires
