// Extended catalogue: loose components and small modules.

import * as THREE from "../../../vendor/three.module.min.js";
import {
  M, box, boxRound, decal, chipDIP, cylinder, cylinderX, electrolytic, mat, leg, annotate, texture,
} from "../util3d.js";
import {
  METAL, ringsRes, axial, to92,
} from "./shapes.js";

export function components() {
  return {
    // ---------- loose components ----------
    resistor_10k: (m, g) => axial(m, g, { color: m.color || 0xd8c49a, rings: ringsRes(10000) }),
    resistor_1k: (m, g) => axial(m, g, { color: m.color || 0xd8c49a, rings: ringsRes(1000) }),
    resistor_4k7: (m, g) => axial(m, g, { color: m.color || 0xd8c49a, rings: ringsRes(4700) }),
    diode_1n4007: (m, g) => axial(m, g, { color: 0x151515, radio: 0.11, length: 0.55, rings: [[0.2, 0xb9bdc2, 0.07]] }),
    transistor_npn: (m, g) => to92(m, g, "2N2222"),
    lm35: (m, g) => to92(m, g, "LM35DZ"),
    capacitor_100uf(model, g) {
      const [a, b] = model.pins;
      electrolytic(g, 0, -0.05, 0.25, 0.28, 0.75);
      leg(g, -0.1, 0.25, -0.05, a.x, 0, a.z);
      leg(g, 0.1, 0.25, -0.05, b.x, 0, b.z);
      return 0.03;
    },
    capacitor_100nf(model, g) {
      const disk = new THREE.Mesh(new THREE.CylinderGeometry(0.22, 0.22, 0.09, 28), mat(0xd9a23a, { roughness: 0.45 }));
      disk.rotation.x = Math.PI / 2;
      disk.position.set(0, 0.5, 0);
      g.add(disk);
      const tex = texture("c104", 0.4, 0.4, (c, aX, aY, u) => annotate(c, "104", aX(0), aY(0), u * 0.16, { color: "#5a3a10", weight: 700 }), 300);
      const face = new THREE.Mesh(new THREE.PlaneGeometry(0.4, 0.4), new THREE.MeshStandardMaterial({ map: tex, transparent: true }));
      face.position.set(0, 0.5, 0.046);
      g.add(face);
      for (const p of model.pins) leg(g, p.x * 0.5, 0.3, 0, p.x, 0, p.z);
      return 0.03;
    },
    led_rgb(model, g) {
      const diffuse = new THREE.MeshPhysicalMaterial({ color: 0xf4f6f8, roughness: 0.5, transmission: 0.2, transparent: true, opacity: 0.9 });
      g.add(cylinder(0.29, 0.07, diffuse, 0, 0.32, 0, 32));
      g.add(cylinder(0.25, 0.38, diffuse, 0, 0.39, 0, 32));
      const dome = new THREE.Mesh(new THREE.SphereGeometry(0.25, 32, 16, 0, Math.PI * 2, 0, Math.PI / 2), diffuse);
      dome.position.y = 0.77;
      g.add(dome);
      model.pins.forEach((p, i) => leg(g, (i - 1.5) * 0.09, 0.32, 0, p.x, 0, p.z));
      return 0.03;
    },
    mosfet_irlz44n(model, g) {
      g.add(box(0.9, 0.85, 0.42, mat(0x1b1b1d, { roughness: 0.6 }), 0, 0.35, 0));
      g.add(box(0.9, 0.55, 0.12, M.aluminium(), 0, 1.2, -0.15));
      g.add(cylinderX(0.13, 0.13, M.hole(), 0, 1.5, -0.15));
      const tex = texture("irlz44n", 0.9, 0.85, (c, aX, aY, u) => {
        c.fillStyle = "#1b1b1d"; c.fillRect(0, 0, 1000, 1000);
        annotate(c, "IRLZ44N", aX(0), aY(-0.1), u * 0.15, { color: "#d0d0d0", weight: 700 });
      }, 250);
      const face = new THREE.Mesh(new THREE.PlaneGeometry(0.9, 0.85), new THREE.MeshStandardMaterial({ map: tex }));
      face.position.set(0, 0.775, 0.211);
      g.add(face);
      model.pins.forEach((p, i) => leg(g, (i - 1) * 0.25, 0.35, 0, p.x, 0, p.z, 0.03));
      return 0.03;
    },
    optocoupler(model, g) {
      chipDIP(g, 4, 0, 0, 0.12, { caption: "PC817", width: 0.65 });
      for (const p of model.pins) leg(g, p.x, 0.12, 0, p.x, 0, p.z);
      return 0.03;
    },
    toggle_switch(model, g) {
      g.add(box(0.86, 0.36, 0.38, M.plasticBlack(), 0, 0.12, 0));
      g.add(box(0.86, 0.02, 0.38, METAL(), 0, 0.48, 0));
      g.add(box(0.16, 0.3, 0.16, M.plasticBlack(), -0.12, 0.5, 0));
      for (const p of model.pins) leg(g, p.x * 0.8, 0.12, 0, p.x, 0, p.z);
      return 0.03;
    },
    speaker(model, g) {
      g.add(cylinder(1.4, 0.18, METAL(), 0, 0.02, -0.2, 48));
      const cono = new THREE.Mesh(new THREE.ConeGeometry(1.25, 0.35, 48, 1, true), mat(0x16171a, { roughness: 0.8, side: THREE.DoubleSide }));
      cono.rotation.x = Math.PI;
      cono.position.set(0, 0.36, -0.2);
      g.add(cono);
      g.add(cylinder(0.35, 0.08, mat(0x16171a, { roughness: 0.4 }), 0, 0.2, -0.2, 32));
      for (const p of model.pins) leg(g, p.x * 2, 0.1, 1.0, p.x, 0, p.z, 0.025);
      return 0.03;
    },
    water_pump(model, g) {
      g.add(cylinder(1.1, 2.2, mat(0x18181a, { roughness: 0.5 }), 0, 0, -0.3, 40));
      g.add(cylinderX(0.3, 0.9, mat(0x18181a, { roughness: 0.5 }), 1.3, 1.6, -0.3));
      g.add(cylinder(0.3, 0.4, mat(0x18181a), -0.3, 2.2, -0.3, 24));
      for (const p of model.pins) {
        const curve = new THREE.CatmullRomCurve3([new THREE.Vector3(p.x * 0.5, 1.0, 0.75), new THREE.Vector3(p.x, 0.4, p.z + 0.3), new THREE.Vector3(p.x, 0.05, p.z)]);
        g.add(new THREE.Mesh(new THREE.TubeGeometry(curve, 10, 0.035, 6), mat(p.name === "a" ? 0xd62828 : 0x222222)));
      }
      return 0.05;
    },
    battery_holder_4aa(model, g) {
      const [w, , d] = model.size;
      g.add(boxRound(w, 0.25, d, 0.06, M.plasticBlack(), 0, 0, 0));
      for (let k = 0; k < 4; k++) {
        const z = -d / 2 + 0.35 + k * ((d - 0.7) / 3);
        g.add(cylinderX(0.28, 5.0, mat(k % 2 ? 0x2f2f33 : 0xd4af37, { roughness: 0.35, metal: 0.6 }), 0, 0.55, z));
        g.add(cylinderX(0.1, 0.1, M.tin(), k % 2 ? -2.55 : 2.55, 0.55, z, 12));
      }
      return 0.05;
    },
    keypad_4x4(model, g) {
      // Black 16-key membrane behind, with its flat ribbon to the pins.
      g.add(box(6.9, 0.08, 7.6, M.plasticBlack(), 0, 0.02, -4.5));
      const tex = texture("keyboard4x4", 6.9, 7.6, (c, aX, aY, u) => {
        c.fillStyle = "#1a1a1d"; c.fillRect(0, 0, 4000, 4000);
        const keycaps = ["1", "2", "3", "A", "4", "5", "6", "B", "7", "8", "9", "C", "*", "0", "#", "D"];
        keycaps.forEach((t, i) => {
          const x = -2.4 + (i % 4) * 1.6, z = -2.6 + Math.floor(i / 4) * 1.7;
          c.fillStyle = i % 4 === 3 ? "#c0392b" : "#2b5fbf";
          c.fillRect(aX(x - 0.6), aY(z - 0.6), u * 1.2, u * 1.2);
          annotate(c, t, aX(x), aY(z), u * 0.6, { weight: 800 });
        });
      }, 60);
      g.add(decal(tex, 6.9, 7.6, 0.1, 0, -4.5));
      g.add(box(1.9, 0.02, 0.8, mat(0xd9d4c0, { roughness: 0.6 }), 0, 0.02, -0.4));
      g.add(box(2.2, 0.25, 0.3, M.plasticBlack(), 0, 0, 0));
      return 0.26;
    },
  };
}
