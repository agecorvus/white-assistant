// Extended catalogue: drones, planes and helicopters.

import * as THREE from "../../../vendor/three.module.min.js";
import {
  THICKNESS_PCB as G, M, box, boxRound, chipSMD, cylinder, electrolytic, mat,
} from "../util3d.js";
import {
  METAL,
} from "./shapes.js";

export function flight({ seal, baseModule }) {
  function motorBrushless(g, r, h) {
    const black = mat(0x2a2a2e, { roughness: 0.4, metal: 0.6 });
    g.add(cylinder(r, h, black, 0, 0, 0, 40));
    g.add(cylinder(r * 0.35, 0.5, METAL(), 0, h, 0, 24)); // shaft
    g.add(cylinder(r * 1.02, 0.08, mat(0xc0392b, { roughness: 0.3, metal: 0.7 }), 0, h * 0.7, 0, 40)); // red ring
    for (let k = 0; k < 3; k++) g.add(cylinder(0.05, 0.9, mat([0xd62828, 0x2a7fd6, 0xe8c020][k]), -0.3 + k * 0.3, -0.9, r * 0.6, 8));
    return h;
  }

  return {
    // ---------- drones, planes and helicopters ----------
    // Each part goes in its own named subgroup (for the exploded view).
    motor_brushless_2207: (m, g) => motorBrushless(g, 1.5, 1.6),
    motor_brushless_1103: (m, g) => motorBrushless(g, 0.8, 0.9),
    propeller_5045(m, g) {
      const black = mat(0xe04a1f, { roughness: 0.4 });
      const hel = new THREE.Group(); hel.name = "blades";
      for (let k = 0; k < 3; k++) {
        const blade = box(2.0, 0.06, 0.55, black, 1.1, 0.12, 0);
        blade.rotation.x = 0.35; // step
        const arm = new THREE.Group(); arm.add(blade); arm.rotation.y = (k * Math.PI * 2) / 3; hel.add(arm);
      }
      g.add(hel);
      g.add(cylinder(0.35, 0.3, METAL(), 0, 0, 0, 24));
      return 0.4;
    },
    propeller_plane(m, g) {
      const black = mat(0x222222, { roughness: 0.5 });
      for (const s of [-1, 1]) { const p = box(2.6, 0.05, 0.5, black, s * 1.45, 0.1, 0); p.rotation.x = 0.3 * s; g.add(p); }
      g.add(cylinder(0.35, 0.3, METAL(), 0, 0, 0, 24));
      return 0.3;
    },
    esc_4in1_45a(m, g) {
      const height = baseModule(m, g, { color: "#2f4f4f", holes: [-1, 1].flatMap((sx) => [-1, 1].map((sz) => ({ x: sx * 1.52, z: sz * 1.52, r: 0.16 }))) });
      for (const [x, z] of [[-0.8, -0.8], [0.8, -0.8], [-0.8, 0.8], [0.8, 0.8]]) chipSMD(g, 0.7, 0.7, x, z, G, { height: 0.12, legs: false });
      electrolytic(g, 0, 1.5, G, 0.3, 0.7);
      seal(m, g, "4-IN-1 ESC 45A");
      return height;
    },
    esc_30a(m, g) {
      g.add(box(3.0, 0.5, 1.4, mat(0x2f4f4f, { roughness: 0.5 }), 0, 0, 0));
      g.add(box(2.7, 0.35, 1.1, mat(0x1b1b1b), 0, 0.5, 0)); // heat shrink
      seal(m, g, "ESC 30A");
      return 0.9;
    },
    flight_controller_f4(m, g) {
      const height = baseModule(m, g, { color: "#1c3a5e", holes: [-1, 1].flatMap((sx) => [-1, 1].map((sz) => ({ x: sx * 1.52, z: sz * 1.52, r: 0.16 }))) });
      chipSMD(g, 0.9, 0.9, 0, 0, G, { height: 0.12, legs: true, caption: "STM32F405" });
      chipSMD(g, 0.4, 0.4, 0.9, -0.9, G, { height: 0.1, legs: false, caption: "ICM" });
      g.add(box(0.8, 0.3, 0.6, METAL(), -1.2, G, 1.3)); // USB-C
      seal(m, g, "F4 FLIGHT");
      return height;
    },
    receiver_elrs(m, g) {
      const height = baseModule(m, g, { color: "#333333" });
      chipSMD(g, 0.5, 0.5, 0, 0, G, { height: 0.1, legs: false, caption: "ELRS" });
      g.add(cylinder(0.04, 1.3, mat(0xddd), 0.4, G, 0.6, 8)); // antenna
      seal(m, g, "ELRS");
      return height;
    },
    gps_m8n(m, g) {
      g.add(box(2.6, 0.2, 2.6, mat(0x1f1f1f), 0, 0, 0));
      g.add(box(2.2, 0.45, 2.2, mat(0xd9d2c0, { roughness: 0.7 }), 0, 0.2, 0)); // ceramic antenna
      seal(m, g, "GPS M8N");
      return 0.65;
    },
    camera_fpv(m, g) {
      g.add(box(1.9, 1.9, 1.5, mat(0x111111, { roughness: 0.5 }), 0, 0, 0));
      g.add(cylinder(0.55, 0.5, mat(0x0a0a0a, { roughness: 0.2, metal: 0.4 }), 0, 1.9, 0, 32));
      g.add(cylinder(0.3, 0.1, mat(0x203a60, { roughness: 0.05, metal: 0.8 }), 0, 2.4, 0, 24)); // lens
      return 1.0;
    },
    vtx_5g8(m, g) {
      const height = baseModule(m, g, { color: "#6b4c9a" });
      g.add(box(1.6, 0.5, 1.6, METAL(), 0, G, 0)); // shield
      seal(m, g, "VTX 5.8G");
      return height;
    },
    pdb_bec(m, g) {
      const height = baseModule(m, g, { color: "#b03a2e" });
      for (const [x, z] of [[-1.4, -1.4], [1.4, -1.4], [-1.4, 1.4], [1.4, 1.4]]) g.add(cylinder(0.2, 0.1, M.tin(), x, G, z, 16));
      seal(m, g, "PDB 5V/12V");
      return height;
    },
    battery_lipo_4s(m, g) {
      g.add(boxRound(5.2, 2.8, 2.0, 0.15, mat(0xc0392b, { roughness: 0.55 }), 0, 0, 0));
      g.add(box(4.6, 0.04, 1.6, mat(0xf2f2f2), 0, 2.8, 0)); // label
      g.add(box(0.7, 0.5, 0.9, mat(0xe8c020), 2.9, 0.9, 0.5)); // XT60
      g.add(box(0.5, 0.15, 0.3, mat(0xeeeeee), 2.6, 1.9, -0.6)); // balance
      return 2.8;
    },
    balance_charger(m, g) {
      g.add(boxRound(4.0, 1.6, 3.0, 0.1, mat(0x222222, { roughness: 0.6 }), 0, 0, 0));
      g.add(box(1.6, 0.04, 0.8, mat(0x2fae3f), -0.9, 1.6, -0.6)); // screen
      return 1.6;
    },
    chassis_quad_5(m, g) {
      const carbon = mat(0x101010, { roughness: 0.35, metal: 0.3 });
      const frame = new THREE.Group(); frame.name = "chassis";
      frame.add(box(3.2, 0.2, 3.6, carbon, 0, 0, 0));
      for (const s of [[1, 1], [-1, 1], [1, -1], [-1, -1]]) {
        const arm = box(3.9, 0.2, 0.9, carbon, 0, 0, 0);
        arm.position.set(s[0] * 3.0, 0.1, s[1] * 3.0); arm.rotation.y = -s[0] * s[1] * Math.PI / 4; frame.add(arm);
        frame.add(cylinder(0.5, 0.08, METAL(), s[0] * 4.2, 0.2, s[1] * 4.2, 24)); // motor mount
      }
      g.add(frame);
      g.add(box(3.0, 0.5, 2.4, mat(0x1b1b1b), 0, 0.2, 0)); // electronics stack
      return 0.8;
    },
    plane_fixed_wing(m, g) {
      const white_color = mat(0xf2f2f2, { roughness: 0.8 });
      const fus = new THREE.Group(); fus.name = "fuselage";
      fus.add(box(7.0, 0.9, 0.9, white_color, 0, 0.4, 0));
      fus.add(cylinder(0.4, 0.5, mat(0x222222), 3.6, 0.4, 0, 16)); fus.children.at(-1).rotation.z = Math.PI / 2;
      g.add(fus);
      const wing = new THREE.Group(); wing.name = "wing";
      wing.add(box(1.6, 0.1, 9.0, white_color, 0.4, 0.95, 0));
      for (const s of [-1, 1]) wing.add(box(0.35, 0.1, 1.7, mat(0xe04a1f), -0.6, 0.95, s * 3.1)); // ailerons
      g.add(wing);
      const tail = new THREE.Group(); tail.name = "tail";
      tail.add(box(1.0, 0.08, 3.2, white_color, -3.2, 0.95, 0));
      tail.add(box(0.9, 1.1, 0.08, white_color, -3.2, 1.0, 0));
      g.add(tail);
      return 1.0;
    },
    helicopter_rc(m, g) {
      const blue = mat(0x1f77b4, { roughness: 0.4 });
      const cab = new THREE.Group(); cab.name = "fuselage";
      cab.add(boxRound(3.6, 1.8, 1.6, 0.4, blue, 0, 0.3, 0));
      cab.add(box(5.2, 0.35, 0.35, mat(0x111111), -4.2, 1.1, 0)); // tail boom
      g.add(cab);
      const rotor = new THREE.Group(); rotor.name = "rotor";
      rotor.add(cylinder(0.15, 0.9, METAL(), 0, 2.1, 0, 16));
      rotor.add(box(9.0, 0.06, 0.4, mat(0x111111), 0, 3.0, 0));
      g.add(rotor);
      const tail = new THREE.Group(); tail.name = "tail rotor";
      tail.add(box(0.08, 1.4, 0.2, mat(0x111111), -6.8, 0.5, 0.3));
      g.add(tail);
      for (const x of [-1.2, 1.2]) g.add(box(0.08, 0.5, 1.6, METAL(), x, 0, 0)); // skids
      return 1.0;
    },
  };
}
