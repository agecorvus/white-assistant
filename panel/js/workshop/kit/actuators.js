// Extended catalogue: motors, servos, relays and drivers.

import * as THREE from "../../../vendor/three.module.min.js";
import {
  THICKNESS_PCB as G, M, STEP, box, boxRound, chipDIP, chipSMD, cylinder, cylinderX, electrolytic, mat, annotate, smd, texture,
} from "../util3d.js";
import {
  METAL, relayBlue, terminal_block,
} from "./shapes.js";

export function actuators({ seal, small, baseModule }) {
  function several_relays(model, g, n) {
    const height = baseModule(model, g);
    const [w, , d] = model.size;
    const step = (w - 0.6) / n;
    for (let k = 0; k < n; k++) {
      const x = -w / 2 + 0.3 + step * (k + 0.5);
      relayBlue(g, x, -0.35);
      terminal_block(g, x, -d / 2 + 0.45, 3);
      smd(g, x, d / 2 - 0.75, G, { kind: "led", color: 0xff3030 });
      chipSMD(g, 0.35, 0.25, x + 0.45, d / 2 - 0.75, G, { legs: false });
    }
    seal(model, g, "");
    return height;
  }

  function servoBig(model, g) {
    // Like the SG90 but black and bigger (MG996R).
    const black = mat(0x18181b, { roughness: 0.45 });
    g.add(boxRound(4.0, 2.6, 2.0, 0.1, black, 0, 0, -0.8));
    g.add(boxRound(5.4, 0.3, 2.0, 0.15, black, 0, 2.6, -0.8));
    for (const x of [-2.35, 2.35]) for (const z of [-1.3, -0.3]) g.add(cylinder(0.15, 0.32, M.hole(), x, 2.595, z, 12));
    g.add(boxRound(4.0, 0.8, 2.0, 0.1, black, 0, 2.9, -0.8));
    g.add(cylinder(0.9, 0.35, black, 1.0, 3.7, -0.8, 32));
    g.add(cylinder(0.3, 0.3, METAL(), 1.0, 4.05, -0.8, 24));
    const arm = new THREE.Group();
    arm.add(cylinder(0.5, 0.18, METAL(), 0, 0, 0, 24));
    arm.add(box(3.0, 0.18, 0.45, METAL(), 1.3, 0, 0));
    arm.position.set(1.0, 4.35, -0.8);
    arm.rotation.y = 0.4;
    g.add(arm);
    const tex = texture("mg996r", 4.0, 2.6, (c, aX, aY, u) => {
      c.fillStyle = "#e8ecef"; c.fillRect(aX(-1.6), aY(-0.55), u * 3.2, u * 1.1);
      annotate(c, "TowerPro", aX(0), aY(-0.25), u * 0.3, { color: "#1b4fa8", weight: 800 });
      annotate(c, "MG996R  Metal Gear", aX(0), aY(0.25), u * 0.26, { color: "#222", weight: 700 });
    }, 120);
    const side = new THREE.Mesh(new THREE.PlaneGeometry(4.0, 2.6), new THREE.MeshStandardMaterial({ map: tex, transparent: true }));
    side.position.set(0, 1.3, 0.201);
    g.add(side);
    const colors = { signal: 0xff8c1a, vcc: 0xd62828, gnd: 0x6b3a1a };
    for (const p of model.pins) {
      const curve = new THREE.CatmullRomCurve3([new THREE.Vector3(-1.6 + p.x * 0.3, 0.4, 0.2),
        new THREE.Vector3(-1.0 + p.x, 0.15, 0.6), new THREE.Vector3(p.x, 0.15, p.z - 0.2)]);
      g.add(new THREE.Mesh(new THREE.TubeGeometry(curve, 12, 0.04, 6), mat(colors[p.name] ?? 0x888888, { roughness: 0.6 })));
    }
    const xs = model.pins.map((p) => p.x);
    g.add(box(Math.max(...xs) - Math.min(...xs) + STEP * 1.1, 0.28, 0.3, M.plasticBlack(), (Math.max(...xs) + Math.min(...xs)) / 2, 0, model.pins[0].z));
    return 0.29;
  }

  return {
    // ---------- actuators ----------
    servo_mg996r: (model, g) => servoBig(model, g),
    stepper_28byj48(model, g) {
      const height = baseModule(model, g, { color: "#1f8f3f" });
      chipDIP(g, 16, 0.1, -0.6, G, { caption: "ULN2003APG" });
      for (let k = 0; k < 4; k++) smd(g, -1.2 + k * 0.32, 0.4, G, { kind: "led", color: 0xff3030 });
      g.add(box(1.5, 0.6, 0.55, mat(0xf2f2f0), 1.0, G, 0.55));
      seal(model, g, "ULN2003", "#1f8f3f");
      // The motor, next to it (joined by its five-wire cable).
      g.add(cylinder(1.4, 1.9, METAL(), -3.3, 0, -0.4, 48));
      g.add(cylinder(0.45, 0.3, METAL(), -3.3, 1.9, -0.8, 24));
      g.add(cylinder(0.15, 0.5, mat(0xd9b65a, { metal: 0.9, roughness: 0.3 }), -3.3, 2.2, -0.8, 12));
      g.add(box(3.6, 0.15, 0.9, METAL(), -3.3, 1.75, -0.4));
      g.add(box(1.2, 0.6, 0.6, mat(0x1d5bbf), -3.3, 0.2, 1.1));
      return height;
    },
    l298n(model, g) {
      const height = baseModule(model, g, { holes: [-1, 1].flatMap((sx) => [-1, 1].map((sz) => ({ x: sx * (model.size[0] / 2 - 0.3), z: sz * (model.size[2] / 2 - 0.3), r: 0.15 }))) });
      const [w, , d] = model.size;
      // Black heatsink with fins.
      g.add(box(2.3, 0.3, 1.6, mat(0x151517, { roughness: 0.5, metal: 0.4 }), 0, G, -0.7));
      for (let k = 0; k < 9; k++) g.add(box(0.12, 2.0, 1.6, mat(0x151517, { roughness: 0.5, metal: 0.4 }), -1.08 + k * 0.27, G + 0.3, -0.7));
      g.add(box(1.6, 1.1, 0.25, mat(0x111111), 0, G + 0.2, 0.2));
      terminal_block(g, -w / 2 + 0.5, -0.6, 2, { turn: true });
      terminal_block(g, w / 2 - 0.5, -0.6, 2, { turn: true });
      terminal_block(g, -0.6, d / 2 - 1.1, 3);
      electrolytic(g, 1.3, 0.6, G, 0.35, 0.8);
      electrolytic(g, -1.3, 0.6, G, 0.35, 0.8);
      chipSMD(g, 0.55, 0.35, 1.25, 1.3, G, { height: 0.16, legs: false, caption: "78M05" });
      seal(model, g, "");
      return height;
    },
    tb6612: small("TB6612FNG", 0.45),
    a4988(model, g) {
      const height = baseModule(model, g, { holes: [] });
      chipSMD(g, 0.5, 0.5, 0, -0.1, G, { caption: "A4988" });
      g.add(box(0.9, 0.55, 0.9, mat(0x9aa2aa, { metal: 0.8, roughness: 0.4 }), 0, G + 0.08, -0.1));
      for (let k = 0; k < 6; k++) g.add(box(0.08, 0.35, 0.9, mat(0x9aa2aa, { metal: 0.8, roughness: 0.4 }), -0.4 + k * 0.16, G + 0.63, -0.1));
      g.add(cylinder(0.14, 0.12, mat(0xd9dde2, { metal: 0.8, roughness: 0.3 }), 0.55, G, 0.45, 14));
      seal(model, g, "");
      return height;
    },
    mosfet_irf520(model, g) {
      const height = baseModule(model, g);
      const [w] = model.size;
      g.add(box(0.9, 0.85, 0.4, mat(0x1b1b1d), 0.6, G, -0.4));
      g.add(box(0.9, 0.55, 0.1, M.aluminium(), 0.6, G + 0.85, -0.55));
      terminal_block(g, -w / 2 + 0.55, -0.2, 2, { turn: true });
      terminal_block(g, w / 2 - 0.3, -0.2, 2, { turn: true });
      seal(model, g, "IRF520");
      return height;
    },
    relay_2: (model, g) => several_relays(model, g, 2),
    relay_4: (model, g) => several_relays(model, g, 4),
    vibrator(model, g) {
      const height = baseModule(model, g, { color: "#111111" });
      g.add(cylinder(0.5, 0.28, METAL(), 0, G, -0.15, 32));
      seal(model, g, "", "#111111");
      return height;
    },
    laser_ky008(model, g) {
      const height = baseModule(model, g, { color: "#111111" });
      g.add(cylinderX(0.3, 1.0, mat(0xd4af37, { metal: 0.9, roughness: 0.3 }), -0.2, G + 0.35, -0.2));
      g.add(cylinderX(0.08, 0.02, mat(0xff2020, { emissive: 0xff2020, emissiveIntensity: 0.6 }), -0.71, G + 0.35, -0.2));
      seal(model, g, "", "#111111");
      return height;
    },
    buzzer_passive(model, g) {
      const height = baseModule(model, g, { color: "#111111" });
      g.add(cylinder(0.5, 0.6, mat(0x141416, { roughness: 0.5 }), 0, G, -0.15, 36));
      g.add(cylinder(0.08, 0.02, M.hole(), 0, G + 0.6, -0.15, 14));
      seal(model, g, "", "#111111");
      return height;
    },
  };
}
