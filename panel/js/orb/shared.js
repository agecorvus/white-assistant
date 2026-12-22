// Constants and helpers of the orb, used by several of its parts.

export const STATES = ["idle", "listening", "thinking", "speaking"];
// States only the 3D brain tells apart; the orb draws them as the closest one.
export const EXTRA = { running: "thinking", error: "idle", success: "idle" };

export const COLORS = {
  cyan: "#00e5ff",
  orange: "#ff8c1a",
  green: "#2df5a0",
  purple: "#a678ff",
  red: "#ff4d6a",
  white_color: "#f2f5f8",
};

export const STYLES = {
  brain: { title: "3D holographic brain", particles: 0, rings: 0, core: 0, brain: true },
  white: { title: "White core (hologram)", particles: 0, rings: 0, core: 0, neurons: 150, holo: true },
  neurons: { title: "Neurons (hologram)", particles: 0, rings: 2, core: 0.5, neurons: 170 },
  full: { title: "Full", particles: 520, rings: 3, core: 1 },
  rings: { title: "Rings", particles: 240, rings: 5, core: 0.7 },
  light_weight: { title: "Lightweight", particles: 180, rings: 2, core: 0.85 },
};

// How animated each state is (0 = calm, 1 = alive).
export const LIVELINESS = { idle: 0, listening: 0.45, thinking: 1, speaking: 1 };
export const KEY = "white.orb";
export const VERSION = 6; // version 5 brought the living particle sphere: old settings move to "white"

// Neuron network: simultaneous impulses and probability that a lit neuron
// fires another one, depending on the state.
export const NETWORK = {
  idle: { maximum: 14, are_born: 2.5, continues: 0.35, vel: 0.55 },
  listening: { maximum: 30, are_born: 6, continues: 0.5, vel: 0.8 },
  thinking: { maximum: 60, are_born: 12, continues: 0.75, vel: 1.1 },
  speaking: { maximum: 60, are_born: 8, continues: 0.6, vel: 1.1 },
};

export function hexARgb(hex) {
  const m = /^#?([0-9a-f]{6})$/i.exec(hex || "");
  if (!m) return null;
  const n = parseInt(m[1], 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

// Mixes a colour with white (f = 0 → the colour, f = 1 → white).
export function lighten([r, g, b], f) {
  return [r + (255 - r) * f, g + (255 - g) * f, b + (255 - b) * f];
}

export function rgba([r, g, b], a) {
  return `rgba(${r | 0}, ${g | 0}, ${b | 0}, ${Math.max(0, Math.min(1, a)).toFixed(3)})`;
}


// Radial gradient that survives negative or non-finite radii (the canvas throws if r < 0).
export function radialSafe(ctx, x0, y0, r0, x1, y1, r1) {
  const ok = (r) => (Number.isFinite(r) && r > 0 ? r : 0);
  return ctx.createRadialGradient(x0, y0, ok(r0), x1, y1, Math.max(ok(r1), 0.01));
}
