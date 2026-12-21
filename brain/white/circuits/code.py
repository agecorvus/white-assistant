"""Arduino code generator (.ino) from the workshop build.

Reads the parts and wires, finds which board pin each part goes to and writes a
sketch with those real pins. No AI and no tokens: simple templates per part type
(LED, servo and TMP36 sensor).

`loop()` does not use `delay()`: each part has its own `millis()` timer, so
several parts work at once without blocking each other.
"""

from __future__ import annotations

import re

from .catalog import MODELS
from .validator import ErrorAssembly, _networks, validate

KINDS_WITH_CODE = ("led", "servo", "tmp36")


def _identifier(id_: str) -> str:
    """"led-1" -> "LED_1": a valid C name for the constants."""
    clean = re.sub(r"[^A-Za-z0-9]", "_", id_).upper().strip("_") or "PART"
    return clean if not clean[0].isdigit() else f"P_{clean}"


def _number_pin(kind_board: str, pin: str) -> str:
    """How the pin is written in code: "D13" -> "13", "A0" -> "A0", "GPIO34" -> "34"."""
    if pin.startswith("GPIO"):
        return pin.removeprefix("GPIO")
    return pin[1:] if pin.startswith("D") else pin


def generate(parts: dict[str, str], wires: list[tuple[str, str]]) -> dict:
    """Returns {"ok", "board", "code", "notes", "validation"}.

    Raises an error if a part or pin does not exist, or if there is no board.
    """
    validation = validate(parts, wires)  # checks that everything exists
    boards = [i for i, t in parts.items() if MODELS[t].logic]
    if not boards:
        raise ErrorAssembly("Generating code needs a board (Arduino Uno, Nano or ESP32).")
    board = boards[0]
    kind_board = parts[board]
    esp32 = kind_board == "esp32"
    notes: list[str] = []
    if len(boards) > 1:
        notes.append(f'There are {len(boards)} boards: I generate the code only for "{board}".')
    if validation["errors"]:
        notes.append(f"The build has {validation['errors']} error(s): fix them before uploading the code.")

    networks = _networks(wires)
    network_of = {p: i for i, network in enumerate(networks) for p in network}

    def network(ref: str) -> set[str]:
        return networks[network_of[ref]] if ref in network_of else set()

    def a_through(ref: str) -> set[str]:
        """The pin's net plus whatever is on the other side of its resistors."""
        total = set(network(ref))
        for q in list(total):
            rid, _, rpin = q.partition(".")
            if parts.get(rid) in MODELS and MODELS[parts[rid]].extra.get("ohmios"):
                total |= network(f"{rid}.{'b' if rpin == 'a' else 'a'}")
        return total

    def pins_board(refs: set[str]) -> list[str]:
        """GPIO pins of the chosen board found in those nets."""
        model = MODELS[kind_board]
        output = []
        for q in sorted(refs):
            pid, _, pnom = q.partition(".")
            if pid == board and model.pin(pnom).kind == "gpio":
                output.append(pnom)
        return output

    leds, servos, sensors = [], [], []
    for id_, kind in parts.items():
        if kind not in KINDS_WITH_CODE:
            continue
        name = _identifier(id_)
        if kind == "led":
            anode, cathode = pins_board(a_through(f"{id_}.anode")), pins_board(a_through(f"{id_}.cathode"))
            pin = (anode or cathode or [None])[0]
            if pin:
                # If the board goes to the cathode (anode to 5V/3V3), the LED lights with LOW.
                leds.append((name, id_, _number_pin(kind_board, pin), bool(anode)))
                if MODELS[kind_board].pin(pin).only_input:
                    notes.append(f'LED "{id_}": {pin} is input-only on the ESP32, it cannot light it. '
                                 "Use another GPIO (for example 2 or 4).")
        elif kind == "servo":
            pin = (pins_board(network(f"{id_}.signal")) or [None])[0]
            if pin:
                servos.append((name, id_, _number_pin(kind_board, pin)))
        elif kind == "tmp36":
            pin = (pins_board(network(f"{id_}.output")) or [None])[0]
            if pin:
                sensors.append((name, id_, _number_pin(kind_board, pin)))
        if not pin:
            notes.append(f'{MODELS[kind].name} "{id_}" does not go to any pin of "{board}": left out.')

    if not (leds or servos or sensors):
        notes.append("No part is connected to the board: the code is empty.")

    code = _write(MODELS[kind_board].name, esp32, leds, servos, sensors)
    if servos and esp32:
        notes.append("On the ESP32 the servo uses the ESP32Servo library: install it from the library manager.")
    if servos and not esp32 and any(l[2] in ("9", "10") for l in leds):
        notes.append("On the Uno the Servo library uses the timer of pins 9 and 10: "
                     "an LED there works with digitalWrite, but not with analogWrite.")
    return {"ok": validation["errors"] == 0, "board": board, "code": code, "notes": notes,
            "validation": validation}


def _write(name_board: str, esp32: bool, leds, servos, sensors) -> str:
    """Assembles the sketch text. One section per part, with comments."""
    L: list[str] = [
        f"// Generated by White for {name_board}.",
        "// Pins taken from the workshop build.",
        "",
    ]
    if servos:
        L.append('#include <ESP32Servo.h>  // library "ESP32Servo"' if esp32 else "#include <Servo.h>")
        L.append("")
    for name, id_, pin, height in leds:
        L.append(f'const int PIN_{name} = {pin};  // LED "{id_}"'
                 + ("" if height else " (lights with LOW)"))
    for name, id_, pin in servos:
        L.append(f'const int PIN_{name} = {pin};  // servo signal "{id_}"')
    for name, id_, pin in sensors:
        L.append(f'const int PIN_{name} = {pin};  // TMP36 output "{id_}"')
    if leds or servos or sensors:
        L.append("")

    for name, *_ in leds:
        L.append(f"bool on_{name} = false;")
        L.append(f"unsigned long last_{name} = 0;")
    for name, *_ in servos:
        L.append(f"Servo servo_{name};")
        L.append(f"int angle_{name} = 0;")
        L.append(f"unsigned long last_{name} = 0;")
    for name, *_ in sensors:
        L.append(f"unsigned long last_{name} = 0;")
    if leds or servos or sensors:
        L.append("")

    if sensors:
        if esp32:
            L += ["// TMP36: 10 mV per °C, with 500 mV at 0 °C.",
                  "float leerTemperatura(int pin) {",
                  "  float mv = analogReadMilliVolts(pin);  // the ESP32 already corrects its ADC",
                  "  return (mv - 500.0) / 10.0;",
                  "}", ""]
        else:
            L += ["// TMP36: 10 mV per °C, with 500 mV at 0 °C. The Uno's ADC goes from 0 to 1023 (5 V).",
                  "float leerTemperatura(int pin) {",
                  "  float mv = analogRead(pin) * 5000.0 / 1023.0;",
                  "  return (mv - 500.0) / 10.0;",
                  "}", ""]

    L.append("void setup() {")
    if sensors:
        L.append(f"  Serial.begin({115200 if esp32 else 9600});")
        if esp32:
            L.append("  analogReadResolution(12);")
    for name, _, _, height in leds:
        L.append(f"  pinMode(PIN_{name}, OUTPUT);")
        L.append(f"  digitalWrite(PIN_{name}, {'LOW' if height else 'HIGH'});  // starts off")
    for name, *_ in servos:
        L.append(f"  servo_{name}.attach(PIN_{name});")
        L.append(f"  servo_{name}.write(0);")
    L += ["}", "", "void loop() {", "  unsigned long now = millis();"]
    for name, id_, _, height in leds:
        L += ["",
              f'  // LED "{id_}": toggles every half second.',
              f"  if (now - last_{name} >= 500) {{",
              f"    last_{name} = now;",
              f"    on_{name} = !on_{name};",
              f"    digitalWrite(PIN_{name}, on_{name} ? {'HIGH : LOW' if height else 'LOW : HIGH'});",
              "  }"]
    for name, id_, _ in servos:
        L += ["",
              f'  // Servo "{id_}": goes from 0° to 180° and back, every second.',
              f"  if (now - last_{name} >= 1000) {{",
              f"    last_{name} = now;",
              f"    angle_{name} = angle_{name} == 0 ? 180 : 0;",
              f"    servo_{name}.write(angle_{name});",
              "  }"]
    for name, id_, _ in sensors:
        L += ["",
              f'  // TMP36 "{id_}": prints the temperature over serial every second.',
              f"  if (now - last_{name} >= 1000) {{",
              f"    last_{name} = now;",
              f"    Serial.print(\"{id_}: \");",
              f"    Serial.print(leerTemperatura(PIN_{name}), 1);",
              "    Serial.println(\" °C\");",
              "  }"]
    L.append("}")
    return "\n".join(L) + "\n"
