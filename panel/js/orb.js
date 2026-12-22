// White's orb: a glowing core of particles with rings (canvas 2D, no dependencies).
//
// "white" style (the default, in orb_holo.js): a swarm of broken arcs,
// circuit tracks, spiral core and rays, with the neuron network inside.
//
// "neurons" style: hologram of a 3D neuron network
// inside a wireframe sphere. Impulses travel along the connections and, on
// arrival, light the neuron and fire others (cascades): few at rest,
// many while thinking, one per word while speaking. It has scan lines, a slight
// flicker and a projector base, like a hologram.
//
// States: idle, listening, thinking, speaking.
// Two modes blended with a smooth transition according to the "liveliness" (0 to 1):
//   - calm (idle): almost still, only breathing;
//   - alive (speaking/thinking): spins, deforms and throws waves.
// Amplitude: a value from 0 to 1. speakText() simulates it from the text;
// with server audio the real one arrives through amplitude().
// Colour and style are set with configure(); they are saved in this browser.

import { updateHolo, burstHolo } from "./orb_holo.js";
import { STATES, EXTRA, COLORS, STYLES, LIVELINESS, KEY, VERSION, hexARgb } from "./orb/shared.js";
import { networkMethods } from "./orb/network.js";
import { drawMethods } from "./orb/draw.js";
import { hologramMethods } from "./orb/hologram.js";
export { COLORS, STYLES } from "./orb/shared.js";

export class Orb {
  constructor(canvas, label) {
    this.canvas = canvas;
    this.ctx = canvas.getContext("2d");
    this.label = label;
    this.statusCurrent = "idle";
    this.amp = 0;          // smoothed amplitude that gets drawn
    this.ampGoal = 0;  // amplitude coming from outside (simulated text or real audio)
    this.liveliness = 0;       // smooth transition between the two modes
    this.focuses = 0;    // "thinking": the particles gather towards the core
    this.turn = 0;         // accumulated rotation angle
    this.t = 0;
    this.last = 0;
    this.pulses = [];      // expanding waves (each word, listening)
    this.lastPulse = 0;
    this.reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
    this._speaks = null;
    this.corona = false;   // voice mode: ring of bars that moves with the voice
    this.bars = Array.from({ length: 120 }, () => 0);

    let saved = {};
    try { saved = JSON.parse(localStorage.getItem(KEY) || "{}"); } catch { /* does not matter */ }
    // Defaults first: that way an odd saved value breaks nothing.
    this.color = [242, 245, 248];
    this.nameColor = "white_color";
    this.style = "white";
    this._createParticles();
    const styleSaved = saved.v === VERSION ? saved.style : undefined;
    this.configure({ color: saved.color, style: styleSaved }, false);
    this.colorCurrent = [...this.color];

    new ResizeObserver(() => this._adjust()).observe(canvas);
    this._adjust();
    requestAnimationFrame((ms) => this._frame(ms));
  }

  // ---------- public API ----------

  status(fresh) {
    if (!STATES.includes(fresh) && !EXTRA[fresh]) return;
    if (fresh === this.statusReal) return;     // repeating the same state must not restart anything
    this.statusReal = fresh;
    this.statusCurrent = EXTRA[fresh] || fresh;
    if (this.label) this.label.textContent = fresh;
    if (fresh !== "speaking") this.ampGoal = 0;
    this.toChange?.("status", fresh);
  }

  amplitude(value) {
    this.ampGoal = Math.max(0, Math.min(1, Number(value) || 0));
    this.toChange?.("amplitude", this.ampGoal);
  }

  // color: a name from COLORS or "#rrggbb". style: a key of STYLES.
  configure({ color, style } = {}, save = true) {
    if (color !== undefined) {
      const rgb = hexARgb(COLORS[color] || color);
      if (rgb) { this.nameColor = color; this.color = rgb; }
    }
    if (style !== undefined && STYLES[style]) {
      this.style = style;
      this._createParticles();
      this.toChange?.("style", style);
    }
    if (save) {
      try {
        localStorage.setItem(KEY, JSON.stringify({ v: VERSION, color: this.nameColor, style: this.style }));
      } catch { /* storage full or blocked: nothing happens */ }
    }
    return { color: this.nameColor, style: this.style };
  }

  // Cuts the simulated voice (when the browser really speaks, or on hush).
  hush() {
    if (this._speaks) clearInterval(this._speaks);
    this._speaks = null;
  }

  // Simulates the voice: walks the text at speaking pace and gives vowels more amplitude.
  speakText(text) {
    if (this._speaks) clearInterval(this._speaks);
    const letters = [...(text || "")];
    if (!letters.length) return;
    this.status("speaking");
    let i = 0;
    this._speaks = setInterval(() => {
      const c = (letters[i] || "").toLowerCase();
      if ("aeiou".includes(c)) this.amplitude(0.55 + Math.random() * 0.2);
      else if (/[a-z0-9]/.test(c)) this.amplitude(0.25 + Math.random() * 0.15);
      else if (/[.,;:?!]/.test(c)) this.amplitude(0);
      else this.amplitude(0.08);
      i++;
      if (i >= letters.length) {
        clearInterval(this._speaks);
        this._speaks = null;
        this.status("idle");
      }
    }, 70);
  }

  // ---------- internal ----------

  _adjust() {
    const dpr = window.devicePixelRatio || 1;
    const r = this.canvas.getBoundingClientRect();
    this.canvas.width = Math.max(1, r.width * dpr);
    this.canvas.height = Math.max(1, r.height * dpr);
    this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    this.width = r.width;
    this.height = r.height;
  }

  _frame(ms) {
    requestAnimationFrame((m) => this._frame(m));
    const dt = Math.min(0.05, (ms - (this.last || ms)) / 1000);
    this.last = ms;
    if (!this.width || !this.height) return; // hidden view (workshop): costs nothing
    if (STYLES[this.style].brain) {      // the 3D brain draws it, on its own canvas
      if (!this._clean) { this.ctx.clearRect(0, 0, this.canvas.width, this.canvas.height); this._clean = true; }
      return;
    }
    this._clean = false;

    const slow = this.reduced ? 0.1 : 1;
    this.t += dt * slow;
    const e = this.statusCurrent;

    // Smooth transitions (independent of the frame rate).
    const k = (v) => 1 - Math.exp(-dt * v);
    // While listening the amplitude is a slow, fixed breathing: no jumps on each recognised word.
    if (e === "listening") this.ampGoal = 0.2 + 0.07 * Math.sin(this.t * 2);
    const ampBefore = this.amp;
    this.amp += (this.ampGoal - this.amp) * k(this.ampGoal > this.amp ? 14 : 5);
    this.liveliness += (LIVELINESS[e] - this.liveliness) * k(2.2);
    this.focuses += ((e === "thinking" ? 1 : 0) - this.focuses) * k(3);
    this.colorCurrent = this.colorCurrent.map((c, i) => c + (this.color[i] - c) * k(4));
    const holo = STYLES[this.style].neurons ? 1 : 0; // the hologram spins a bit more so it shows
    this.turn += dt * slow * (0.12 + holo * 0.16 + this.liveliness * 0.5 + this.focuses * (0.8 - holo * 0.45));

    // Waves: one per sharp rise of amplitude (≈ each word) and, while listening, a heartbeat.
    if (!this.reduced) {
      const upload = e === "speaking" && this.ampGoal - ampBefore > 0.3;
      if (upload && this.t - this.lastPulse > 0.22) this._pulse(0.35 + this.ampGoal * 0.4);
      if (e === "listening" && this.t - this.lastPulse > 1.3) this._pulse(0.3);
    }
    this.pulses = this.pulses.filter((p) => this.t - p.is_born < 1.4);
    this._network(dt);
    if (this.holo) updateHolo(this.holo, e, dt, this.amp, this.reduced);

    this._draw();
  }

  _pulse(force) {
    this.pulses.push({ is_born: this.t, force });
    this.lastPulse = this.t;
    // Each word lights a few neurons at once.
    for (let i = 0; i < 2 + force * 6; i++) this._fire();
    if (this.holo) burstHolo(this.holo, force);
  }
}

Object.assign(Orb.prototype, networkMethods, drawMethods, hologramMethods);
