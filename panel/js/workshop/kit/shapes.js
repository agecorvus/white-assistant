// Shapes shared by several parts of the extended catalogue.

import * as THREE from "../../../vendor/three.module.min.js";
import {
  THICKNESS_PCB as G, M, STEP, box, decal, chipSMD, cylinder, male, mat, leg, annotate, smd, texture,
} from "../util3d.js";

export const METAL = () => mat(0xc3c9cf, { roughness: 0.32, metal: 0.95 });
export const BLUE_TRIMMER = () => mat(0x1d5bbf, { roughness: 0.45 });
export const TERMINAL_BLOCK = () => mat(0x2a7fd6, { roughness: 0.5 });

// Colours of a resistor's bands (4 bands: two digits, multiplier and gold).
export const BANDS = [0x111111, 0x6b3a1a, 0xcc2222, 0xff8c1a, 0xf2d21b, 0x2f9e44, 0x1c5fd6, 0x7a3fb8, 0x8a8a8a, 0xf2f2f2];
export function ringsRes(ohmios) {
  return bands(ohmios).map((c, i) => [-0.2 + i * 0.12 + (i === 3 ? 0.08 : 0), c]);
}
export function bands(ohmios) {
  const txt = String(Math.round(ohmios));
  const ceros = Math.max(0, txt.length - 2);
  return [BANDS[+txt[0]], BANDS[+(txt[1] ?? 0)], BANDS[ceros], 0xd4af37];
}

// Axial body (resistor, diode) mounted upright, as it is plugged in when the
// holes are two steps apart: the body over pin "a" and the leg of "b"
// going up over the top and curving down.
export function axial(model, g, { color, rings, radio = 0.1, length = 0.62 }) {
  const [a, b] = model.pins;
  const xa = a.x, za = a.z || 0, xb = b.x, zb = b.z || 0;
  const base = 0.12;
  const yc = base + length / 2;
  const profile = [[0, -length / 2], [radio, -length / 2], [radio * 1.12, -length / 2 + 0.05], [radio * 0.96, 0],
    [radio * 1.12, length / 2 - 0.05], [radio, length / 2], [0, length / 2]].map(([r, h]) => new THREE.Vector2(r, h));
  const body = new THREE.Mesh(new THREE.LatheGeometry(profile, 24), mat(color, { roughness: 0.55 }));
  body.position.set(xa, yc, za);
  g.add(body);
  for (const [y, c, width = 0.05] of rings) {
    const gold = c === 0xd4af37;
    const band = new THREE.Mesh(new THREE.CylinderGeometry(radio * 1.06, radio * 1.06, width, 24),
      mat(c, { roughness: gold ? 0.3 : 0.5, metal: gold ? 0.7 : 0 }));
    band.position.set(xa, yc - y, za);  // positive y = downwards from the centre
    g.add(band);
  }
  leg(g, xa, base, za, xa, 0, za);
  const up = base + length + 0.12;
  const curve = new THREE.CatmullRomCurve3([
    new THREE.Vector3(xa, base + length, za), new THREE.Vector3(xa, up, za),
    new THREE.Vector3((xa + xb) / 2, up + 0.06, (za + zb) / 2), new THREE.Vector3(xb, up, zb),
    new THREE.Vector3(xb, 0, zb)]);
  g.add(new THREE.Mesh(new THREE.TubeGeometry(curve, 24, 0.022, 6), M.tin()));
  return 0.03;
}

// TO-92 package (transistor, LM35): black half-moon with a label on the flat face.
export function to92(model, g, caption) {
  const body = new THREE.Mesh(new THREE.CylinderGeometry(0.24, 0.24, 0.48, 24, 1, false, Math.PI / 2, Math.PI),
    mat(0x1e1e20, { roughness: 0.6 }));
  body.position.y = 0.6;
  g.add(body);
  const tex = texture(`to92:${caption}`, 0.48, 0.48, (c, aX, aY, u) => {
    c.fillStyle = "#1e1e20"; c.fillRect(0, 0, 1000, 1000);
    annotate(c, caption, aX(0), aY(-0.06), u * 0.11, { color: "#cfcfcf", weight: 600 });
  }, 300);
  const face = new THREE.Mesh(new THREE.PlaneGeometry(0.48, 0.48), new THREE.MeshStandardMaterial({ map: tex, roughness: 0.6 }));
  face.position.set(0, 0.6, 0.001);
  g.add(face);
  model.pins.forEach((p, i) => leg(g, (i - 1) * 0.1, 0.36, 0, p.x, 0, p.z || 0));
  return 0.03;
}

// Dot matrix or digits drawn on a texture (LED displays).
export function textLed(key, w, d, draw) {
  return texture(key, w, d, (c, aX, aY, u) => {
    c.fillStyle = "#08080a"; c.fillRect(0, 0, 4000, 4000);
    draw(c, aX, aY, u);
  }, 160);
}

// A blue relay with its screw terminal, at position x.
export function relayBlue(g, x, z) {
  g.add(box(1.5, 1.5, 1.85, mat(0x1d5bbf, { roughness: 0.4 }), x, G, z));
  const tex = texture("srd05v", 1.5, 1.85, (c, aX, aY, u) => {
    annotate(c, "SONGLE", aX(0), aY(-0.55), u * 0.19, { weight: 800 });
    annotate(c, "SRD-05VDC-SL-C", aX(0), aY(-0.2), u * 0.12, { weight: 600 });
    annotate(c, "10A 250VAC", aX(0), aY(0.15), u * 0.12);
    annotate(c, "10A 30VDC", aX(0), aY(0.4), u * 0.12);
  }, 160);
  g.add(decal(tex, 1.5, 1.85, G + 1.5, x, z));
}

export function terminal_block(g, x, z, n, { turn = false } = {}) {
  // Blue n-way screw terminal (along x, or along z if `turn`).
  const length = n * 0.5;
  g.add(box(turn ? 0.8 : length, 0.95, turn ? length : 0.8, TERMINAL_BLOCK(), x, G, z));
  for (let k = 0; k < n; k++) {
    const o = (k - (n - 1) / 2) * 0.5;
    const [bx, bz] = turn ? [x, z + o] : [x + o, z];
    g.add(cylinder(0.15, 0.04, M.tin(), bx, G + 0.95, bz, 20));
    g.add(box(0.24, 0.045, 0.04, M.hole(), bx, G + 0.955, bz));
  }
}

// Metal mesh of the MQ gas sensors on their bakelite base.
export function capsuleMQ(g, x, z) {
  g.add(cylinder(0.95, 0.18, mat(0x3b2a1e, { roughness: 0.7 }), x, G, z, 32));
  const mesh = texture("mesh_mq", 1.6, 1.6, (c, aX, aY, u) => {
    c.fillStyle = "#9aa1a8"; c.fillRect(0, 0, 4000, 4000);
    c.strokeStyle = "rgba(40,44,48,0.55)"; c.lineWidth = Math.max(1, u * 0.012);
    for (let k = -0.8; k <= 0.8; k += 0.045) {
      c.beginPath(); c.moveTo(aX(k), aY(-0.8)); c.lineTo(aX(k), aY(0.8)); c.stroke();
      c.beginPath(); c.moveTo(aX(-0.8), aY(k)); c.lineTo(aX(0.8), aY(k)); c.stroke();
    }
  }, 160);
  const side = new THREE.MeshStandardMaterial({ map: mesh, metalness: 0.8, roughness: 0.45 });
  const cil = new THREE.Mesh(new THREE.CylinderGeometry(0.85, 0.85, 1.0, 40, 1, true), side);
  cil.position.set(x, G + 0.68, z);
  g.add(cil);
  const lid = new THREE.Mesh(new THREE.CircleGeometry(0.85, 40), new THREE.MeshStandardMaterial({ map: mesh, metalness: 0.3, roughness: 0.6 }));
  lid.rotation.x = -Math.PI / 2;
  lid.position.set(x, G + 1.18, z);
  g.add(lid);
  g.add(cylinder(0.87, 0.06, METAL(), x, G + 1.15, z, 40));
}

// Module with LM393 comparator: blue trimmer, chip and two LEDs (flame, rain, reed...).
export function comparator(g, x, z) {
  g.add(box(0.6, 0.45, 0.6, BLUE_TRIMMER(), x, G, z));
  g.add(cylinder(0.15, 0.05, mat(0xe8d48a, { metal: 0.6, roughness: 0.3 }), x, G + 0.45, z, 16));
  chipSMD(g, 0.5, 0.38, x + 0.75, z, G, { caption: "LM393" });
  smd(g, x - 0.55, z + 0.4, G, { kind: "led", color: 0xff3030 });
  smd(g, x + 0.75, z + 0.45, G, { kind: "led", color: 0x4cff6a });
}

// Collector board of the rain sensor (YL-83, 5.4 × 4 cm): two interleaved combs
// of nickel-plated tracks, two pins and two wires to the module, which is separate.
// It goes behind the module (the module's pins are on the front edge).
export function boardRain(g, model) {
  const [, , d] = model.size;
  const w = 5.4, f = 4.0, zc = -d / 2 - 1.0 - f / 2;
  g.add(box(w, G, f, mat(0x1d4fa8, { roughness: 0.5 }), 0, 0, zc));
  const tex = texture("rain_peines", w, f, (c, aX, aY, u) => {
    c.fillStyle = "#cfd6dc";                       // nickel
    const teeth = 9, step = (w - 0.8) / (teeth * 2);
    c.fillRect(aX(-w / 2 + 0.3), aY(-f / 2 + 0.3), u * 0.18, u * (f - 0.6));        // left ridge
    c.fillRect(aX(w / 2 - 0.48), aY(-f / 2 + 0.3), u * 0.18, u * (f - 0.6));        // right ridge
    for (let k = 0; k < teeth; k++) {
      const andA = -f / 2 + 0.45 + k * 2 * step * (f - 0.9) / (w - 0.8);
      const andB = andA + step * (f - 0.9) / (w - 0.8);
      c.fillRect(aX(-w / 2 + 0.3), aY(andA), u * (w - 1.1), u * 0.09);
      c.fillRect(aX(-w / 2 + 0.8), aY(andB), u * (w - 1.1), u * 0.09);
    }
    annotate(c, "YL-83", aX(0), aY(f / 2 - 0.15), u * 0.16, { weight: 800 });
  }, 90);
  g.add(decal(tex, w, f, G, 0, zc, { brightness: true }));
  // Two pins on the board and two at the back of the module, joined by wires.
  const zp = zc + f / 2 - 0.25, zm = -d / 2 + 0.2;
  male(g, [{ x: -STEP / 2, z: zp }, { x: STEP / 2, z: zp }]);
  male(g, [{ x: -STEP / 2 + 1.1, z: zm }, { x: STEP / 2 + 1.1, z: zm }]);
  const wire = (color, dx) => {
    const m = mat(color, { roughness: 0.6 });
    const y = G + 0.95;
    leg(g, dx, y, zp, dx, y + 0.35, zp + 0.3, 0.05, m);
    leg(g, dx, y + 0.35, zp + 0.3, dx + 1.1, y + 0.35, zm - 0.3, 0.05, m);
    leg(g, dx + 1.1, y + 0.35, zm - 0.3, dx + 1.1, y, zm, 0.05, m);
  };
  wire(0xd02020, -STEP / 2);
  wire(0x151515, STEP / 2);
}

// Colour TFT screen with a test picture.
export function screenColor(g, w, d, x, z, key) {
  g.add(box(w, 0.12, d, mat(0x050608, { roughness: 0.15, metal: 0.2 }), x, G, z));
  const tex = texture(key, w * 0.92, d * 0.86, (c, aX, aY, u) => {
    const gr = c.createLinearGradient(aX(-w / 2), 0, aX(w / 2), 0);
    gr.addColorStop(0, "#0b2a5a"); gr.addColorStop(1, "#14727a");
    c.fillStyle = gr; c.fillRect(0, 0, 4000, 4000);
    annotate(c, "WHITE", aX(0), aY(-d * 0.15), u * Math.min(w, d) * 0.16, { color: "#7fe8ff", weight: 800 });
    const colors = ["#ff4d4d", "#ffb84d", "#4dff88", "#4db8ff"];
    colors.forEach((col, i) => { c.fillStyle = col; c.fillRect(aX(-w * 0.35 + i * w * 0.18), aY(d * 0.12), u * w * 0.14, u * d * 0.12); });
  }, 120);
  g.add(decal(tex, w * 0.92, d * 0.86, G + 0.12, x, z, { opaque: true, brightness: true }));
}
