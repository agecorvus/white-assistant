// Small modules on their own board: sensors, screens, relay and radio.
import * as THREE from "../../../vendor/three.module.min.js";
import { THICKNESS_PCB as G, M, box, boxRound, decal, chipSMD, cylinder, cylinderX, glass, male, mat, leg, tracks, board, pushButtonTouch, annotate, smd, texture } from "../util3d.js";
import { tone, label } from "./markings.js";

// =====================================================================
// Modules (pins in a row on the front edge, with male header)
// =====================================================================

export function baseModule(model, g, { color = model.color, shape = null, holes = null, usingBoard = true } = {}) {
  const [w, , d] = model.size;
  if (usingBoard) {
    const ag = holes ?? (w >= 1.5 && d >= 1.4 ? [{ x: -w / 2 + 0.25, z: -d / 2 + 0.25, r: 0.13 }, { x: w / 2 - 0.25, z: -d / 2 + 0.25, r: 0.13 }] : []);
    g.add(board(w, d, color, { radio: 0.1, holes: ag, shape }));
  }
  return male(g, model.pins.map((p) => ({ x: p.x, z: p.z })), usingBoard ? G : 0);
}

export function silkscreenModule(model, color, extra) {
  const [w, , d] = model.size;
  return texture(`mod:${model.kind}:${color}`, w, d, (c, aX, aY, u) => {
    tracks(c, aX, aY, u, w, d, tone(color, color === "#111111" || color === "#0a0a0a" ? 2.6 : 1.3), model.kind.length);
    for (const p of model.pins) {
      annotate(c, label(p.name), aX(p.x), aY(p.z - 0.22), Math.min(u * 0.1, u * 0.38 / Math.max(2, label(p.name).length) * 1.6),
        { turn: -Math.PI / 2, align: "left", weight: 600 });
    }
    if (extra) extra(c, aX, aY, u);
  });
}

export const MODULES = {
  push_button(model, g) {
    // 6×6 mm push button without a board: legs on both sides.
    for (const p of model.pins) leg(g, p.x * 1.4, 0.12, p.z, p.x, 0, p.z, 0.025);
    for (const p of model.pins) leg(g, p.x * 1.4, 0.12, -p.z, p.x, 0, -p.z, 0.025);
    pushButtonTouch(g, 0, 0, 0.12, 0.6, 0x2b2b2b);
    return 0.03;
  },
  potentiometer(model, g) {
    g.add(box(0.95, 0.12, 0.95, M.plasticBlack(), 0, 0.02, -0.05));
    g.add(cylinder(0.44, 0.26, mat(0xaab2b9, { roughness: 0.3, metal: 0.9 }), 0, 0.14, -0.05, 32));
    g.add(cylinder(0.16, 0.12, mat(0xaab2b9, { roughness: 0.3, metal: 0.9 }), 0, 0.4, -0.05, 20));
    const axis = new THREE.Mesh(new THREE.CylinderGeometry(0.12, 0.12, 0.45, 18), mat(0x2b5fa8, { roughness: 0.5 }));
    axis.position.set(0, 0.74, -0.05);
    g.add(axis);
    g.add(box(0.04, 0.02, 0.24, mat(0xffffff), 0, 0.965, -0.05));      // knob mark
    for (const p of model.pins) leg(g, p.x, 0.1, 0.35, p.x, 0, p.z, 0.03);
    return 0.03;
  },
  buzzer(model, g) {
    g.add(cylinder(0.55, 0.72, mat(0x141416, { roughness: 0.5 }), 0, 0.02, -0.1, 40));
    g.add(cylinder(0.09, 0.02, M.hole(), 0, 0.74, -0.1, 16));
    const tex = texture("buzzer", 1.1, 1.1, (c, aX, aY, u) => {
      c.fillStyle = "#f0f0f0"; c.beginPath(); c.arc(aX(0), aY(0), u * 0.5, 0, Math.PI * 2); c.fill();
      c.fillStyle = "#141416"; c.beginPath(); c.arc(aX(0), aY(0), u * 0.12, 0, Math.PI * 2); c.fill();
      annotate(c, "+", aX(-0.28), aY(-0.2), u * 0.22, { color: "#141416", weight: 800 });
      annotate(c, "REMOVE SEAL", aX(0), aY(0.28), u * 0.09, { color: "#141416" });
    }, 200);
    g.add(decal(tex, 1.1, 1.1, 0.74, 0, -0.1));
    for (const p of model.pins) leg(g, p.x * 0.6, 0.02, -0.1, p.x, 0, p.z, 0.03);
    return 0.03;
  },
  motor_dc(model, g) {
    g.add(cylinderX(0.85, 1.7, mat(0xc4cad0, { roughness: 0.3, metal: 0.9 }), 0.1, 0.9, -0.15, 40));
    g.add(cylinderX(0.78, 0.25, mat(0xf2f2f0, { roughness: 0.6 }), -0.85, 0.9, -0.15, 40));
    g.add(cylinderX(0.25, 0.12, mat(0xc4cad0, { metal: 0.9, roughness: 0.3 }), 1.0, 0.9, -0.15));
    g.add(cylinderX(0.05, 0.5, M.tin(), 1.3, 0.9, -0.15, 12));
    for (const p of model.pins) {
      const z = -0.15 + (p.x < 0 ? -0.4 : 0.4);
      g.add(box(0.08, 0.3, 0.12, M.tin(), -1.0, 0.75, z));
      const curve = new THREE.CatmullRomCurve3([new THREE.Vector3(-1.02, 0.85, z), new THREE.Vector3(-1.2, 0.4, (z + p.z) / 2), new THREE.Vector3(p.x, 0.05, p.z)]);
      g.add(new THREE.Mesh(new THREE.TubeGeometry(curve, 12, 0.035, 6), mat(p.x < 0 ? 0xd62828 : 0x222222, { roughness: 0.6 })));
    }
    return 0.05;
  },
  hc_sr04(model, g) {
    const height = baseModule(model, g);
    const tex = texture("mesh", 1.6, 1.6, (c, aX, aY, u) => {
      c.fillStyle = "#3d4248"; c.beginPath(); c.arc(aX(0), aY(0), u * 0.8, 0, Math.PI * 2); c.fill();
      c.fillStyle = "#1a1d20";
      for (let x = -0.75; x <= 0.75; x += 0.08) for (let z = -0.75; z <= 0.75; z += 0.08) {
        if (x * x + z * z < 0.5) c.fillRect(aX(x), aY(z), u * 0.045, u * 0.045);
      }
    }, 200);
    for (const [x, letter] of [[-1.3, "T"], [1.3, "R"]]) {
      g.add(cylinder(0.82, 1.15, mat(0xc4cad0, { roughness: 0.3, metal: 0.95 }), x, G, -0.1, 40));
      g.add(decal(tex, 1.6, 1.6, G + 1.15, x, -0.1));
      const t = texture(`hc:${letter}`, 0.4, 0.4, (c, aX, aY, u) => annotate(c, letter, aX(0), aY(0), u * 0.3, { weight: 800 }), 120);
      g.add(decal(t, 0.4, 0.4, G, x + 0.95, 0.65));
    }
    glass(g, 0, -0.55, G, 0.7);
    chipSMD(g, 0.45, 0.3, 0, 0.15, G, { caption: "EM78" });
    g.add(decal(silkscreenModule(model, model.color, (c, aX, aY, u) => annotate(c, "HC-SR04", aX(0), aY(-0.85), u * 0.18, { weight: 800 })), ...model.size.filter((_, i) => i !== 1), G));
    return height;
  },
  pir(model, g) {
    const height = baseModule(model, g, { color: "#2c6e3f" });
    g.add(box(2.3, 0.22, 2.3, M.white_color(), 0, G, -0.05));
    const dome = new THREE.Mesh(new THREE.SphereGeometry(1.05, 14, 8, 0, Math.PI * 2, 0, Math.PI / 2),
      mat(model.color || "#f2f2f2", { roughness: 0.5, flatShading: true, transparent: true, opacity: 0.96 }));
    dome.position.set(0, G + 0.22, -0.05);
    g.add(dome);
    for (const x of [-1.25, 1.25]) {
      g.add(box(0.45, 0.3, 0.45, mat(0xf07a1a, { roughness: 0.5 }), x, G, 0.85));
      g.add(cylinder(0.1, 0.05, mat(0xffffff), x, G + 0.3, 0.85, 12));
    }
    g.add(decal(silkscreenModule(model, "#2c6e3f"), model.size[0], model.size[2], G));
    return height;
  },
  dht11(model, g) { return casingDHT(model, g, 0x3a8fd6, 1.25, 1.1); },
  dht22(model, g) { return casingDHT(model, g, 0xf2f2f2, 1.4, 1.6); },
  ds18b20(model, g) {
    const height = baseModule(model, g);
    const body = new THREE.Mesh(new THREE.CylinderGeometry(0.24, 0.24, 0.48, 24, 1, false, Math.PI / 2, Math.PI), mat(0x1e1e20));
    body.position.set(0, G + 0.5, -0.3);
    g.add(body);
    for (const x of [-0.13, 0, 0.13]) leg(g, x, G + 0.26, -0.3, x, G, -0.3);
    smd(g, 0.45, 0.1, G);
    smd(g, -0.45, 0.1, G, { kind: "led", color: 0xff3030 });
    g.add(decal(silkscreenModule(model, model.color), model.size[0], model.size[2], G));
    return height;
  },
  bmp280(model, g) { return sensorSmall(model, g, "BMP280", 0.25); },
  mpu6050(model, g) { return sensorSmall(model, g, "GY-521", 0.4, "MPU6050"); },
  ldr(model, g) {
    const height = baseModule(model, g);
    const [w] = model.size;
    const xL = -w / 2 + 0.35;
    leg(g, xL - 0.08, G, -0.2, xL - 0.08, G + 0.4, -0.2);
    leg(g, xL + 0.08, G, -0.2, xL + 0.08, G + 0.4, -0.2);
    g.add(cylinder(0.25, 0.08, mat(0xf3f0e6), xL, G + 0.4, -0.2, 28));
    const tex = texture("ldr", 0.5, 0.5, (c, aX, aY, u) => {
      c.strokeStyle = "#c8501e"; c.lineWidth = u * 0.035; c.beginPath();
      for (let k = 0; k < 7; k++) { const z = -0.18 + k * 0.06; c.moveTo(aX(-0.15), aY(z)); c.lineTo(aX(0.15), aY(z)); }
      c.stroke();
    }, 300);
    g.add(decal(tex, 0.5, 0.5, G + 0.48, xL, -0.2));
    g.add(box(0.7, 0.45, 0.7, mat(0x1d5bbf, { roughness: 0.5 }), 0.2, G, -0.15));
    g.add(cylinder(0.18, 0.06, mat(0xe8d48a, { metal: 0.6, roughness: 0.3 }), 0.2, G + 0.45, -0.15, 16));
    chipSMD(g, 0.5, 0.38, 0.95, -0.15, G, { caption: "LM393" });
    smd(g, -0.5, 0.25, G, { kind: "led", color: 0xff3030 });
    smd(g, 0.85, 0.3, G, { kind: "led", color: 0x4cff6a });
    g.add(decal(silkscreenModule(model, model.color), model.size[0], model.size[2], G));
    return height;
  },
  soil_moisture(model, g) {
    const [w, , d] = model.size;
    // Long blade with its tip towards the back; the circuit, next to the pins.
    const s = new THREE.Shape();
    s.moveTo(-w / 2, -d / 2); s.lineTo(w / 2, -d / 2); s.lineTo(w / 2, d / 2 - 1.2);
    s.lineTo(0, d / 2); s.lineTo(-w / 2, d / 2 - 1.2); s.lineTo(-w / 2, -d / 2);
    g.add(board(w, d, model.color, { shape: s }));
    const height = male(g, model.pins.map((p) => ({ x: p.x, z: p.z })));
    chipSMD(g, 0.5, 0.4, 0, d / 2 - 1.2 + 0.0, G, { caption: "555" });
    chipSMD(g, 0.4, 0.25, 0.6, d / 2 - 0.9, G, { height: 0.1, legs: false });
    smd(g, -0.6, d / 2 - 0.9, G, { kind: "c" });
    const tex = texture("humidity", w, d, (c, aX, aY, u) => {
      c.strokeStyle = "#f4f7f8"; c.lineWidth = u * 0.03;
      c.beginPath(); c.moveTo(aX(-w / 2 + 0.25), aY(-d / 2 + 0.6)); c.lineTo(aX(w / 2 - 0.25), aY(-d / 2 + 0.6)); c.stroke();
      annotate(c, "Capacitive Soil", aX(0), aY(-1.5), u * 0.17, { turn: -Math.PI / 2, weight: 700 });
      annotate(c, "Moisture Sensor v1.2", aX(0.4), aY(-1.5), u * 0.13, { turn: -Math.PI / 2 });
      for (const p of model.pins) annotate(c, label(p.name), aX(p.x), aY(p.z - 0.22), u * 0.09, { turn: -Math.PI / 2, align: "left" });
    });
    g.add(decal(tex, w, d, G));
    return height;
  },
  oled_ssd1306(model, g) {
    const [w, , d] = model.size;
    const height = baseModule(model, g, { color: "#1b3fa0", holes: [-1, 1].flatMap((sx) => [-1, 1].map((sz) => ({ x: sx * (w / 2 - 0.2), z: sz * (d / 2 - 0.2), r: 0.1 }))) });
    g.add(box(w - 0.1, 0.12, 1.95, mat(0x050608, { roughness: 0.12, metal: 0.2 }), 0, G, -0.15));
    const screen = texture("oled", 2.2, 1.2, (c, aX, aY, u) => {
      c.fillStyle = "#000"; c.fillRect(0, 0, 2000, 2000);
      annotate(c, "WHITE", aX(0), aY(-0.22), u * 0.32, { color: "#5fd3ff", weight: 800 });
      annotate(c, "23.5 °C   48 %", aX(0), aY(0.25), u * 0.17, { color: "#5fd3ff", weight: 600, source: "ui-monospace, monospace" });
    }, 220);
    g.add(decal(screen, 2.2, 1.2, G + 0.12, 0, -0.2, { opaque: true, brightness: true }));
    g.add(box(1.0, 0.02, 0.3, mat(0xd9a640, { roughness: 0.4 }), 0, G, -d / 2 + 0.25));
    g.add(decal(silkscreenModule(model, "#1b3fa0"), w, d, G));
    return height;
  },
  lcd_i2c(model, g) {
    const [w, , d] = model.size;
    const height = baseModule(model, g, { color: "#2a7a2a", holes: [-1, 1].flatMap((sx) => [-1, 1].map((sz) => ({ x: sx * (w / 2 - 0.25), z: sz * (d / 2 - 0.25), r: 0.15 }))) });
    g.add(box(7.1, 0.7, 2.45, mat(0x15161a, { roughness: 0.35, metal: 0.6 }), 0, G, -0.35));
    const lcd = texture("lcd16x2", 6.4, 1.5, (c, aX, aY, u) => {
      c.fillStyle = "#9fd13a"; c.fillRect(0, 0, 4000, 4000);
      const cell = 6.4 / 16.5;
      const lines = ["Hello, boss     ", "White is online "];
      lines.forEach((t, row) => {
        for (let k = 0; k < 16; k++) {
          const x = -3.2 + cell * (k + 0.75), z = -0.33 + row * 0.66;
          c.fillStyle = "rgba(60,90,20,0.18)"; c.fillRect(aX(x - cell * 0.42), aY(z - 0.28), u * cell * 0.84, u * 0.56);
          annotate(c, t[k], aX(x), aY(z), u * 0.42, { color: "#1c2a0c", weight: 600, source: "ui-monospace, monospace" });
        }
      });
    }, 110);
    g.add(decal(lcd, 6.4, 1.5, G + 0.7, 0, -0.35, { opaque: true, brightness: true }));
    // I2C adapter (PCF8574) with its blue contrast potentiometer.
    g.add(box(2.0, 0.1, 0.65, mat(0x101012), 0, G + 0.02, d / 2 - 0.55));
    g.add(box(0.45, 0.4, 0.45, mat(0x1d5bbf), -0.55, G + 0.12, d / 2 - 0.55));
    g.add(cylinder(0.14, 0.04, mat(0xe8d48a, { metal: 0.6 }), -0.55, G + 0.52, d / 2 - 0.55, 14));
    chipSMD(g, 0.5, 0.3, 0.4, d / 2 - 0.55, G + 0.12, { caption: "PCF8574" });
    g.add(decal(silkscreenModule(model, "#2a7a2a"), w, d, G));
    return height;
  },
  ws2812(model, g) {
    const s = new THREE.Shape();
    s.absarc(0, 0, 1.6, 0, Math.PI * 2, false);
    const h = new THREE.Path();
    h.absarc(0, 0, 0.95, 0, Math.PI * 2, true);
    s.holes.push(h);
    g.add(board(3.2, 3.2, model.color, { shape: s }));
    const height = male(g, model.pins.map((p) => ({ x: p.x, z: p.z })));
    const tex = texture("ws2812", 0.5, 0.5, (c, aX, aY, u) => {
      c.fillStyle = "#f4f4f0"; c.fillRect(0, 0, 999, 999);
      c.fillStyle = "#e8e2c8"; c.beginPath(); c.arc(aX(0), aY(0), u * 0.2, 0, Math.PI * 2); c.fill();
      c.fillStyle = "#d9b65a"; c.fillRect(aX(-0.06), aY(-0.05), u * 0.12, u * 0.1);
    }, 200);
    for (let k = 0; k < 8; k++) {
      const a = (k / 8) * Math.PI * 2 + Math.PI / 8;
      const x = Math.cos(a) * 1.28, z = Math.sin(a) * 1.28;
      const led5050 = box(0.5, 0.16, 0.5, mat(0xf4f4f0, { roughness: 0.4 }), x, G, z);
      led5050.rotation.y = -a;
      g.add(led5050);
      const face = decal(tex, 0.5, 0.5, G + 0.16, x, z);
      face.rotation.z = -a;
      g.add(face);
    }
    return height;
  },
  relay(model, g) {
    const [w, , d] = model.size;
    const height = baseModule(model, g);
    g.add(box(1.9, 1.55, 1.5, mat(0x1d5bbf, { roughness: 0.4 }), 0.45, G, -0.3));
    const texR = texture("srd05", 1.9, 1.5, (c, aX, aY, u) => {
      annotate(c, "SONGLE", aX(0), aY(-0.45), u * 0.2, { weight: 800 });
      annotate(c, "SRD-05VDC-SL-C", aX(0), aY(-0.1), u * 0.15, { weight: 600 });
      annotate(c, "10A 250VAC", aX(0), aY(0.2), u * 0.13);
      annotate(c, "10A 30VDC", aX(0), aY(0.45), u * 0.13);
    }, 160);
    g.add(decal(texR, 1.9, 1.5, G + 1.55, 0.45, -0.3));
    // Screw terminal (NO, COM, NC).
    const xB = -w / 2 + 0.55;
    g.add(box(0.85, 0.95, 1.6, mat(0x2a7fd6, { roughness: 0.5 }), xB, G, -0.3));
    for (const z of [-0.8, -0.3, 0.2]) {
      g.add(cylinder(0.16, 0.04, M.tin(), xB, G + 0.95, z, 20));
      g.add(box(0.25, 0.045, 0.04, M.hole(), xB, G + 0.955, z));
      g.add(box(0.04, 0.35, 0.3, M.hole(), xB - 0.43, G + 0.3, z));
    }
    smd(g, 1.9, 0.5, G, { kind: "led", color: 0xff3030 });
    chipSMD(g, 0.4, 0.3, 1.9, -0.2, G, { height: 0.12, legs: false });
    g.add(cylinderX(0.08, 0.5, mat(0x111111), 1.4, G + 0.08, 0.6, 12));
    g.add(decal(silkscreenModule(model, model.color, (c, aX, aY, u) => {
      ["NO", "COM", "NC"].forEach((t, i) => annotate(c, t, aX(xB + 0.62), aY(-0.8 + i * 0.5), u * 0.12, { weight: 700 }));
    }), w, d, G));
    return height;
  },
  hc05(model, g) {
    const [w, , d] = model.size;
    const height = baseModule(model, g);
    g.add(box(2.7, 0.08, 1.3, mat(0x1f6f3a, { roughness: 0.5 }), 0.6, G, -0.1));
    chipSMD(g, 0.55, 0.55, 0.3, -0.1, G + 0.08, { caption: "BC417" });
    chipSMD(g, 0.4, 0.3, 1.2, -0.1, G + 0.08, { legs: false });
    const tex = texture("bt_antenna", 0.55, 1.3, (c, aX, aY, u) => {
      c.strokeStyle = "#d9b65a"; c.lineWidth = u * 0.04; c.beginPath();
      let z = -0.55; c.moveTo(aX(-0.2), aY(z));
      for (let k = 0; k < 5; k++) { c.lineTo(aX(0.2), aY(z)); z += 0.12; c.lineTo(aX(0.2), aY(z)); c.lineTo(aX(-0.2), aY(z)); z += 0.12; c.lineTo(aX(-0.2), aY(z)); }
      c.stroke();
    }, 200);
    g.add(decal(tex, 0.55, 1.3, G + 0.08, 1.65, -0.1));
    pushButtonTouch(g, -1.45, -0.2, G, 0.4);
    smd(g, -1.45, 0.35, G, { kind: "led", color: 0xff3030 });
    g.add(decal(silkscreenModule(model, model.color, (c, aX, aY, u) => annotate(c, "HC-05", aX(-1.45), aY(-0.6), u * 0.15, { weight: 800 })), w, d, G));
    return height;
  },
  nrf24l01(model, g) {
    const [w, , d] = model.size;
    const height = baseModule(model, g, { holes: [] });
    chipSMD(g, 0.4, 0.4, 0.2, -0.2, G, { caption: "NRF24L01" });
    glass(g, 0.85, -0.2, G, 0.55, Math.PI / 2);
    const tex = texture("nrf_antenna", 1.0, 1.4, (c, aX, aY, u) => {
      c.strokeStyle = "#d9b65a"; c.lineWidth = u * 0.06; c.beginPath();
      let x = -0.4; c.moveTo(aX(x), aY(0.55));
      for (let k = 0; k < 4; k++) { c.lineTo(aX(x), aY(-0.55)); x += 0.12; c.lineTo(aX(x), aY(-0.55)); c.lineTo(aX(x), aY(0.45)); x += 0.12; c.lineTo(aX(x), aY(0.45)); }
      c.stroke();
    }, 200);
    g.add(decal(tex, 1.0, 1.4, G, -w / 2 + 0.55, -0.0));
    g.add(decal(silkscreenModule(model, model.color), w, d, G));
    return height;
  },
};

function casingDHT(model, g, color, width, background) {
  const height = baseModule(model, g);
  const z = -model.size[2] / 2 + background / 2 + 0.1;
  g.add(boxRound(width, 0.62, background, 0.06, mat(color, { roughness: 0.55 }), 0, G, z));
  const tex = texture(`dhtrejilla:${color}`, width, background, (c, aX, aY, u) => {
    c.fillStyle = color === 0xf2f2f2 ? "#9aa0a6" : "#10304f";
    for (let x = -width / 2 + 0.18; x < width / 2 - 0.12; x += 0.17) {
      for (let k = -background / 2 + 0.2; k < background / 2 - 0.2; k += 0.26) c.fillRect(aX(x), aY(k), u * 0.08, u * 0.18);
    }
  }, 200);
  g.add(decal(tex, width, background, G + 0.62, 0, z));
  smd(g, 0.5, model.size[2] / 2 - 0.45, G);
  g.add(decal(silkscreenModule(model, model.color), model.size[0], model.size[2], G));
  return height;
}

// `chip`: what the big chip says. By default the module's label (except
// "GY-…", which is the name of the board and not of the chip): before, they all said "MPU".
export function sensorSmall(model, g, caption, sideChip, chip = /^GY-/.test(caption) ? "" : caption) {
  const height = baseModule(model, g);
  chipSMD(g, sideChip, sideChip, 0, -0.15, G, { legs: sideChip > 0.3, caption: sideChip > 0.3 ? chip : "" });
  if (sideChip <= 0.3) g.add(box(sideChip, 0.1, sideChip, mat(0xc9ced4, { metal: 1, roughness: 0.3 }), 0, G, -0.15));
  chipSMD(g, 0.3, 0.18, -0.55, -0.2, G, { height: 0.1, legs: false });
  smd(g, 0.5, -0.3, G, { kind: "c" });
  smd(g, 0.5, -0.05, G, { kind: "r" });
  smd(g, -0.55, 0.15, G, { kind: "led", color: 0x4cff6a });
  g.add(decal(silkscreenModule(model, model.color, (c, aX, aY, u) => annotate(c, caption, aX(0), aY(-model.size[2] / 2 + 0.22), u * 0.15, { weight: 800 })),
    model.size[0], model.size[2], G));
  return height;
}

// Module without a builder of its own: board, header, one chip and the silkscreen with its name.
export function moduleGeneric(model, g) {
  const height = baseModule(model, g);
  const [w, , d] = model.size;
  const side = Math.min(w, d) * 0.3;
  chipSMD(g, side, side, 0, -d * 0.12, G, { caption: model.kind.toUpperCase().slice(0, 8) });
  smd(g, w * 0.3, -d * 0.2, G, { kind: "c" });
  smd(g, -w * 0.3, -d * 0.2, G, { kind: "led", color: 0xff3030 });
  g.add(decal(silkscreenModule(model, model.color, (c, aX, aY, u) =>
    annotate(c, model.name.replace(/\s*\(.*\)\s*$/, ""), aX(0), aY(-d / 2 + 0.25), Math.min(u * 0.18, (w * u * 0.9) / Math.max(6, model.name.length * 0.6)), { weight: 800 })),
  w, d, G));
  return height;
}
