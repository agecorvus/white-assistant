// Board markings: colour shades, pin labels, header runs and the Arduino logo.
import * as THREE from "../../../vendor/three.module.min.js";
import { STEP } from "../util3d.js";

export const SILKSCREEN = "#f4f7f8";

// Lightens or darkens a "#rrggbb" colour (for tracks and edges).
export function tone(hex, k) {
  const c = new THREE.Color(hex);
  const hsl = {};
  c.getHSL(hsl);
  c.setHSL(hsl.h, hsl.s, Math.max(0, Math.min(1, hsl.l * k)));
  return `#${c.getHexString()}`;
}

// Short label of a pin for the silkscreen.
export function label(name) {
  return name.replace(/^GPIO/, "").replace(/^GND\d$/, "GND").replace(/^riel/, "").toUpperCase();
}

// Groups pins into rows (same z) and continuous runs (no big gaps).
export function runs(pins, axis = "x") {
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

// Arduino logo (two joined ovals, with − and +) drawn on the silkscreen.
export function logoArduino(c, x, y, width, color = SILKSCREEN) {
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
