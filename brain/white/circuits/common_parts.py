"""Common Arduino and ESP32 parts for the first load of the catalogue.

To add a part: one more `_module(...)` call in the list below. Pins are placed
automatically in a row along the front edge of the part, in the same order as
they are silkscreened on the module.

The data comes from the pinout silkscreened on the module and from the chip's
datasheet (linked in `datasheet` when there is an official one). No images are
copied: the panel draws a box with the name and the labelled pins.

Pin types (details in `catalog.py`): vcc (with range), gnd, output_digital (with
volts if its level is not that of vcc), input_digital (range = voltage it
accepts), output_analog, sda/scl, load (draws from the gpio itself) and passive.
"""

from __future__ import annotations

from .catalog import Model, Pin

STEP = 0.254  # standard pin pitch: 2.54 mm


def _module(kind, name, size, color, pins, **sheet) -> Model:
    """Part with its pins in a row along the front edge."""
    width, _, background = size
    n = len(pins)
    z = background / 2 - 0.15
    listing = []
    for i, (pnombre, ptipo, *rest) in enumerate(pins):
        extra = rest[0] if rest else {}
        x = (i - (n - 1) / 2) * STEP * 1.5
        listing.append(Pin(pnombre, ptipo, x=round(x, 3), z=round(z, 3), **extra))
    sheet.setdefault("source", "Pinout silkscreened on the module and chip datasheet")
    return Model(kind, name, size, color, tuple(listing), **sheet)


def _nano() -> Model:
    """Arduino Nano: same chip as the Uno, small format."""
    pwm = {3, 5, 6, 9, 10, 11}
    reserved = {0: "USB RX: if you use it, uploads and the serial monitor will fail",
                  1: "USB TX: if you use it, uploads and the serial monitor will fail"}
    pins = [Pin(f"D{i}", "gpio", x=-2.0 + i * STEP, z=-0.75, pwm=i in pwm, reserved=reserved.get(i, ""))
             for i in range(14)]
    i2c = {4: "sda", 5: "scl"}
    for i in range(8):
        # The Nano's A6 and A7 are analog only: they cannot be digital outputs.
        pins.append(Pin(f"A{i}", "gpio", x=-2.0 + i * STEP, z=0.75, adc=True,
                         only_input=i >= 6, pwm=False, i2c=i2c.get(i, "")))
    pins += [
        Pin("5V", "power", x=0.2, z=0.75, volts=5.0),
        Pin("3V3", "power", x=0.2 + STEP, z=0.75, volts=3.3),
        Pin("GND", "gnd", x=0.2 + 2 * STEP, z=0.75),
        Pin("GND2", "gnd", x=1.6, z=-0.75),
        Pin("VIN", "vcc", x=0.2 + 3 * STEP, z=0.75, range_of=(7.0, 12.0)),
    ]
    return Model("arduino_nano", "Arduino Nano", (4.5, 0.15, 1.8), "#1f5aa6", tuple(pins), logic=5.0,
                  description="Like the Uno, but small and breadboard-friendly. A6 and A7 only read analog.",
                  extra={"ma_pin": 20, "ma_pin_max": 40, "ma_total": 200,
                         "ma_power": {"5V": 450, "3V3": 50}, "i2c_fixed": True},
                  alias=("nano", "arduino nano", "nano v3"), category="board",
                  function="small microcontroller board for breadboards, 5 V logic",
                  voltage=(5.0,), consumption_ma=30,
                  datasheet="https://docs.arduino.cc/hardware/nano/",
                  source="Official Arduino documentation (docs.arduino.cc)", license="CC BY-SA 4.0")


PARTS_COMMON: tuple[Model, ...] = (
    _nano(),

    # ---------- basics ----------
    _module("push_button", "Push button", (0.6, 0.35, 0.6), "#333333",
            [("a", "passive"), ("b", "passive")],
            description="Joins its two legs when pressed. Read it with INPUT_PULLUP: one leg to the pin, the other to GND.",
            alias=("push_button", "button", "pushbutton", "push switch"), category="basic",
            function="button to give an order, detect a press", voltage=(3.3, 5.0)),
    _module("potentiometer", "10 kΩ potentiometer", (1.0, 0.6, 1.0), "#2b5fa8",
            [("vcc", "vcc", {"range_of": (0.0, 5.5)}), ("cursor", "output_analog"), ("gnd", "gnd")],
            description="Variable voltage divider. Ends to 5V/3V3 and GND, centre to an analog pin.",
            alias=("potentiometer", "pot", "trimmer", "knob"), category="basic",
            function="rotary knob to adjust a value, regulate", voltage=(3.3, 5.0), consumption_ma=0.5),
    _module("buzzer", "Active buzzer", (1.2, 0.8, 1.2), "#111111",
            [("positive", "load"), ("negative", "gnd")],
            description="Beeps when powered. Draws about 30 mA: more than recommended for a pin.",
            alias=("buzzer", "beeper", "active buzzer"), category="actuator",
            function="make a beep or alarm sound", voltage=(3.3, 5.0), consumption_ma=30,
            extra={"loading_ma": 30}),
    _module("motor_dc", "DC motor", (2.5, 2.0, 2.0), "#c0c0c0",
            [("a", "load"), ("b", "gnd")],
            description="Small 3–6 V motor. Never straight to a pin: it needs a transistor or a driver.",
            alias=("motor", "dc motor", "direct current motor", "hobby motor"), category="actuator",
            function="motor that spins continuously, move wheels or a fan", voltage=(3.3, 5.0),
            consumption_ma=200, pico_ma=800, extra={"loading_ma": 200}),

    # ---------- sensors ----------
    _module("hc_sr04", "HC-SR04 distance sensor", (4.5, 1.5, 2.0), "#1f5fbf",
            [("vcc", "vcc", {"range_of": (4.5, 5.5)}), ("trig", "input_digital", {"range_of": (2.5, 5.5)}),
             ("echo", "output_digital"), ("gnd", "gnd")],
            description="Ultrasound from 2 to 400 cm. Runs at 5 V: its ECHO gives 5 V (divider for the ESP32).",
            alias=("hc-sr04", "hcsr04", "hc sr04", "ultrasonic sensor", "ultrasound"), category="sensor",
            function="measure distance with ultrasound, detect obstacles", voltage=(5.0,), consumption_ma=15,
            datasheet="https://cdn.sparkfun.com/datasheets/Sensors/Proximity/HCSR04.pdf"),
    _module("pir", "HC-SR501 PIR motion sensor", (3.2, 2.4, 2.4), "#f2f2f2",
            [("vcc", "vcc", {"range_of": (4.5, 20.0)}), ("output", "output_digital", {"volts": 3.3}),
             ("gnd", "gnd")],
            description="Detects people by infrared. Needs 5 V, but its output is 3.3 V.",
            alias=("pir", "hc-sr501", "hcsr501", "presence sensor", "pir sensor"), category="sensor",
            function="detect motion or the presence of people", voltage=(5.0,), consumption_ma=0.1),
    _module("dht11", "DHT11 sensor (module)", (1.5, 0.8, 2.0), "#3a8fd6",
            [("vcc", "vcc", {"range_of": (3.0, 5.5)}), ("data", "output_digital"), ("gnd", "gnd")],
            description="Basic temperature and humidity (±2 °C). The module already has the pull-up resistor.",
            alias=("dht11", "dht 11", "dht11 humidity sensor"), category="sensor",
            function="measure air temperature and humidity, cheap and not very accurate", voltage=(3.3, 5.0),
            consumption_ma=1.5,
            datasheet="https://www.mouser.com/datasheet/2/758/DHT11-Technical-Data-Sheet-Translated-Version-1143054.pdf"),
    _module("dht22", "DHT22 / AM2302 sensor (module)", (1.6, 0.8, 2.5), "#f2f2f2",
            [("vcc", "vcc", {"range_of": (3.3, 6.0)}), ("data", "output_digital"), ("gnd", "gnd")],
            description="More accurate temperature and humidity (±0.5 °C). Read it every 2 seconds at most.",
            alias=("dht22", "am2302", "dht 22", "dht22 humidity sensor"), category="sensor",
            function="measure air temperature and humidity with good accuracy", voltage=(3.3, 5.0),
            consumption_ma=1.5, datasheet="https://www.sparkfun.com/datasheets/Sensors/Temperature/DHT22.pdf"),
    _module("ds18b20", "DS18B20 temperature probe (module)", (1.5, 0.6, 1.5), "#222222",
            [("vcc", "vcc", {"range_of": (3.0, 5.5)}), ("data", "output_digital"), ("gnd", "gnd")],
            description="Digital temperature (1-Wire), waterproof. The module has the 4.7 kΩ resistor.",
            alias=("ds18b20", "temperature probe", "water temperature sensor", "1-wire"),
            category="sensor", function="measure the temperature of liquids or outdoors with a waterproof probe",
            voltage=(3.3, 5.0), consumption_ma=1.5,
            datasheet="https://www.analog.com/medium/en/technical-documentation/data-sheets/DS18B20.pdf"),
    _module("bmp280", "BMP280 sensor (pressure, 3.3 V)", (1.5, 0.3, 1.2), "#6a2c8f",
            [("vcc", "vcc", {"range_of": (1.8, 3.6)}), ("gnd", "gnd"), ("scl", "scl"), ("sda", "sda")],
            description="Pressure and temperature over I2C. The most common purple module has NO regulator: 3.3 V only.",
            alias=("bmp280", "barometric sensor", "barometer", "pressure sensor"), category="sensor",
            function="measure air pressure, altitude and temperature over I2C, at 3.3 V", voltage=(3.3,),
            consumption_ma=1,
            datasheet="https://www.bosch-sensortec.com/medium/boschsensortec/downloads/datasheets/bst-bmp280-ds001.pdf"),
    _module("mpu6050", "MPU-6050 accelerometer and gyroscope (GY-521)", (2.0, 0.3, 1.6), "#1f4fa0",
            [("vcc", "vcc", {"range_of": (3.3, 5.5)}), ("gnd", "gnd"), ("scl", "scl"), ("sda", "sda")],
            description="Tilt, rotation and acceleration over I2C. The GY-521 has a regulator: 3.3 or 5 V.",
            alias=("mpu6050", "mpu-6050", "gy-521", "accelerometer", "gyroscope"), category="sensor",
            function="measure tilt, acceleration and rotation, detect knocks or movement of the device",
            voltage=(3.3, 5.0), consumption_ma=4,
            datasheet="https://invensense.tdk.com/wp-content/uploads/2015/02/MPU-6000-Datasheet1.pdf"),
    _module("ldr", "LDR light sensor (module)", (3.0, 0.6, 1.4), "#1f5fbf",
            [("vcc", "vcc", {"range_of": (3.3, 5.5)}), ("gnd", "gnd"), ("do", "output_digital"),
             ("ao", "output_analog")],
            description="Photoresistor with comparator: AO gives the light level, DO signals when the threshold is crossed.",
            alias=("ldr", "photocell", "photoresistor", "light sensor"), category="sensor",
            function="measure ambient light, know whether it is day or night", voltage=(3.3, 5.0), consumption_ma=3),
    _module("soil_moisture", "Capacitive soil moisture sensor", (2.3, 0.3, 9.0), "#111111",
            [("gnd", "gnd"), ("vcc", "vcc", {"range_of": (3.3, 5.5)}), ("aout", "output_analog")],
            description="Stick it in the pot. Analog output: the drier the soil, the higher the voltage.",
            alias=("soil moisture", "soil sensor", "hygrometer", "watering sensor"), category="sensor",
            function="measure the soil moisture of a plant for watering", voltage=(3.3, 5.0), consumption_ma=5),

    # ---------- screens and lights ----------
    _module("oled_ssd1306", "0.96\" SSD1306 OLED screen (I2C)", (2.7, 0.3, 2.8), "#0a0a0a",
            [("gnd", "gnd"), ("vcc", "vcc", {"range_of": (3.3, 5.5)}), ("scl", "scl"), ("sda", "sda")],
            description="128×64 pixels over I2C (address 0x3C). Has a regulator: 3.3 or 5 V.",
            alias=("oled", "ssd1306", "oled screen", "small oled"), category="screen",
            function="small screen to show text or graphics", voltage=(3.3, 5.0), consumption_ma=20,
            datasheet="https://cdn-shop.adafruit.com/datasheets/SSD1306.pdf"),
    _module("lcd_i2c", "16×2 LCD screen with I2C (PCF8574)", (8.0, 1.2, 3.6), "#2a7a2a",
            [("gnd", "gnd"), ("vcc", "vcc", {"range_of": (4.5, 5.5)}), ("sda", "sda"), ("scl", "scl")],
            description="Two lines of 16 characters. Runs at 5 V; the adapter has pull-ups to 5 V on the bus.",
            alias=("lcd", "lcd 16x2", "1602", "lcd screen", "i2c lcd"), category="screen",
            function="two-line text screen", voltage=(5.0,), consumption_ma=30, pico_ma=80,
            datasheet="https://www.ti.com/lit/ds/symlink/pcf8574.pdf"),
    _module("ws2812", "8-LED WS2812B RGB ring", (3.2, 0.3, 3.2), "#111111",
            [("vcc", "vcc", {"range_of": (3.5, 5.3)}), ("gnd", "gnd"), ("din", "input_digital")],
            description="Addressable colour LEDs. Each LED draws up to 60 mA at full white.",
            alias=("ws2812", "ws2812b", "neopixel", "led strip", "led ring", "rgb led"), category="screen",
            function="addressable colour lights, RGB LED strip or ring", voltage=(5.0,),
            consumption_ma=160, pico_ma=480, datasheet="https://cdn-shop.adafruit.com/datasheets/WS2812B.pdf"),

    # ---------- modules and communication ----------
    _module("relay", "1-channel relay module (5 V)", (5.0, 1.8, 2.6), "#1f5fbf",
            [("vcc", "vcc", {"range_of": (4.5, 5.5)}), ("gnd", "gnd"), ("in", "input_digital")],
            description="Switches higher-power devices. Careful with mains voltage! The coil draws ~70 mA.",
            alias=("relay", "relay module"), category="module",
            function="turn on and off a higher-power or mains device", voltage=(5.0,), consumption_ma=70),
    _module("hc05", "HC-05 bluetooth", (4.4, 0.5, 1.6), "#1f5fbf",
            [("vcc", "vcc", {"range_of": (3.6, 6.0)}), ("gnd", "gnd"), ("txd", "output_digital", {"volts": 3.3}),
             ("rxd", "input_digital", {"range_of": (0.0, 3.6)})],
            description="Serial port over classic bluetooth. Its RXD is 3.3 V: from an Uno, use a divider.",
            alias=("hc-05", "hc05", "bluetooth", "bluetooth module"), category="communication",
            function="wireless communication over bluetooth with the phone", voltage=(5.0,), consumption_ma=40),
    _module("nrf24l01", "nRF24L01+ radio", (2.9, 0.3, 1.5), "#111111",
            [("gnd", "gnd"), ("vcc", "vcc", {"range_of": (1.9, 3.6)}), ("ce", "input_digital"),
             ("csn", "input_digital"), ("sck", "input_digital"), ("mosi", "input_digital"),
             ("miso", "output_digital", {"volts": 3.3})],
            description="2.4 GHz radio between boards, over SPI. Power it ONLY at 3.3 V (its signals tolerate 5 V).",
            alias=("nrf24", "nrf24l01", "nrf", "radio 2.4"), category="communication",
            function="radio communication between two boards, up to about 100 m", voltage=(3.3,), consumption_ma=12,
            pico_ma=115,
            datasheet="https://www.sparkfun.com/datasheets/Components/SMD/nRF24L01Pluss_Preliminary_Product_Specification_v1_0.pdf"),
)

# Extended catalogue (over a hundred kit parts), in its own file to keep this one short. Imported at
# the end because it uses `_module`.
from .extended_parts import PARTS_EXTENDED  # noqa: E402

from .drone_parts import PARTS_DRONES  # noqa: E402

PARTS_COMMON = PARTS_COMMON + PARTS_EXTENDED + PARTS_DRONES
