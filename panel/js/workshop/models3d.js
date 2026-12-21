// Modelos 3D detallados de cada pieza del catálogo, generados por código.
//
// Cada constructor recibe el modelo del catálogo (tipo, tamaño, color y pines
// con su x/z) y devuelve { grupo, altura(pin) }: altura es dónde se engancha
// el cable de ese pin (la boca del conector o la punta del pin). Los pines del
// catálogo NO se mueven: el simulador del cerebro los usa tal cual.
//
// Las placas que no tienen constructor propio (piezas nuevas que da de alta
// White) usan uno genérico: placa, conector según dónde estén sus pines,
// chip principal y serigrafía con el nombre y cada pin.

import * as THREE from "../../vendor/three.module.min.js";
import {
  THICKNESS_PCB as G, M, STEP, ring, box, boxRound, decal, chipDIP, chipSMD, cylinder, cylinderX,
  glass, electrolytic, shapeRectangleRound, female, male, mat, pad, leg, tracks, board,
  pushButtonTouch, annotate, smd, texture,
} from "./util3d.js";
import { partsKit } from "./kit_models.js";

const SILKSCREEN = "#f4f7f8";

// Aclara u oscurece un color "#rrggbb" (para pistas y bordes).
function tone(hex, k) {
  const c = new THREE.Color(hex);
  const hsl = {};
  c.getHSL(hsl);
  c.setHSL(hsl.h, hsl.s, Math.max(0, Math.min(1, hsl.l * k)));
  return `#${c.getHexString()}`;
}

// Etiqueta corta de un pin para la serigrafía.
function label(name) {
  return name.replace(/^GPIO/, "").replace(/^GND\d$/, "GND").replace(/^riel/, "").toUpperCase();
}

// Agrupa pines en filas (misma z) y tramos seguidos (sin huecos grandes).
function runs(pins, axis = "x") {
  const rows = new Map();
  for (const p of pins) {
    const key = (axis === "x" ? p.z : p.x).toFixed(2);
    if (!rows.has(key)) rows.set(key, []);
    rows.get(key).push(p);
  }
  const res = [];
  for (const [key, listing] of rows) {
    const ord = listing.map((p) => (axis === "x" ? p.x : p.z)).sort((a, b) => a - b);
    let current = [ord[0]];
    for (let i = 1; i < ord.length; i++) {
      if (ord[i] - ord[i - 1] > STEP * 1.7) { res.push({ row: +key, xs: current }); current = []; }
      current.push(ord[i]);
    }
    res.push({ row: +key, xs: current });
  }
  return res;
}

// Logo de Arduino (dos óvalos unidos, con − y +) dibujado en la serigrafía.
function logoArduino(c, x, y, width, color = SILKSCREEN) {
  const r = width * 0.25, sep = r * 0.98;
  c.save();
  c.strokeStyle = color;
  c.lineWidth = width * 0.085;
  for (const side of [-1, 1]) {
    c.beginPath();
    c.ellipse(x + side * sep, y, r, r * 0.78, 0, 0, Math.PI * 2);
    c.stroke();
  }
  c.lineWidth = width * 0.06;
  const l = r * 0.42;
  c.beginPath();
  c.moveTo(x - sep - l, y); c.lineTo(x - sep + l, y);               // −
  c.moveTo(x + sep - l, y); c.lineTo(x + sep + l, y);               // +
  c.moveTo(x + sep, y - l); c.lineTo(x + sep, y + l);
  c.stroke();
  c.restore();
}

// =====================================================================
// Arduino Uno R3
// =====================================================================

function arduinoUno(model) {
  const [w, , d] = model.size;
  const g = new THREE.Group();
  const color = model.color || "#0f6e8c";
  const pin = (n) => model.pins.find((p) => p.name === n);
  const holes = [{ x: -2.03, z: 2.42 }, { x: -2.15, z: -2.4 }, { x: 3.18, z: 1.91 }, { x: 3.18, z: -0.88 }];
  g.add(board(w, d, color, { holes, radio: 0.08 }));

  // Conectores hembra con sus posiciones reales (algunas sin pin en el simulador).
  const xsD = (a, b) => model.pins.filter((p) => /^D\d+$/.test(p.name) && +p.name.slice(1) >= a && +p.name.slice(1) <= b).map((p) => p.x);
  const zD = pin("D0").z, zA = pin("A0").z;
  const digHeight = xsD(8, 13);
  const extraD = [1, 2, 3, 4].map((k) => Math.min(...digHeight) - k * STEP);     // GND, AREF, SDA, SCL
  const xsPot = ["3V3", "5V", "GND", "GND2", "VIN"].map((n) => pin(n).x);
  const extraP = [1, 2, 3].map((k) => Math.min(...xsPot) - k * STEP);         // RESET, IOREF, NC
  const height = female(g, xsD(0, 7), zD);
  female(g, [...digHeight, ...extraD], zD);
  female(g, [...xsPot, ...extraP], zA);
  female(g, model.pins.filter((p) => /^A\d$/.test(p.name)).map((p) => p.x), zA);

  // USB-B (metal, sobresale por la izquierda) y su boca.
  const xUsb = -w / 2 + 0.17, zUsb = -1.25;
  g.add(box(1.6, 1.08, 1.2, mat(0xc3c9cf, { roughness: 0.32, metal: 0.95 }), xUsb, G, zUsb));
  g.add(box(0.04, 0.78, 0.86, M.hole(), xUsb - 0.8, G + 0.15, zUsb));
  g.add(box(0.05, 0.22, 0.5, mat(0xeeeeee, { roughness: 0.6 }), xUsb - 0.78, G + 0.4, zUsb));
  // Clavija de alimentación (negra) con su agujero.
  const xJack = -w / 2 + 0.5, zJack = 1.65;
  g.add(box(1.4, 1.1, 0.9, M.plasticBlack(), xJack, G, zJack));
  g.add(cylinderX(0.3, 0.04, M.hole(), xJack - 0.71, G + 0.6, zJack));
  g.add(cylinderX(0.08, 0.08, M.tin(), xJack - 0.7, G + 0.6, zJack, 12));
  // Regulador de 5 V, condensadores y diodo.
  chipSMD(g, 0.65, 0.36, -1.9, 2.05, G, { height: 0.16, legs: false });
  g.add(box(0.65, 0.02, 0.22, M.tin(), -1.9, G, 2.33));
  electrolytic(g, -1.95, 1.0, G);
  electrolytic(g, -1.3, 1.0, G);
  chipSMD(g, 0.42, 0.24, -2.6, 0.6, G, { height: 0.1, legs: false });

  // ATmega328P en su zócalo, cristal de 16 MHz, ATmega16U2 junto al USB.
  g.add(box(3.75, 0.12, 0.95, M.plasticBlack(), 1.3, G, 1.25));
  chipDIP(g, 28, 1.3, 1.25, G, { caption: "ATMEGA328P-PU" });
  glass(g, -0.95, 0.25, G, 1.05);
  chipSMD(g, 0.5, 0.5, -1.85, -1.35, G, { turn: Math.PI / 4, caption: "16U2" });
  g.add(box(0.34, 0.12, 0.14, M.aluminium(), -2.45, G, -0.35));

  // Reset, ICSP (2×3) de los dos chips, LED y piezas pequeñas.
  pushButtonTouch(g, -2.75, -2.25, G, 0.55, 0xc7372f);
  const icsp = (cx, cz) => [-1, 0, 1].flatMap((k) => [{ x: cx - STEP / 2, z: cz + k * STEP }, { x: cx + STEP / 2, z: cz + k * STEP }]);
  male(g, icsp(3.08, 0.05));
  male(g, icsp(-1.0, -1.7));
  for (const [x, z, col] of [[-0.25, -1.55, 0xffcf3f], [-0.25, -1.3, 0xffcf3f], [-0.25, -1.05, 0xffcf3f], [2.35, -1.6, 0x4cff6a]]) {
    smd(g, x, z, G, { kind: "led", color: col });
  }
  const small_ones = [[0.3, -1.6, "r"], [0.3, -1.35, "r"], [0.3, -1.1, "c"], [0.75, -0.2, "c"], [1.0, -0.2, "r"],
    [-0.4, 0.6, "c"], [-0.4, 0.85, "c"], [2.9, 1.1, "r"], [2.9, 1.35, "c"], [-2.6, -0.8, "c"], [-1.3, -0.6, "r"],
    [-1.05, -0.6, "r"], [1.8, -0.9, "c"], [2.1, -0.9, "r"], [-3.0, 0.2, "c"]];
  for (const [x, z, t] of small_ones) smd(g, x, z, G, { kind: t, turn: z > 0 ? Math.PI / 2 : 0 });

  // Serigrafía: rótulos de cada pin, secciones, nombre grande y pistas.
  const tex = texture(`one:${color}`, w, d, (c, aX, aY, u) => {
    tracks(c, aX, aY, u, w, d, tone(color, 1.28), 3);
    c.strokeStyle = SILKSCREEN; c.lineWidth = Math.max(1.5, u * 0.018);
    for (const a of holes) ring(c, aX(a.x), aY(a.z), 0.16, u);
    const vertical = { turn: -Math.PI / 2, align: "left" };
    for (const p of model.pins) {
      if (/^D\d+$/.test(p.name)) {
        const n = +p.name.slice(1);
        const txt = (p.pwm ? "~" : "") + n + (n === 0 ? " RX◄" : n === 1 ? " TX►" : "");
        annotate(c, txt, aX(p.x), aY(p.z + 0.24), u * 0.13, { ...vertical, turn: Math.PI / 2 });
      }
      if (/^A\d$/.test(p.name)) annotate(c, p.name, aX(p.x), aY(p.z - 0.24), u * 0.13, vertical);
    }
    ["GND", "AREF", "SDA", "SCL"].forEach((t, i) => annotate(c, t, aX(extraD[i]), aY(zD + 0.24), u * 0.11, { ...vertical, turn: Math.PI / 2 }));
    ["3.3V", "5V", "GND", "GND", "VIN"].forEach((t, i) => annotate(c, t, aX(xsPot[i]), aY(zA - 0.24), u * 0.11, vertical));
    ["RESET", "IOREF", ""].forEach((t, i) => t && annotate(c, t, aX(extraP[i]), aY(zA - 0.24), u * 0.1, vertical));
    annotate(c, "DIGITAL (PWM~)", aX(0.4), aY(zD + 0.95), u * 0.2, { weight: 700 });
    annotate(c, "POWER", aX(-0.75), aY(zA - 0.95), u * 0.18, { weight: 700 });
    annotate(c, "ANALOG IN", aX(1.45), aY(zA - 0.95), u * 0.18, { weight: 700 });
    logoArduino(c, aX(-0.35), aY(-0.62), u * 0.62);
    annotate(c, "ARDUINO", aX(-0.35), aY(-0.12), u * 0.26, { weight: 800 });
    annotate(c, "ONE", aX(1.0), aY(-0.55), u * 0.62, { weight: 800 });
    annotate(c, "R3", aX(2.45), aY(-0.5), u * 0.3, { weight: 800 });
    c.lineWidth = Math.max(2, u * 0.025);
    c.strokeRect(aX(2.1), aY(-0.78), u * 0.7, u * 0.52);
    annotate(c, "ON", aX(2.35), aY(-1.3), u * 0.13);
    annotate(c, "L", aX(-0.55), aY(-1.55), u * 0.13);
    annotate(c, "TX", aX(-0.6), aY(-1.3), u * 0.13);
    annotate(c, "RX", aX(-0.6), aY(-1.05), u * 0.13);
    annotate(c, "ICSP", aX(3.08), aY(-0.6), u * 0.12, { turn: -Math.PI / 2 });
    annotate(c, "RESET", aX(-2.75), aY(-1.75), u * 0.12);
    annotate(c, model.name.toUpperCase(), aX(1.0), aY(0.35), u * 0.12, { color: "rgba(244,247,248,0.8)" });
    c.strokeRect(aX(-0.55), aY(0.65), u * 3.75, u * 1.2); // contorno del chip
  });
  g.add(decal(tex, w, d, G));
  return { group: g, elevation: () => height };
}

// =====================================================================
// Placas con pines hacia abajo (ESP32 DevKit, Nano): pads y puntas cortas
// =====================================================================

function boardOfPlugIn(model, { chip, usb = "micro", extras, pinsDown = 0, icsp = null }) {
  const [w, , d] = model.size;
  const g = new THREE.Group();
  const color = model.color;
  g.add(board(w, d, color, { radio: 0.1 }));
  // Puntas: lo que asoma de los pines por arriba, donde se engancha el cable.
  // Con pines por debajo, arriba solo asoma la soldadura (corta y plateada).
  const tip = male(g, model.pins.map((p) => ({ x: p.x, z: p.z })), G,
    pinsDown ? { height: 0.07, separator: 0, usingSeparator: false, material: M.tin() }
      : { height: 0.16, separator: 0, usingSeparator: false });
  // USB en el extremo izquierdo.
  const xU = -w / 2 + 0.22;
  if (usb === "micro") {
    g.add(box(0.6, 0.28, 0.78, mat(0xc3c9cf, { roughness: 0.32, metal: 0.95 }), xU, G, 0));
    g.add(box(0.03, 0.12, 0.6, M.hole(), xU - 0.3, G + 0.08, 0));
  } else {
    g.add(box(0.85, 0.4, 0.78, mat(0xc3c9cf, { roughness: 0.32, metal: 0.95 }), xU + 0.1, G, 0));
    g.add(box(0.03, 0.2, 0.55, M.hole(), xU - 0.32, G + 0.1, 0));
  }
  if (chip) chip(g);
  if (extras) extras(g);
  const tex = texture(`plug_in:${model.kind}:${color}`, w, d, (c, aX, aY, u) => {
    tracks(c, aX, aY, u, w, d, tone(color, 1.45), 7);
    for (const p of model.pins) pad(c, aX(p.x), aY(p.z), u, /^(GND|5V|3V3)$/.test(p.name));
    for (const p of model.pins) {
      const inside = p.z < 0 ? 0.25 : -0.25;
      annotate(c, label(p.name), aX(p.x), aY(p.z + inside), u * 0.1,
        { turn: p.z < 0 ? Math.PI / 2 : -Math.PI / 2, align: "left", weight: 600 });
    }
    annotate(c, model.name, aX(-0.6), aY(0), u * 0.17, { weight: 700, color: "rgba(244,247,248,0.85)" });
  });
  g.add(decal(tex, w, d, G));
  if (icsp) male(g, [-1, 0, 1].flatMap((k) => [{ x: icsp.x - STEP / 2, z: k * STEP }, { x: icsp.x + STEP / 2, z: k * STEP }]));
  if (!pinsDown) return { group: g, elevation: () => tip };

  // Como la placa de verdad: tiras de pines soldadas por debajo, con su barra de
  // plástico negro, y la placa levantada encima (así se pincha en la protoboard).
  const root = new THREE.Group();
  g.position.y = pinsDown;
  root.add(g);
  for (const t of runs(model.pins)) {
    const min = Math.min(...t.xs), max = Math.max(...t.xs);
    root.add(box(max - min + STEP, 0.25, STEP * 0.98, M.plasticBlack(), (min + max) / 2, pinsDown - 0.25, t.row));
  }
  const pinsLong = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.032, 0.032, 1, 8), M.tin(), model.pins.length);
  const m4 = new THREE.Matrix4();
  const length = pinsDown + G + 0.12;
  model.pins.forEach((p, i) => {
    m4.makeScale(1, length, 1).setPosition(p.x, length / 2, p.z);
    pinsLong.setMatrixAt(i, m4);
  });
  root.add(pinsLong);
  return { group: root, elevation: () => tip + pinsDown };
}

function esp32(model) {
  const [w] = model.size;
  return boardOfPlugIn(model, {
    usb: "micro",
    pinsDown: 0.75,
    chip(g) {
      // Módulo ESP32-WROOM-32: placa negra, blindaje metálico y antena impresa.
      const x0 = 0.15, x1 = w / 2 + 0.1;
      g.add(box(x1 - x0, 0.08, 1.8, mat(0x111214, { roughness: 0.5 }), (x0 + x1) / 2, G, 0));
      const shielding = box(1.75, 0.3, 1.6, mat(0xc9ced4, { roughness: 0.25, metal: 1 }), x0 + 0.92, G + 0.08, 0);
      g.add(shielding);
      const texB = texture("wroom", 1.75, 1.6, (c, aX, aY, u) => {
        annotate(c, "ESP32-WROOM-32", aX(0), aY(-0.35), u * 0.17, { color: "#4a4f55", weight: 700 });
        annotate(c, "Wi-Fi  BT  BLE", aX(0), aY(0), u * 0.12, { color: "#5a6066" });
        annotate(c, "FCC ID: 2AC7Z", aX(0), aY(0.3), u * 0.1, { color: "#6a7076" });
        c.strokeStyle = "#7a8086"; c.lineWidth = 2; c.strokeRect(aX(-0.8), aY(-0.72), u * 1.6, u * 1.44);
      }, 200);
      g.add(decal(texB, 1.75, 1.6, G + 0.38, x0 + 0.92, 0));
      const previousLength = x1 - (x0 + 1.8);
      const texA = texture("antenna", previousLength, 1.8, (c, aX, aY, u) => {
        c.strokeStyle = "#d9b65a"; c.lineWidth = u * 0.05;
        c.beginPath(); c.moveTo(aX(-previousLength / 2 + 0.05), aY(0.7));
        let z = 0.7;
        for (let k = 0; k < 6; k++) {
          const x = -previousLength / 2 + 0.1 + (k % 2) * (previousLength - 0.2);
          c.lineTo(aX(x), aY(z)); z -= 0.24; c.lineTo(aX(x), aY(z));
        }
        c.stroke();
      }, 200);
      g.add(decal(texA, previousLength, 1.8, G + 0.08, x0 + 1.8 + previousLength / 2, 0));
    },
    extras(g) {
      pushButtonTouch(g, -1.85, -0.55, G, 0.42);
      pushButtonTouch(g, -1.85, 0.55, G, 0.42);
      chipSMD(g, 0.62, 0.34, -0.95, -0.45, G, { height: 0.16, legs: false, caption: "AMS1117" });
      g.add(box(0.62, 0.02, 0.2, M.tin(), -0.95, G, -0.7));
      chipSMD(g, 0.5, 0.5, -0.95, 0.45, G, { caption: "CP2102" });
      smd(g, -1.4, 0, G, { kind: "led", color: 0xff3030 });
      smd(g, -0.4, 0.0, G, { kind: "c" });
      smd(g, -0.4, 0.2, G, { kind: "r" });
    },
  });
}

function nano(model) {
  return boardOfPlugIn(model, {
    usb: "mini",
    pinsDown: 0.75,
    icsp: { x: 1.92 },
    chip(g) { chipSMD(g, 0.7, 0.7, 0.45, 0, G, { turn: Math.PI / 4, caption: "MEGA328P" }); },
    extras(g) {
      pushButtonTouch(g, -0.55, 0, G, 0.4);
      glass(g, 1.35, 0, G, 0.55);
      chipSMD(g, 0.4, 0.4, -1.1, 0.05, G, { caption: "CH340" });
      for (const [x, z, col] of [[0.95, -0.42, 0xffcf3f], [0.95, 0.42, 0x4cff6a], [1.15, -0.42, 0xffcf3f], [1.15, 0.42, 0xffcf3f]]) {
        smd(g, x, z, G, { kind: "led", color: col });
      }
    },
  });
}

// =====================================================================
// Placa genérica (piezas nuevas sin constructor propio)
// =====================================================================

function boardGeneric(model) {
  const [w, , d] = model.size;
  const g = new THREE.Group();
  const color = model.color || "#0f6e8c";
  g.add(board(w, d, color, { radio: 0.1, holes: w > 3 && d > 3 ? [{ x: -w / 2 + 0.35, z: -d / 2 + 0.35 }, { x: w / 2 - 0.35, z: d / 2 - 0.35 }] : [] }));
  // Pines cerca del borde: hembra (como el Uno o el Mega); en el medio: pads con puntas.
  const inEdge = model.pins.every((p) => Math.abs(p.z) > d / 2 - 0.5 || Math.abs(p.x) > w / 2 - 0.5);
  let height;
  if (inEdge) {
    // Filas a lo largo (pines en los bordes de delante y detrás) y a lo ancho (bordes laterales, como en el Mega).
    const lateral = (p) => Math.abs(p.x) > w / 2 - 0.5 && Math.abs(p.z) <= d / 2 - 0.5;
    for (const t of runs(model.pins.filter((p) => !lateral(p)))) height = female(g, t.xs, t.row);
    for (const t of runs(model.pins.filter(lateral), "z")) height = female(g, t.xs, t.row, G, 0.85, "z");
  } else {
    height = male(g, model.pins.map((p) => ({ x: p.x, z: p.z })), G, { height: 0.16, separator: 0, usingSeparator: false });
  }
  const side = Math.min(w, d);
  chipSMD(g, side * 0.22, side * 0.22, w * 0.12, 0, G, { turn: Math.PI / 4, caption: "MCU" });
  if (w > 4) {
    g.add(box(1.4, 0.9, 1.1, mat(0xc3c9cf, { roughness: 0.32, metal: 0.95 }), -w / 2 + 0.5, G, -d * 0.2));
    glass(g, -w * 0.15, d * 0.15, G, 0.9);
    electrolytic(g, -w * 0.3, d * 0.2, G, 0.25, 0.45);
  }
  const tex = texture(`gen:${model.kind}:${color}`, w, d, (c, aX, aY, u) => {
    tracks(c, aX, aY, u, w, d, tone(color, 1.3), model.kind.length);
    if (!inEdge) for (const p of model.pins) pad(c, aX(p.x), aY(p.z), u);
    for (const p of model.pins) {
      const towards = p.z < 0 ? 0.25 : -0.25;
      annotate(c, label(p.name), aX(p.x), aY(p.z + towards), u * 0.1, { turn: p.z < 0 ? Math.PI / 2 : -Math.PI / 2, align: "left" });
    }
    annotate(c, model.name.replace(/\s*\(.*\)\s*$/, ""), aX(0), aY(-d * 0.12), Math.min(u * 0.35, (w * u * 0.8) / Math.max(6, model.name.length * 0.6)), { weight: 800 });
  });
  g.add(decal(tex, w, d, G));
  return { group: g, elevation: () => height };
}

// =====================================================================
// Componentes sueltos
// =====================================================================

function led(model) {
  const g = new THREE.Group();
  const color = new THREE.Color(model.color || "#ff3b3b");
  const glassLed = new THREE.MeshPhysicalMaterial({ color, emissive: color, emissiveIntensity: 0.25, roughness: 0.15,
    transmission: 0.35, transparent: true, opacity: 0.88, thickness: 0.3 });
  // Patas: el ánodo (+) es la larga, doblada; el cátodo, recta.
  leg(g, 0.13, 0.0, 0, 0.13, 0.3, 0);
  leg(g, -0.13, 0.0, 0, -0.13, 0.3, 0);
  g.add(cylinder(0.29, 0.07, glassLed, 0, 0.3, 0, 32));
  g.add(cylinder(0.25, 0.38, glassLed, 0, 0.37, 0, 32));
  const dome = new THREE.Mesh(new THREE.SphereGeometry(0.25, 32, 16, 0, Math.PI * 2, 0, Math.PI / 2), glassLed);
  dome.position.y = 0.75;
  g.add(dome);
  // Yunque y poste por dentro (se ven a través del plástico).
  g.add(box(0.09, 0.22, 0.05, mat(0x7a7a7a, { metal: 0.8, roughness: 0.3 }), -0.07, 0.33, 0));
  g.add(box(0.05, 0.28, 0.05, mat(0x7a7a7a, { metal: 0.8, roughness: 0.3 }), 0.08, 0.33, 0));
  g.userData.light = glassLed;
  return { group: g, elevation: () => 0.04 };
}

function resistor(model) {
  const g = new THREE.Group();
  // Cuerpo con forma de hueso (torneado) y bandas de 220 Ω: rojo, rojo, marrón y oro.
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

function tmp36(model) {
  const g = new THREE.Group();
  // Encapsulado TO-92: media luna negra con la cara plana hacia delante y su rótulo.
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

function servo(model) {
  const g = new THREE.Group();
  const blue = mat(model.color || "#2f6fd6", { roughness: 0.45, transparent: true, opacity: 0.93 });
  g.add(boxRound(2.3, 1.55, 1.2, 0.08, blue, 0, 0, 0));
  g.add(boxRound(3.2, 0.25, 1.2, 0.12, blue, 0, 1.55, 0));          // orejetas de montaje
  for (const x of [-1.38, 1.38]) g.add(cylinder(0.1, 0.27, M.hole(), x, 1.545, 0, 12));
  g.add(boxRound(2.3, 0.42, 1.2, 0.08, blue, 0, 1.8, 0));
  g.add(cylinder(0.58, 0.32, blue, 0.55, 2.2, 0, 32));                   // torre de engranajes
  g.add(cylinder(0.3, 0.1, blue, -0.15, 2.2, 0, 24));
  g.add(cylinder(0.2, 0.22, M.white_color(), 0.55, 2.5, 0, 24));             // eje
  const arm = new THREE.Group();                                       // brazo blanco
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
  // Cable de 3 hilos (marrón, rojo, naranja) hasta el conector hembra.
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

function protoboard(model) {
  const [w, h, d] = model.size;
  const g = new THREE.Group();
  g.add(boxRound(w, h, d, 0.12, mat(0xf1f1ee, { roughness: 0.85 }), 0, 0, 0));
  g.add(box(w - 0.3, 0.02, 0.2, mat(0xd9d9d4, { roughness: 0.9 }), 0, h - 0.015, 0)); // canal central
  const tex = texture("protoboard", w, d, (c, aX, aY, u) => {
    const cols = 31, x0 = -((cols - 1) / 2) * STEP;
    const gap = (x, z) => {
      c.fillStyle = "#3a3a3a"; c.fillRect(aX(x) - u * 0.045, aY(z) - u * 0.045, u * 0.09, u * 0.09);
      c.fillStyle = "#151515"; c.fillRect(aX(x) - u * 0.03, aY(z) - u * 0.03, u * 0.06, u * 0.06);
    };
    // Zona central: 5 filas por lado (a–e y f–j) con el canal en medio.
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
    // Rieles + (rojo) y − (azul) arriba y abajo, en grupos de cinco.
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

// =====================================================================
// Módulos (pines en fila en el borde delantero, con cabecera macho)
// =====================================================================

function baseModule(model, g, { color = model.color, shape = null, holes = null, usingBoard = true } = {}) {
  const [w, , d] = model.size;
  if (usingBoard) {
    const ag = holes ?? (w >= 1.5 && d >= 1.4 ? [{ x: -w / 2 + 0.25, z: -d / 2 + 0.25, r: 0.13 }, { x: w / 2 - 0.25, z: -d / 2 + 0.25, r: 0.13 }] : []);
    g.add(board(w, d, color, { radio: 0.1, holes: ag, shape }));
  }
  return male(g, model.pins.map((p) => ({ x: p.x, z: p.z })), usingBoard ? G : 0);
}

function silkscreenModule(model, color, extra) {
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

const MODULES = {
  push_button(model, g) {
    // Pulsador de 6×6 mm sin placa: patas a los lados.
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
    g.add(box(0.04, 0.02, 0.24, mat(0xffffff), 0, 0.965, -0.05));      // marca del mando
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
    // Pala larga con punta hacia el fondo; el circuito, junto a los pines.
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
      const lines = ["Hola, Maestro   ", "White en linea "];
      lines.forEach((t, row) => {
        for (let k = 0; k < 16; k++) {
          const x = -3.2 + cell * (k + 0.75), z = -0.33 + row * 0.66;
          c.fillStyle = "rgba(60,90,20,0.18)"; c.fillRect(aX(x - cell * 0.42), aY(z - 0.28), u * cell * 0.84, u * 0.56);
          annotate(c, t[k], aX(x), aY(z), u * 0.42, { color: "#1c2a0c", weight: 600, source: "ui-monospace, monospace" });
        }
      });
    }, 110);
    g.add(decal(lcd, 6.4, 1.5, G + 0.7, 0, -0.35, { opaque: true, brightness: true }));
    // Adaptador I2C (PCF8574) con su potenciómetro azul de contraste.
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
    // Borna de tornillos (NO, COM, NC).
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

// `chip`: lo que pone el chip grande. Por defecto el rótulo del módulo (salvo los
// «GY-…», que es el nombre de la placa y no del chip): antes ponía «MPU» en todos.
function sensorSmall(model, g, caption, sideChip, chip = /^GY-/.test(caption) ? "" : caption) {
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

// Módulo sin constructor propio: placa, cabecera, un chip y la serigrafía con su nombre.
function moduleGeneric(model, g) {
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

// =====================================================================
// Punto de entrada
// =====================================================================

// Piezas del catálogo ampliado (modelos_kit.js); las de aquí mandan si se repiten.
for (const [kind, f] of Object.entries(partsKit({ baseModule, silkscreenModule, sensorSmall, MODULES }))) {
  if (!MODULES[kind]) MODULES[kind] = f;
}

const OWN = { arduino_uno: arduinoUno, esp32, arduino_nano: nano, led, resistor, tmp36, servo, protoboard };

export function build(model) {
  if (OWN[model.kind]) return OWN[model.kind](model);
  if (model.category === "board") return boardGeneric(model);
  const g = new THREE.Group();
  const f = MODULES[model.kind] || moduleGeneric;
  const height = f(model, g);
  return { group: g, elevation: () => height };
}
