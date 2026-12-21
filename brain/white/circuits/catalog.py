"""Electronics parts catalogue: pins, types and position in the 3D panel.

A single source for the validator (Python) and the panel (which downloads it
through the API). Panel units: 1 = 10 mm. Pin coordinates are (x, z) on the top
face of the part, with the origin at its centre.

Pin types:
  power           supplies a voltage (a board's 5V, 3V3)   -> volts
  gnd             ground
  gpio            board pin                                -> pwm, adc, only_input
  vcc             supply a part needs                      -> range_of (min, max)
  signal          signal input of a part (servo)           -> needs pwm
  output_analog   output of an analog sensor               -> needs adc
  output_digital  output of a sensor or module (echo, PIR) -> to a gpio; at its vcc voltage
  input_digital   input of a module (relay, trigger)       -> driven by a gpio
  sda, scl        a module's I2C bus                       -> board pin with i2c="sda"/"scl"
  load            draws current straight from the gpio (buzzer, motor)
  passive         ends of resistors, LEDs, buttons, breadboards

Each part also carries its data sheet: aliases, category, what it is for, working
voltage, consumption, datasheet, source, licence and whether it is verified.
"Unverified" parts (for example, brought in from the internet) prevent a build
from being declared good.

`MODELS` is the in-memory registry used by the validator and the code generator.
At start-up it is filled from the database (`store.py`); without a database it
keeps the parts of this module and of `common_parts.py`.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass(frozen=True)
class Pin:
    name: str
    kind: str
    x: float = 0.0
    z: float = 0.0
    volts: float | None = None
    pwm: bool = False
    adc: bool = False
    only_input: bool = False
    adc2: bool = False             # ESP32: ADC2 does not work while wifi is on
    range_of: tuple[float, float] | None = None
    i2c: str = ""                  # boards: "sda" or "scl" if it is the I2C bus pin
    reserved: str = ""            # boards: why it is best avoided (USB, boot...)


@dataclass(frozen=True)
class Model:
    kind: str
    name: str
    size: tuple[float, float, float]     # width, height, depth
    color: str
    pins: tuple[Pin, ...]
    logic: float | None = None            # logic voltage if it is a board
    description: str = ""
    extra: dict = field(default_factory=dict)
    # --- catalogue data sheet ---
    alias: tuple[str, ...] = ()
    category: str = ""            # board | basic | sensor | actuator | screen | module | communication
    function: str = ""              # what it is for, in one sentence (read by the search by function)
    voltage: tuple[float, ...] = ()  # accepted working voltages (3.3, 5.0)
    consumption_ma: float | None = None  # typical consumption
    pico_ma: float | None = None     # peak consumption (motors starting up...)
    datasheet: str = ""
    image: str = ""               # link (reference only if the licence is unclear)
    model3d: str = ""             # glTF if there is one; otherwise the panel draws a labelled box
    source: str = ""
    license: str = ""
    verified: bool = True
    price: float | None = None    # guide price in € (see prices.py)

    def pin(self, name: str) -> Pin | None:
        return next((p for p in self.pins if p.name == name), None)

    def a_dict(self) -> dict:
        d = asdict(self)
        d["pins"] = [asdict(p) for p in self.pins]
        return d

    @classmethod
    def since_dict(cls, d: dict) -> "Model":
        """Inverse of a_dict (used by the database). Ignores unknown keys."""
        fields_pin = Pin.__dataclass_fields__
        pins = []
        for p in d.get("pins", []):
            p = {k: v for k, v in p.items() if k in fields_pin}
            if p.get("range_of") is not None:
                p["range_of"] = tuple(p["range_of"])
            pins.append(Pin(**p))
        fields = {k: v for k, v in d.items() if k in cls.__dataclass_fields__ and k != "pins"}
        for k in ("size", "alias", "voltage"):
            if k in fields and fields[k] is not None:
                fields[k] = tuple(fields[k])
        return cls(pins=tuple(pins), **fields)


def _one() -> Model:
    pwm = {3, 5, 6, 9, 10, 11}
    reserved = {0: "USB RX: if you use it, uploads and the serial monitor will fail",
                  1: "USB TX: if you use it, uploads and the serial monitor will fail"}
    digital = tuple(
        Pin(f"D{i}", "gpio", x=2.9 - i * 0.254 - (0.3 if i >= 8 else 0), z=-2.45, pwm=i in pwm,
            reserved=reserved.get(i, ""))
        for i in range(14)
    )
    wattage = (
        Pin("3V3", "power", x=-0.9, z=2.45, volts=3.3),
        Pin("5V", "power", x=-0.65, z=2.45, volts=5.0),
        Pin("GND", "gnd", x=-0.4, z=2.45),
        Pin("GND2", "gnd", x=-0.15, z=2.45),
        Pin("VIN", "vcc", x=0.1, z=2.45, range_of=(7.0, 12.0)),
    )
    i2c = {4: "sda", 5: "scl"}
    analog = tuple(Pin(f"A{i}", "gpio", x=0.8 + i * 0.254, z=2.45, adc=True, i2c=i2c.get(i, ""))
                       for i in range(6))
    return Model("arduino_uno", "Arduino Uno", (6.86, 0.15, 5.34), "#0f6e8c",
                  digital + wattage + analog, logic=5.0,
                  description="ATmega328P board. 5 V logic.",
                  # ATmega328P limits (datasheet, "Absolute Maximum Ratings"): 40 mA per pin as the
                  # absolute maximum, 20 mA recommended and 200 mA across all pins. 5V over USB: the
                  # 500 mA fuse; 3V3: the regulator gives about 50 mA.
                  extra={"ma_pin": 20, "ma_pin_max": 40, "ma_total": 200,
                         "ma_power": {"5V": 450, "3V3": 50}, "i2c_fixed": True},
                  alias=("arduino", "arduino uno r3", "atmega328p"), category="board",
                  function="microcontroller board for beginners, 5 V logic",
                  voltage=(5.0,), consumption_ma=50,
                  datasheet="https://docs.arduino.cc/hardware/one-rev3/",
                  source="Official Arduino documentation (docs.arduino.cc)", license="CC BY-SA 4.0")


def _esp32() -> Model:
    left = [("3V3", None), ("GND", None), ("15", "adc2"), ("2", "adc2"), ("4", "adc2"),
                 ("16", ""), ("17", ""), ("5", ""), ("18", ""), ("19", ""), ("21", ""),
                 ("22", ""), ("23", "")]
    right = [("5V", None), ("GND2", None), ("13", "adc2"), ("12", "adc2"), ("14", "adc2"),
               ("27", "adc2"), ("26", "adc2"), ("25", "adc2"), ("33", "adc"), ("32", "adc"),
               ("35", "input"), ("34", "input")]
    # Strapping pins: the wrong level at power-on prevents booting.
    reserved = {"12": "strapping pin: if it is high at power-on, the ESP32 does not boot",
                  "2": "strapping pin: must be low or floating to upload programs",
                  "15": "strapping pin: prints messages at power-on; avoid it if you can"}
    pins = []
    for side, listing in ((-1.15, left), (1.15, right)):
        for i, (name, trait) in enumerate(listing):
            x = -2.3 + i * 0.254 * 1.5
            if name == "3V3":
                pins.append(Pin(name, "power", x=x, z=side, volts=3.3))
            elif name == "5V":
                pins.append(Pin(name, "power", x=x, z=side, volts=5.0))
            elif name.startswith("GND"):
                pins.append(Pin(name, "gnd", x=x, z=side))
            else:
                pins.append(Pin(
                    f"GPIO{name}", "gpio", x=x, z=side,
                    pwm=trait != "input",
                    adc=trait in ("adc", "adc2", "input"),
                    adc2=trait == "adc2",
                    only_input=trait == "input",
                    i2c={"21": "sda", "22": "scl"}.get(name, ""),
                    reserved=reserved.get(name, ""),
                ))
    return Model("esp32", "ESP32 DevKit", (5.2, 0.15, 2.8), "#1d2b3a", tuple(pins), logic=3.3,
                  description="Microcontroller with wifi. 3.3 V logic: its pins do not tolerate 5 V.",
                  # ESP32 datasheet: about 40 mA per pin at most, 20 mA recommended. 3V3 comes from
                  # the board's regulator (AMS1117, ~600 mA, half of it for wifi).
                  extra={"ma_pin": 20, "ma_pin_max": 40, "ma_total": 1200,
                         "ma_power": {"5V": 450, "3V3": 300}, "i2c_fixed": False},
                  alias=("esp32", "esp32 devkit", "esp32 wroom", "esp-32", "nodemcu esp32"),
                  category="board", function="microcontroller board with wifi and bluetooth, 3.3 V logic",
                  voltage=(3.3,), consumption_ma=80, pico_ma=250,
                  datasheet="https://www.espressif.com/sites/default/files/documentation/esp32_datasheet_in.pdf",
                  source="Espressif datasheet", license="manufacturer documentation (link)")


MODELS: dict[str, Model] = {m.kind: m for m in (
    _one(),
    _esp32(),
    Model("led", "LED", (0.5, 0.9, 0.5), "#ff3b3b",
           (Pin("anode", "passive", x=0.13), Pin("cathode", "passive", x=-0.13)),
           description="Long leg = anode (+). Needs a series resistor.",
           extra={"vf": 2.0, "ma_max": 20}, alias=("led", "led diode", "red led", "light bulb"),
           category="basic", function="indicator light, turn on a light", voltage=(3.3, 5.0),
           consumption_ma=10, source="Typical values for a 5 mm red LED"),
    Model("resistor", "220 Ω resistor", (1.0, 0.25, 0.25), "#d8b47a",
           (Pin("a", "passive", x=-0.6), Pin("b", "passive", x=0.6)),
           description="Limits the current. 220 Ω suits an LED at 5 V or 3.3 V.",
           extra={"ohmios": 220}, alias=("resistor", "220 resistor", "220 ohm"),
           category="basic", function="limit the current of an LED", voltage=(3.3, 5.0),
           source="Standard passive component"),
    Model("servo", "SG90 servo", (2.3, 2.2, 1.2), "#2f6fd6",
           (Pin("signal", "signal", x=-0.3, z=0.9), Pin("vcc", "vcc", x=0, z=0.9, range_of=(4.8, 6.0)),
            Pin("gnd", "gnd", x=0.3, z=0.9)),
           description="Orange: signal (PWM), red: 5 V, brown: GND.",
           alias=("servo", "sg90", "servomotor", "micro servo", "sg90 servo"), category="actuator",
           function="motor that turns to a given angle (0 to 180 degrees), move an arm",
           voltage=(5.0,), consumption_ma=150, pico_ma=650,
           datasheet="http://www.ee.ic.ac.uk/pcheung/teaching/OF1_EE/stores/sg90_datasheet.pdf",
           source="TowerPro SG90 datasheet"),
    Model("tmp36", "TMP36 temperature sensor", (0.5, 0.5, 0.4), "#222222",
           (Pin("vcc", "vcc", x=-0.25, range_of=(2.7, 5.5)), Pin("output", "output_analog"),
            Pin("gnd", "gnd", x=0.25)),
           description="Analog output: 10 mV per °C. Goes to a pin with ADC.",
           alias=("tmp36", "tmp36 temperature sensor", "tmp 36"), category="sensor",
           function="measure temperature with an analog output, works at 3.3 V and 5 V",
           voltage=(3.3, 5.0), consumption_ma=0.05,
           datasheet="https://www.analog.com/medium/en/technical-documentation/data-sheets/TMP35_36_37.pdf",
           source="Analog Devices datasheet"),
    Model("protoboard", "Breadboard", (8.2, 0.85, 5.5), "#eeeeee",
           (Pin("rail+", "passive", x=0, z=-2.5), Pin("rail-", "passive", x=0, z=-2.2)),
           description="Breadboard. The + and − rails run along the whole edge.",
           alias=("protoboard", "breadboard"), category="basic",
           function="build circuits without soldering", voltage=(3.3, 5.0), source="Standard component"),
)}

# Core parts: used by the guides and the code generator. They cannot be replaced from the database
# by "unverified" parts.
BASICS = frozenset(MODELS)
SEED_BASIC = tuple(MODELS.values())  # exactly as shipped (for the first load)


def record(model: Model) -> None:
    """Adds or replaces a part in the in-memory registry."""
    if model.kind in BASICS and not model.verified:
        raise ValueError(f'"{model.kind}" is a core part and cannot be replaced by an unverified one')
    MODELS[model.kind] = model


def catalog() -> list[dict]:
    return [m.a_dict() for m in MODELS.values()]


# Common parts (sensors, modules, screens...). At the end to avoid the circular import.
from .common_parts import PARTS_COMMON  # noqa: E402

for _m in PARTS_COMMON:
    MODELS.setdefault(_m.kind, _m)
