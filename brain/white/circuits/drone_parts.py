"""Parts for RC drones, planes and helicopters (multirotor, fixed wing and helicopter).

Same format as `extended_parts.py`. Workshop sizes are part units, not real
millimetres; the data sheet gives the real size. Careful with LiPo batteries: always
use a LiPo charger, never pierce them and never leave them charging unattended.
"""

from __future__ import annotations

from .extended_parts import _s

VBAT = {"range_of": (7.0, 25.2)}   # 2S a 6S
V5 = {"range_of": (4.5, 5.5)}

PARTS_DRONES = (
    # ---------- propulsion ----------
    _s("motor_brushless_2207", "2207 brushless motor (racing drone)", (3.0, 3.2, 3.0), "#2a2a2e",
       [("phase_a", "load"), ("phase_b", "load"), ("phase_c", "load")], "actuator",
       "move a drone propeller (1 to 1.5 kg of thrust, 4S-6S)",
       ["motor brushless", "brushless motor", "2207", "drone motor", "quad motor"], (14.8,), 30000,
       "Three wires, no polarity: swap two to reverse the spin. Only with an ESC; never to a pin. "
       "Real size: 27 mm in diameter, ~32 g. Kv 1700-2750.", pico_ma=40000),
    _s("motor_brushless_1103", "1103 brushless motor (micro drone / tinywhoop)", (1.6, 1.8, 1.6), "#2a2a2e",
       [("phase_a", "load"), ("phase_b", "load"), ("phase_c", "load")], "actuator",
       "move the propeller of a micro drone, 1S-2S", ["1103", "micro drone motor", "tinywhoop motor"], (7.4,), 5000,
       "Real size: 11 mm, ~5 g. Used with its ESC (usually on the flight controller).", pico_ma=8000),
    _s("propeller_5045", "5045 three-blade propeller", (4.2, 0.4, 4.2), "#e04a1f",
       [("axis", "passive")], "actuator", "give thrust to the motor of a 5-inch drone",
       ["propeller", "5045", "prop", "drone propeller", "drone prop"],
       desc="127 mm in diameter and 4.5 inches of pitch. Two spin one way and two the other (CW and CCW): "
            "fitted backwards they do not push upwards. Tightened with a self-locking nut."),
    _s("propeller_plane", "RC plane propeller 9×6", (5.5, 0.3, 0.8), "#222222",
       [("axis", "passive")], "actuator", "pull a fixed-wing RC plane", ["plane propeller", "airplane propeller", "9x6"],
       desc="Two blades, 229 mm in diameter. Mounted with an adapter on the motor shaft."),
    _s("esc_4in1_45a", "4-in-1 ESC (45 A)", (3.6, 0.5, 3.6), "#2f4f4f",
       [("vbat", "vcc", VBAT), ("gnd", "gnd"), ("signal_m1", "signal"), ("signal_m2", "signal"),
        ("signal_m3", "signal"), ("signal_m4", "signal"), ("current_ma", "output_analog")], "module",
       "regulate the speed of a drone's four motors from the flight controller",
       ["esc", "motor controller", "4 in 1 esc", "bldc controller", "speed controller"], (14.8,), 100,
       "Four ESCs on a 30.5×30.5 mm board. BLHeli_S or BLHeli_32 firmware, DShot protocol. "
       "1000 µF capacitor next to the battery input to smooth the spikes.", pico_ma=180000),
    _s("esc_30a", "30 A ESC (one motor)", (3.0, 0.9, 1.4), "#2f4f4f",
       [("vbat", "vcc", VBAT), ("gnd", "gnd"), ("signal", "signal"), ("phase_a", "load"), ("phase_b", "load"),
        ("phase_c", "load"), ("bec_5v", "passive")], "module",
       "regulate a brushless motor of a plane, helicopter or multirotor",
       ["esc 30a", "30a motor controller", "brushless motor regulator"], (11.1,), 50,
       "PWM signal from 1000 to 2000 µs; it must be armed (calibrated) the first time. Remove the propellers before testing."),

    # ---------- brain and radio ----------
    _s("flight_controller_f4", "F4 flight controller (30.5×30.5 mm)", (3.6, 0.5, 3.6), "#1c3a5e",
       [("vbat", "vcc", VBAT), ("gnd", "gnd"), ("5v", "passive"), ("m1", "signal"), ("m2", "signal"),
        ("m3", "signal"), ("m4", "signal"), ("rx", "input_digital"), ("tx", "output_digital"), ("sda", "sda"), ("scl", "scl")],
       "board", "the brain of the drone: reads gyroscope and radio and commands the motors (Betaflight, INAV, ArduPilot)",
       ["flight controller", "fc", "betaflight", "f405", "f4"], (5.0,), 150,
       "MPU6000 or ICM42688 gyroscope, barometer and OSD. Mounting holes at 30.5 mm with rubber dampers. "
       "Configured over USB with Betaflight Configurator."),
    _s("receiver_elrs", "ExpressLRS 2.4 GHz receiver", (1.2, 0.2, 1.8), "#333333",
       [("vcc", "vcc", V5), ("gnd", "gnd"), ("tx", "output_digital"), ("rx", "input_digital")], "communication",
       "receive the radio controller's commands at long range with low latency",
       ["elrs", "receiver", "radio receiver", "expresslrs", "rx radio", "crossfire"], (5.0,), 100,
       "Over 20 km in range tests, 250-1000 Hz. The controller needs the ExpressLRS module."),
    _s("gps_m8n", "M8N GPS with compass", (2.6, 0.9, 2.6), "#1f1f1f",
       [("vcc", "vcc", V5), ("gnd", "gnd"), ("tx", "output_digital"), ("rx", "input_digital"), ("scl", "scl"), ("sda", "sda")],
       "sensor", "know where the drone is: return home by itself, hold position",
       ["gps", "drone gps", "m8n", "neo-m8n", "gps compass", "gps with compass"], (5.0,), 60,
       "Keep it away from motors and power wires, arrow pointing forward. Needs open sky."),
    _s("camera_fpv", "Analog FPV camera", (1.9, 1.9, 1.5), "#111111",
       [("vcc", "vcc", {"range_of": (5.0, 20.0)}), ("gnd", "gnd"), ("video", "output_analog")], "sensor",
       "see from the drone in real time through the goggles", ["fpv camera", "fpv cam", "fpv", "caddx", "runcam"],
       (5.0, 12.0), 150, "19×19 mm camera with a 2.1 mm lens, PAL or NTSC analog video."),
    _s("vtx_5g8", "5.8 GHz VTX video transmitter", (2.6, 0.5, 2.6), "#6b4c9a",
       [("vbat", "vcc", {"range_of": (7.0, 25.2)}), ("gnd", "gnd"), ("video", "input_digital"),
        ("5v", "passive")], "communication", "send the camera video to the goggles",
       ["vtx", "video transmitter", "fpv transmitter", "5.8ghz"], (14.8,), 400,
       "25-800 mW depending on your country's rules. Fit an antenna before powering it: without one it breaks."),
    _s("pdb_bec", "Power distribution board with BEC", (3.6, 0.3, 3.6), "#b03a2e",
       [("vbat", "vcc", VBAT), ("gnd", "gnd"), ("5v", "passive"), ("12v", "passive")], "module",
       "share the battery among the ESCs and provide 5 V and 12 V for the electronics",
       ["pdb", "power distribution board", "bec", "power distributor"], (14.8,), 20,
       "Its copper tracks carry tens of amps. Thick, clean solder joints."),
    _s("battery_lipo_4s", "4S LiPo battery 1500 mAh (14.8 V)", (5.2, 2.8, 2.0), "#c0392b",
       [("positive", "vcc"), ("negative", "gnd"), ("balance", "passive")], "basic",
       "power an RC drone or plane", ["lipo", "lipo battery", "lipo pack", "4s", "drone battery", "flight battery"],
       (14.8,), 0, "3.7 V per cell: 4.2 V full, never below 3.3 V. Charge ONLY with a LiPo charger "
       "and inside a fireproof bag. If it swells, discard it. XT60 connector.", pico_ma=90000),
    _s("balance_charger", "LiPo balance charger", (4.0, 1.6, 3.0), "#222222",
       [("input", "vcc", {"range_of": (11.0, 18.0)}), ("gnd", "gnd"), ("battery", "passive"), ("balance", "passive")],
       "module", "charge a LiPo cell by cell without overcharging", ["lipo charger", "balance charger", "imax b6", "cell balancer"],
       (12.0,), 3000, '"Balance charge" mode, current ≤ 1C (1.5 A for 1500 mAh). Never unattended.'),

    # ---------- estructuras ----------
    _s("chassis_quad_5", "5-inch quadcopter frame", (10.0, 1.2, 10.0), "#101010",
       [("motor1", "passive"), ("motor2", "passive"), ("motor3", "passive"), ("motor4", "passive")], "basic",
       "carbon fibre structure that holds motors, flight controller and battery",
       ["chassis", "frame", "drone frame", "drone chassis", "quad frame", "quadcopter"],
       desc="4 mm carbon arms, 220 mm motor to motor (5-inch type). M3 screws."),
    _s("plane_fixed_wing", "Fixed-wing RC plane (foam kit)", (12.0, 2.5, 9.0), "#f2f2f2",
       [("motor", "passive"), ("servo_aileron", "passive"), ("servo_rudder", "passive"), ("servo_elevator", "passive")],
       "basic", "fly by gliding with a front motor: longer flights than a drone",
       ["plane", "rc plane", "airplane", "fixed wing", "aeroplane", "glider"],
       desc="1 m wingspan, 2212 motor with a 9×6 propeller, 30 A ESC, four SG90 servos for ailerons, "
            "rudder and elevator. Hand-launched into the wind."),
    _s("helicopter_rc", "450 RC helicopter (rotor and tail)", (10.0, 4.0, 3.0), "#1f77b4",
       [("motor_main", "passive"), ("motor_tail", "passive"), ("servo_cyclic1", "passive"),
        ("servo_cyclic2", "passive"), ("servo_cyclic3", "passive"), ("gyro_tail", "passive")], "basic",
       "helicopter with swashplate and tail rotor, harder to fly than a drone",
       ["helicopter", "heli", "rc helicopter", "rc heli", "450", "rotor"],
       desc="700 mm main rotor, swashplate with three servos (CCPM), tail with its own motor and gyroscope. "
            "Always start with a simulator before taking off."),
)
