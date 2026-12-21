"""Guide prices (€, typical online shop) of each part in the catalogue.

They only serve to estimate the cost of a build; they are not an offer.
Anything missing here has no price (None) and the panel does not add it up.
"""

PRICES: dict[str, float] = {
    # boards
    "arduino_uno": 24.0, "arduino_nano": 9.5, "esp32": 8.0, "flight_controller_f4": 45.0,
    # basics
    "led": 0.1, "resistor": 0.05, "resistor_10k": 0.05, "resistor_1k": 0.05,
    "resistor_4k7": 0.05, "protoboard": 4.0, "push_button": 0.3, "potentiometer": 0.8,
    "led_rgb": 0.4, "transistor_npn": 0.15, "mosfet_irlz44n": 1.2, "diode_1n4007": 0.08,
    "capacitor_100uf": 0.15, "capacitor_100nf": 0.1, "optocoupler": 0.6, "toggle_switch": 0.5,
    "battery_lipo_4s": 28.0, "chassis_quad_5": 25.0, "plane_fixed_wing": 60.0, "helicopter_rc": 80.0,
    # sensors
    "tmp36": 1.5, "hc_sr04": 2.5, "pir": 2.0, "dht11": 2.5, "dht22": 5.5, "ds18b20": 2.5,
    "bmp280": 3.0, "bme280": 5.5, "aht20": 3.0, "sht31": 8.0, "bh1750": 2.5, "vl53l0x": 6.0,
    "rcwl0516": 2.0, "am312": 2.0, "mq2": 3.5, "mq135": 3.5, "mq7": 3.5, "sound_ky038": 1.5,
    "flame": 1.5, "rain": 1.5, "water_level": 1.2, "soil_moisture": 1.5, "soil_moisture_res": 1.0,
    "tcrt5000": 1.2, "obstacle_ir": 1.2, "receiver_ir": 1.0, "hall": 1.5, "reed": 1.0,
    "tilt": 1.0, "joystick": 2.0, "encoder": 2.0, "keypad_4x4": 2.5, "touch_ttp223": 1.0,
    "acs712": 3.5, "ina219": 4.5, "hx711": 3.0, "max30102": 6.0, "pulse": 3.0, "ds3231": 3.0,
    "gps_neo6m": 9.0, "gps_m8n": 15.0, "adxl345": 4.0, "hmc5883l": 3.5, "max6675": 5.0,
    "lm35": 1.5, "flowmeter": 5.0, "rc522": 3.5, "ldr": 0.4, "mpu6050": 3.5,
    "max4466": 4.0, "inmp441": 5.0, "camera_fpv": 18.0,
    # actuadores
    "servo": 3.5, "servo_mg996r": 9.0, "stepper_28byj48": 4.0, "motor_dc": 2.0, "l298n": 4.5,
    "tb6612": 5.0, "a4988": 3.5, "mosfet_irf520": 2.0, "buzzer": 0.8, "buzzer_passive": 0.8,
    "vibrator": 1.2, "water_pump": 4.5, "laser_ky008": 1.5, "speaker": 2.0,
    "motor_brushless_2207": 18.0, "motor_brushless_1103": 12.0, "propeller_5045": 2.5,
    "propeller_plane": 3.0,
    # screens
    "oled_ssd1306": 4.5, "oled_sh1106": 5.5, "lcd_i2c": 5.0, "lcd_2004": 8.0, "ws2812": 0.4,
    "led_strip_ws2812": 12.0, "led_rgb_ky016": 1.5, "traffic_light": 2.0, "tm1637": 2.5, "max7219": 3.5,
    "st7735": 6.0, "ili9341": 12.0,
    # modules and communication
    "relay": 2.0, "relay_2": 3.0, "relay_4": 5.0, "dfplayer": 3.5, "pam8403": 2.0,
    "microsd": 2.0, "level_shifter": 1.5, "tp4056": 1.5, "lm2596": 3.0, "mt3608": 2.0,
    "ams1117": 1.0, "battery_holder_4aa": 1.5, "esc_4in1_45a": 55.0, "esc_30a": 15.0,
    "pdb_bec": 10.0, "balance_charger": 40.0, "hc05": 6.0, "hc06": 5.0, "nrf24l01": 2.5,
    "esp01": 3.0, "rf433_tx": 1.2, "rf433_rx": 1.2, "lora_sx1278": 9.0, "sim800l": 10.0,
    "mcp2515": 4.0, "receiver_elrs": 20.0, "vtx_5g8": 25.0,
}


def price_of(kind: str) -> float | None:
    return PRICES.get(kind)
