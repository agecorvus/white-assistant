"""Demo: "how is a Flipper Zero built, piece by piece?", without AI.

The workshop adds, one by one, the catalog parts that play each role of the
Flipper, and White tells what each one does. (The STM32WB55 chip is replaced by an
ESP32, the CC1101 by a LoRa radio, and so on.)
"""

from __future__ import annotations

from .base import Answer, Context, rule, use

# (catalog part, short name, what White says)
STEPS = (
    ("esp32", "the brain",
     "First, the brain. The real Flipper has an STM32WB55, a Bluetooth chip that runs the system and rules "
     "everything else. Here an ESP32 does it."),
    ("oled_ssd1306", "the screen",
     "Now the screen. The Flipper has a small monochrome LCD for the dolphin and the menus, wired to the brain over SPI."),
    ("joystick", "the direction pad",
     "The five-way pad: up, down, left, right and the centre button. It moves you around the menus."),
    ("push_button", "the back button",
     "The back button leaves each menu. It is a push button that closes a circuit to ground."),
    ("lora_sx1278", "the sub-gigahertz radio",
     "The radio. The Flipper has a CC1101 that talks below 1 gigahertz: garage remotes, sensors, doorbells. "
     "Here a LoRa radio does it."),
    ("rc522", "the NFC and RFID reader",
     "The card reader. It reads proximity cards and key fobs at 13.56 megahertz, like those that open a front door."),
    ("receiver_ir", "the infrared",
     "The infrared. It learns and repeats the orders of a remote control: the TV, the air conditioning."),
    ("buzzer", "the speaker", "The speaker, for beeps and tunes when something happens."),
    ("vibrator", "the vibration motor", "The vibration motor, to warn you without noise."),
    ("microsd", "the microSD card", "The microSD slot, where captures, keys and apps are kept."),
    ("tp4056", "the battery charger",
     "Last, the battery charger. The Flipper has a lithium battery and a charger like this one to fill it over USB."),
)


def _flipper(ctx: Context, _m) -> Answer:
    done = [(use(ctx, "put_part", "part", {"part": kind}), name, text) for kind, name, text in STEPS]
    done = [d for d in done if d[0].data.get("part")]
    steps = [{"part": r.data["part"], "name": name, "text": text} for r, name, text in done]
    return Answer(
        text="Flipper Zero assembled: " + ", ".join(name for _, name, _ in done) + ".",
        rule="flipper", pending_items=[p for r, _, _ in done for p in r.pending_items],
        data={"simulation": {"title": "Flipper Zero, piece by piece", "steps": steps}})


_BUILD = r"(build|built|building|assemble|assembled|assembly|make|made|create|created|simulate|simulation|show me|start)"

RULES = [
    rule("budget_flipper", r"\b(how much|how long|what)\b.*\b(cost|costs|worth|consume|draw|last|battery|buy)\b.*\bflipper\b"
                           r"|\bhow (much|long)\b.*\bflipper\b.*\b(cost|consume|draw|last)\b"
                           r"|\b(shopping list|budget)\b.*\bflipper\b",
         lambda ctx, _m: use(ctx, "budget_assembly", "budget_flipper",
                             {"parts": [kind for kind, _, _ in STEPS], "battery_mah": 1000})),
    rule("flipper", rf"\bflipper\b.*\b({_BUILD}|piece by piece|step by step)\b|\b{_BUILD}\b.*\bflipper\b", _flipper),
]
