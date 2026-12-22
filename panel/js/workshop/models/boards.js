// Development boards: Arduino Uno and Nano, ESP32 and a generic board.
import * as THREE from "../../../vendor/three.module.min.js";
import { THICKNESS_PCB as G, M, STEP, ring, box, decal, chipDIP, chipSMD, cylinderX, glass, electrolytic, female, male, mat, pad, tracks, board, pushButtonTouch, annotate, smd, texture } from "../util3d.js";
import { SILKSCREEN, tone, label, runs, logoArduino } from "./markings.js";

// =====================================================================
// Arduino Uno R3
// =====================================================================

export function arduinoUno(model) {
  const [w, , d] = model.size;
  const g = new THREE.Group();
  const color = model.color || "#0f6e8c";
  const pin = (n) => model.pins.find((p) => p.name === n);
  const holes = [{ x: -2.03, z: 2.42 }, { x: -2.15, z: -2.4 }, { x: 3.18, z: 1.91 }, { x: 3.18, z: -0.88 }];
  g.add(board(w, d, color, { holes, radio: 0.08 }));

  // Female headers with their real positions (some without a pin in the simulator).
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

  // USB-B (metal, sticks out on the left) and its mouth.
  const xUsb = -w / 2 + 0.17, zUsb = -1.25;
  g.add(box(1.6, 1.08, 1.2, mat(0xc3c9cf, { roughness: 0.32, metal: 0.95 }), xUsb, G, zUsb));
  g.add(box(0.04, 0.78, 0.86, M.hole(), xUsb - 0.8, G + 0.15, zUsb));
  g.add(box(0.05, 0.22, 0.5, mat(0xeeeeee, { roughness: 0.6 }), xUsb - 0.78, G + 0.4, zUsb));
  // Power jack (black) with its hole.
  const xJack = -w / 2 + 0.5, zJack = 1.65;
  g.add(box(1.4, 1.1, 0.9, M.plasticBlack(), xJack, G, zJack));
  g.add(cylinderX(0.3, 0.04, M.hole(), xJack - 0.71, G + 0.6, zJack));
  g.add(cylinderX(0.08, 0.08, M.tin(), xJack - 0.7, G + 0.6, zJack, 12));
  // 5 V regulator, capacitors and diode.
  chipSMD(g, 0.65, 0.36, -1.9, 2.05, G, { height: 0.16, legs: false });
  g.add(box(0.65, 0.02, 0.22, M.tin(), -1.9, G, 2.33));
  electrolytic(g, -1.95, 1.0, G);
  electrolytic(g, -1.3, 1.0, G);
  chipSMD(g, 0.42, 0.24, -2.6, 0.6, G, { height: 0.1, legs: false });

  // ATmega328P in its socket, 16 MHz crystal, ATmega16U2 next to the USB.
  g.add(box(3.75, 0.12, 0.95, M.plasticBlack(), 1.3, G, 1.25));
  chipDIP(g, 28, 1.3, 1.25, G, { caption: "ATMEGA328P-PU" });
  glass(g, -0.95, 0.25, G, 1.05);
  chipSMD(g, 0.5, 0.5, -1.85, -1.35, G, { turn: Math.PI / 4, caption: "16U2" });
  g.add(box(0.34, 0.12, 0.14, M.aluminium(), -2.45, G, -0.35));

  // Reset, ICSP (2×3) of both chips, LEDs and small parts.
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

  // Silkscreen: labels of each pin, sections, big name and tracks.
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
    c.strokeRect(aX(-0.55), aY(0.65), u * 3.75, u * 1.2); // chip outline
  });
  g.add(decal(tex, w, d, G));
  return { group: g, elevation: () => height };
}

// =====================================================================
// Boards with pins pointing down (ESP32 DevKit, Nano): pads and short tips
// =====================================================================

function boardOfPlugIn(model, { chip, usb = "micro", extras, pinsDown = 0, icsp = null }) {
  const [w, , d] = model.size;
  const g = new THREE.Group();
  const color = model.color;
  g.add(board(w, d, color, { radio: 0.1 }));
  // Tips: what sticks out of the pins on top, where the wire hooks on.
  // With pins underneath, only the solder shows on top (short and silvery).
  const tip = male(g, model.pins.map((p) => ({ x: p.x, z: p.z })), G,
    pinsDown ? { height: 0.07, separator: 0, usingSeparator: false, material: M.tin() }
      : { height: 0.16, separator: 0, usingSeparator: false });
  // USB at the left end.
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

  // Like the real board: pin strips soldered underneath, with their black
  // plastic bar, and the board raised above (that is how it plugs into a breadboard).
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

export function esp32(model) {
  const [w] = model.size;
  return boardOfPlugIn(model, {
    usb: "micro",
    pinsDown: 0.75,
    chip(g) {
      // ESP32-WROOM-32 module: black board, metal shield and printed antenna.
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

export function nano(model) {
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
// Generic board (new parts without a builder of their own)
// =====================================================================

export function boardGeneric(model) {
  const [w, , d] = model.size;
  const g = new THREE.Group();
  const color = model.color || "#0f6e8c";
  g.add(board(w, d, color, { radio: 0.1, holes: w > 3 && d > 3 ? [{ x: -w / 2 + 0.35, z: -d / 2 + 0.35 }, { x: w / 2 - 0.35, z: d / 2 - 0.35 }] : [] }));
  // Pins near the edge: female (like the Uno or the Mega); in the middle: pads with tips.
  const inEdge = model.pins.every((p) => Math.abs(p.z) > d / 2 - 0.5 || Math.abs(p.x) > w / 2 - 0.5);
  let height;
  if (inEdge) {
    // Rows lengthwise (pins on the front and back edges) and widthwise (side edges, as on the Mega).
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
