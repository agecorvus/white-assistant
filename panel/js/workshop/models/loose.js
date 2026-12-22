// Parts with their own builder: LED, resistor, temperature sensor, servo and breadboard.
import * as THREE from "../../../vendor/three.module.min.js";
import { M, STEP, box, boxRound, decal, cylinder, mat, leg, annotate, texture } from "../util3d.js";

// =====================================================================
// Loose components
// =====================================================================

export function led(model) {
  const g = new THREE.Group();
  const color = new THREE.Color(model.color || "#ff3b3b");
  const glassLed = new THREE.MeshPhysicalMaterial({ color, emissive: color, emissiveIntensity: 0.25, roughness: 0.15,
    transmission: 0.35, transparent: true, opacity: 0.88, thickness: 0.3 });
  // Legs: the anode (+) is the long, bent one; the cathode is straight.
  leg(g, 0.13, 0.0, 0, 0.13, 0.3, 0);
  leg(g, -0.13, 0.0, 0, -0.13, 0.3, 0);
  g.add(cylinder(0.29, 0.07, glassLed, 0, 0.3, 0, 32));
  g.add(cylinder(0.25, 0.38, glassLed, 0, 0.37, 0, 32));
  const dome = new THREE.Mesh(new THREE.SphereGeometry(0.25, 32, 16, 0, Math.PI * 2, 0, Math.PI / 2), glassLed);
  dome.position.y = 0.75;
  g.add(dome);
  // Anvil and post inside (seen through the plastic).
  g.add(box(0.09, 0.22, 0.05, mat(0x7a7a7a, { metal: 0.8, roughness: 0.3 }), -0.07, 0.33, 0));
  g.add(box(0.05, 0.28, 0.05, mat(0x7a7a7a, { metal: 0.8, roughness: 0.3 }), 0.08, 0.33, 0));
  g.userData.light = glassLed;
  return { group: g, elevation: () => 0.04 };
}

export function resistor(model) {
  const g = new THREE.Group();
  // Bone-shaped body (lathed) and 220 Ω bands: red, red, brown and gold.
  const profile = [[0, -0.33], [0.1, -0.33], [0.115, -0.28], [0.1, -0.2], [0.095, 0], [0.1, 0.2], [0.115, 0.28], [0.1, 0.33], [0, 0.33]]
    .map(([r, y]) => new THREE.Vector2(r, y));
  const body = new THREE.Mesh(new THREE.LatheGeometry(profile, 24), mat(model.color || "#d8b47a", { roughness: 0.55 }));
  body.rotation.z = Math.PI / 2;
  body.position.y = 0.16;
  g.add(body);
  for (const [x, c] of [[-0.22, 0xcc2222], [-0.1, 0xcc2222], [0.02, 0x6b3a1a], [0.22, 0xd4af37]]) {
    const band = new THREE.Mesh(new THREE.CylinderGeometry(0.106, 0.106, 0.05, 24), mat(c, { roughness: c === 0xd4af37 ? 0.3 : 0.5, metal: c === 0xd4af37 ? 0.7 : 0 }));
    band.rotation.z = Math.PI / 2;
    band.position.set(x, 0.16, 0);
    g.add(band);
  }
  leg(g, -0.33, 0.16, 0, -0.6, 0.16, 0);
  leg(g, 0.33, 0.16, 0, 0.6, 0.16, 0);
  leg(g, -0.6, 0.16, 0, -0.6, 0.0, 0);
  leg(g, 0.6, 0.16, 0, 0.6, 0.0, 0);
  return { group: g, elevation: () => 0.03 };
}

export function tmp36(model) {
  const g = new THREE.Group();
  // TO-92 package: black half-moon with the flat face forwards and its label.
  const body = new THREE.Mesh(new THREE.CylinderGeometry(0.24, 0.24, 0.48, 24, 1, false, Math.PI / 2, Math.PI), mat(0x1e1e20, { roughness: 0.6 }));
  body.position.y = 0.6;
  g.add(body);
  const tex = texture("to92:TMP36", 0.48, 0.48, (c, aX, aY, u) => {
    c.fillStyle = "#1e1e20"; c.fillRect(0, 0, 1000, 1000);
    annotate(c, "TMP", aX(0), aY(-0.1), u * 0.13, { color: "#cfcfcf", weight: 600 });
    annotate(c, "36GZ", aX(0), aY(0.08), u * 0.11, { color: "#bdbdbd", weight: 500 });
  }, 300);
  const face = new THREE.Mesh(new THREE.PlaneGeometry(0.48, 0.48), new THREE.MeshStandardMaterial({ map: tex, roughness: 0.6 }));
  face.position.set(0, 0.6, 0.001);
  g.add(face);
  for (const p of model.pins) leg(g, p.x * 0.6, 0.36, 0, p.x, 0.0, p.z || 0);
  return { group: g, elevation: () => 0.03 };
}

export function servo(model) {
  const g = new THREE.Group();
  const blue = mat(model.color || "#2f6fd6", { roughness: 0.45, transparent: true, opacity: 0.93 });
  g.add(boxRound(2.3, 1.55, 1.2, 0.08, blue, 0, 0, 0));
  g.add(boxRound(3.2, 0.25, 1.2, 0.12, blue, 0, 1.55, 0));          // mounting lugs
  for (const x of [-1.38, 1.38]) g.add(cylinder(0.1, 0.27, M.hole(), x, 1.545, 0, 12));
  g.add(boxRound(2.3, 0.42, 1.2, 0.08, blue, 0, 1.8, 0));
  g.add(cylinder(0.58, 0.32, blue, 0.55, 2.2, 0, 32));                   // gear tower
  g.add(cylinder(0.3, 0.1, blue, -0.15, 2.2, 0, 24));
  g.add(cylinder(0.2, 0.22, M.white_color(), 0.55, 2.5, 0, 24));             // shaft
  const arm = new THREE.Group();                                       // white horn
  arm.add(cylinder(0.3, 0.12, M.white_color(), 0, 0, 0, 24));
  arm.add(box(1.7, 0.12, 0.3, M.white_color(), 0.75, 0, 0));
  arm.add(cylinder(0.15, 0.12, M.white_color(), 1.6, 0, 0, 20));
  for (let k = 0; k < 5; k++) arm.add(cylinder(0.035, 0.125, M.hole(), 0.5 + k * 0.25, 0.001, 0, 8));
  arm.position.set(0.55, 2.72, 0);
  arm.rotation.y = 0.5;
  g.add(arm);
  const tex = texture("sg90", 2.3, 1.55, (c, aX, aY, u) => {
    c.fillStyle = "#e8ecef"; c.fillRect(aX(-0.9), aY(-0.35), u * 1.8, u * 0.7);
    annotate(c, "TowerPro", aX(0), aY(-0.16), u * 0.17, { color: "#1b4fa8", weight: 800 });
    annotate(c, "SG90  9g", aX(0), aY(0.14), u * 0.2, { color: "#222", weight: 700 });
  }, 160);
  const labelSide = new THREE.Mesh(new THREE.PlaneGeometry(2.3, 1.55), new THREE.MeshStandardMaterial({ map: tex, transparent: true }));
  labelSide.position.set(0, 0.78, 0.601);
  g.add(labelSide);
  // 3-wire cable (brown, red, orange) to the female header.
  const colors = { signal: 0xff8c1a, vcc: 0xd62828, gnd: 0x6b3a1a };
  for (const p of model.pins) {
    const curve = new THREE.CatmullRomCurve3([new THREE.Vector3(-0.8 + p.x * 0.3, 0.25, 0.6),
      new THREE.Vector3(-0.6 + p.x, 0.12, 0.75), new THREE.Vector3(p.x, 0.15, p.z - 0.2)]);
    g.add(new THREE.Mesh(new THREE.TubeGeometry(curve, 12, 0.035, 6), mat(colors[p.name] ?? 0x888888, { roughness: 0.6 })));
  }
  const xs = model.pins.map((p) => p.x);
  g.add(box(Math.max(...xs) - Math.min(...xs) + STEP * 1.1, 0.28, 0.3, M.plasticBlack(), (Math.max(...xs) + Math.min(...xs)) / 2, 0, model.pins[0].z));
  for (const p of model.pins) g.add(box(0.09, 0.01, 0.09, M.hole(), p.x, 0.281, p.z));
  return { group: g, elevation: () => 0.29 };
}

export function protoboard(model) {
  const [w, h, d] = model.size;
  const g = new THREE.Group();
  g.add(boxRound(w, h, d, 0.12, mat(0xf1f1ee, { roughness: 0.85 }), 0, 0, 0));
  g.add(box(w - 0.3, 0.02, 0.2, mat(0xd9d9d4, { roughness: 0.9 }), 0, h - 0.015, 0)); // central channel
  const tex = texture("protoboard", w, d, (c, aX, aY, u) => {
    const cols = 31, x0 = -((cols - 1) / 2) * STEP;
    const gap = (x, z) => {
      c.fillStyle = "#3a3a3a"; c.fillRect(aX(x) - u * 0.045, aY(z) - u * 0.045, u * 0.09, u * 0.09);
      c.fillStyle = "#151515"; c.fillRect(aX(x) - u * 0.03, aY(z) - u * 0.03, u * 0.06, u * 0.06);
    };
    // Central area: 5 rows per side (a–e and f–j) with the channel in the middle.
    const letters = "abcdefghij";
    for (let f = 0; f < 10; f++) {
      const z = (f < 5 ? -0.25 - (4 - f) * STEP : 0.25 + (f - 5) * STEP) - 0.2;
      annotate(c, letters[f], aX(x0 - 0.3), aY(z), u * 0.12, { color: "#777", weight: 500 });
      for (let k = 0; k < cols; k++) gap(x0 + k * STEP, z);
    }
    for (let k = 0; k < cols; k += 5) {
      annotate(c, String(k + 1), aX(x0 + k * STEP), aY(-1.9), u * 0.11, { color: "#777", weight: 500 });
      annotate(c, String(k + 1), aX(x0 + k * STEP), aY(1.6), u * 0.11, { color: "#777", weight: 500 });
    }
    // + (red) and − (blue) rails at top and bottom, in groups of five.
    for (const [zMore, zLess] of [[-2.5, -2.2], [2.05, 2.35]]) {
      c.lineWidth = u * 0.025;
      c.strokeStyle = "#d01818"; c.beginPath(); c.moveTo(aX(x0 - 0.2), aY(zMore - 0.17)); c.lineTo(aX(-x0 + 0.2), aY(zMore - 0.17)); c.stroke();
      c.strokeStyle = "#1846d0"; c.beginPath(); c.moveTo(aX(x0 - 0.2), aY(zLess + 0.17)); c.lineTo(aX(-x0 + 0.2), aY(zLess + 0.17)); c.stroke();
      annotate(c, "+", aX(x0 - 0.35), aY(zMore), u * 0.2, { color: "#d01818", weight: 800 });
      annotate(c, "−", aX(x0 - 0.35), aY(zLess), u * 0.2, { color: "#1846d0", weight: 800 });
      for (let k = 0; k < cols; k++) if (k % 6 !== 5) { gap(x0 + k * STEP, zMore); gap(x0 + k * STEP, zLess); }
    }
  }, 120);
  g.add(decal(tex, w, d, h));
  return { group: g, elevation: () => h };
}
