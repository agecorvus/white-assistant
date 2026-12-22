// Orb: the neuron hologram, the scan lines and the corona.
import { lighten, rgba, radialSafe } from "./shared.js";

export const hologramMethods = {
  _hologram(project, cx, cy, R, col, light_shade, breathes, withoutHull = false) {
    const { ctx, t, amp, liveliness: v, focuses: c } = this;
    // Slight hologram flicker.
    const blink = this.reduced ? 1 : 0.9 + 0.1 * Math.sin(t * 31) * Math.sin(t * 7.3);

    // Wireframe sphere: parallels and meridians that turn with the network.
    const rg = 1.12 * (1 + breathes);
    const back = new Path2D(), front = new Path2D();
    if (!withoutHull) {
    const stroke = (point) => {
      let previous = null;
      for (let i = 0; i <= 64; i++) {
        const q = project(...point((i / 64) * Math.PI * 2));
        if (previous) {
          const cam = (q[2] + previous[2]) / 2 >= 0 ? front : back;
          cam.moveTo(previous[0], previous[1]);
          cam.lineTo(q[0], q[1]);
        }
        previous = q;
      }
    };
    for (const lat of [-0.6, -0.3, 0, 0.3, 0.6]) {
      const rr = Math.cos(Math.asin(lat)) * rg;
      stroke((a) => [Math.cos(a) * rr, lat * rg, Math.sin(a) * rr]);
    }
    for (let k = 0; k < 6; k++) {
      const m = (k / 6) * Math.PI;
      stroke((a) => [Math.cos(a) * Math.cos(m) * rg, Math.sin(a) * rg, Math.cos(a) * Math.sin(m) * rg]);
    }
    ctx.lineWidth = 0.7;
    ctx.strokeStyle = rgba(col, 0.07 * blink);
    ctx.stroke(back);
    ctx.strokeStyle = rgba(col, (0.16 + v * 0.06) * blink);
    ctx.stroke(front);
    }

    // Projector base and light cone (not in voice mode: the corona rules there).
    if (!this.corona && !withoutHull) {
      const by = cy + R * 1.75, bw = R * 1.05, bh = R * 0.2;
      const cono = ctx.createLinearGradient(0, by, 0, cy - R * 0.4);
      cono.addColorStop(0, rgba(col, 0.13 * blink));
      cono.addColorStop(1, rgba(col, 0));
      ctx.fillStyle = cono;
      ctx.beginPath();
      ctx.moveTo(cx - bw * 0.55, by);
      ctx.lineTo(cx - R * 1.15, cy - R * 0.4);
      ctx.lineTo(cx + R * 1.15, cy - R * 0.4);
      ctx.lineTo(cx + bw * 0.55, by);
      ctx.closePath();
      ctx.fill();
      for (const [f, a] of [[1, 0.5], [0.72, 0.3], [0.45, 0.55]]) {
        ctx.lineWidth = f === 1 ? 1.6 : 1;
        ctx.strokeStyle = rgba(f === 0.45 ? light_shade : col, a * blink);
        ctx.beginPath();
        ctx.ellipse(cx, by, bw * f, bh * f, 0, 0, Math.PI * 2);
        ctx.stroke();
      }
      // Marks turning on the base.
      ctx.lineWidth = 2;
      ctx.strokeStyle = rgba(light_shade, 0.45 * blink);
      for (let i = 0; i < 3; i++) {
        const a0 = t * 0.8 + (i * Math.PI * 2) / 3;
        ctx.beginPath();
        ctx.ellipse(cx, by, bw * 0.86, bh * 0.86, 0, a0, a0 + 0.6);
        ctx.stroke();
      }
    }

    // With the living sphere (orb_holo.js) the old neuron network is not needed: do not duplicate it.
    if (withoutHull) return;
    // Position of each neuron: breathes, gathers while thinking and ripples with the voice.
    const pr = this.neurons.map((p) => {
      const wave = Math.sin(p.x * 4 + t * 7) * Math.cos(p.y * 3 - t * 5);
      const d = (1 - c * 0.12) * (1 + breathes + Math.sin(t * 1.4 + p.phase) * 0.035 + wave * 0.14 * amp);
      return project(p.x * d, p.y * d, p.z * d);
    });

    // Connections: faint; those of lit neurons, brighter.
    const far = new Path2D(), near = new Path2D();
    const alive = [];
    for (const [i, j] of this.synapses) {
      const a = pr[i], b = pr[j];
      const cam = (a[2] + b[2]) / 2 >= 0 ? near : far;
      cam.moveTo(a[0], a[1]);
      cam.lineTo(b[0], b[1]);
      const loading = Math.max(this.neurons[i].loading, this.neurons[j].loading);
      if (loading > 0.25) alive.push([a, b, loading]);
    }
    ctx.lineWidth = 0.6;
    ctx.strokeStyle = rgba(col, (0.13 + v * 0.05) * blink);
    ctx.stroke(far);
    ctx.lineWidth = 0.9;
    ctx.strokeStyle = rgba(col, (0.3 + v * 0.1) * blink);
    ctx.stroke(near);
    ctx.lineWidth = 1.2;
    for (const [a, b, loading] of alive) {
      ctx.strokeStyle = rgba(light_shade, loading * 0.45 * blink);
      ctx.beginPath();
      ctx.moveTo(a[0], a[1]);
      ctx.lineTo(b[0], b[1]);
      ctx.stroke();
    }

    // Neurons: a dot; the lit ones with a glow around.
    this.neurons.forEach((p, i) => {
      const [sx, sy, z] = pr[i];
      const prof = (z + 1) / 2;
      const s = p.tam * (0.6 + prof * 0.9);
      ctx.fillStyle = rgba(prof > 0.55 ? light_shade : col, (0.25 + prof * 0.5 + p.loading * 0.4) * blink);
      ctx.fillRect(sx - s / 2, sy - s / 2, s, s);
      if (p.loading > 0.2) {
        const rr = s * (2 + p.loading * 4);
        const g = radialSafe(ctx, sx, sy, 0, sx, sy, rr);
        g.addColorStop(0, rgba(lighten(col, 0.9), p.loading * 0.8));
        g.addColorStop(1, rgba(col, 0));
        ctx.fillStyle = g;
        ctx.fillRect(sx - rr, sy - rr, rr * 2, rr * 2);
      }
    });

    // Travelling impulses: bright dot with a trail.
    ctx.lineCap = "round";
    for (const im of this.impulses) {
      const a = pr[im.de], b = pr[im.a];
      const x = a[0] + (b[0] - a[0]) * im.pos, y = a[1] + (b[1] - a[1]) * im.pos;
      const p0 = Math.max(0, im.pos - 0.35);
      const x0 = a[0] + (b[0] - a[0]) * p0, y0 = a[1] + (b[1] - a[1]) * p0;
      const prof = ((a[2] + b[2]) / 2 + 1) / 2;
      ctx.lineWidth = 1.6;
      ctx.strokeStyle = rgba(light_shade, (0.35 + prof * 0.5) * blink);
      ctx.beginPath();
      ctx.moveTo(x0, y0);
      ctx.lineTo(x, y);
      ctx.stroke();
      ctx.fillStyle = rgba(lighten(col, 0.95), 0.6 + prof * 0.4);
      ctx.fillRect(x - 1.5, y - 1.5, 3, 3);
    }
  },

  // Hologram scan lines and a band of light moving down.
  _scan(cx, cy, R, light_shade) {
    if (this.reduced) return;
    const { ctx, t } = this;
    const x0 = cx - R * 2.3, width = R * 4.6, y0 = cy - R * 2.3, height = R * 4.6;
    ctx.save();
    ctx.beginPath();
    ctx.arc(cx, cy, R * 2.25, 0, Math.PI * 2);
    ctx.clip(); // only inside the hologram, no straight edges
    const yb = y0 + ((t * 0.35) % 1) * height;
    const g = ctx.createLinearGradient(0, yb - R * 0.25, 0, yb + R * 0.25);
    g.addColorStop(0, rgba(light_shade, 0));
    g.addColorStop(0.5, rgba(light_shade, 0.07));
    g.addColorStop(1, rgba(light_shade, 0));
    ctx.fillStyle = g;
    ctx.fillRect(x0, yb - R * 0.25, width, R * 0.5);
    // Stripes: one thin line out of every three pixels is "erased".
    ctx.globalCompositeOperation = "destination-out";
    ctx.fillStyle = "rgba(0, 0, 0, 0.28)";
    const phase_shift = (t * 12) % 3;
    for (let y = y0 + phase_shift; y < y0 + height; y += 3) ctx.fillRect(x0, y, width, 1);
    ctx.restore(); // also goes back to "lighter"
  },

  // Ring of bars around the sphere (voice mode): each bar follows the voice with
  // its own noise, so it looks like a spectrum although only one amplitude arrives.
  _corona(cx, cy, R, col, light_shade) {
    const { ctx, t, amp, liveliness: v } = this;
    const n = this.bars.length;
    const r0 = R * 2.05;
    const turn = t * 0.05;
    ctx.lineCap = "round";
    for (let i = 0; i < n; i++) {
      const a = (i / n) * Math.PI * 2 + turn;
      const noise = 0.5 + 0.5 * Math.sin(i * 1.7 + t * 7) * Math.cos(i * 0.6 - t * 4.3);
      const goal = 0.08 + v * 0.12 + amp * noise * 0.9;
      this.bars[i] += (goal - this.bars[i]) * 0.25;
      const length = R * (0.06 + this.bars[i] * 0.55);
      const cA = Math.cos(a), sA = Math.sin(a);
      ctx.lineWidth = 2.2;
      ctx.strokeStyle = rgba(i % 2 ? col : light_shade, 0.25 + this.bars[i] * 0.9);
      ctx.beginPath();
      ctx.moveTo(cx + cA * r0, cy + sA * r0);
      ctx.lineTo(cx + cA * (r0 + length), cy + sA * (r0 + length));
      ctx.stroke();
    }
    // Fine marks inside, like a dial.
    ctx.lineWidth = 1;
    ctx.strokeStyle = rgba(col, 0.25);
    for (let i = 0; i < 180; i++) {
      const a = (i / 180) * Math.PI * 2 - turn * 2;
      const l = i % 15 === 0 ? 9 : 3;
      const r1 = R * 1.88;
      ctx.beginPath();
      ctx.moveTo(cx + Math.cos(a) * r1, cy + Math.sin(a) * r1);
      ctx.lineTo(cx + Math.cos(a) * (r1 - l), cy + Math.sin(a) * (r1 - l));
      ctx.stroke();
    }
  },
};
