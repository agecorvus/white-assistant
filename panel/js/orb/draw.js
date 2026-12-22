// Orb: drawing each frame.
import { drawHolo } from "../orb_holo.js";
import { STYLES, lighten, rgba, radialSafe } from "./shared.js";

export const drawMethods = {
  _draw() {
    const { ctx, width: w, height: h, t, amp, liveliness: v, focuses: c } = this;
    const col = this.colorCurrent;
    const light_shade = lighten(col, 0.75);
    const cx = w / 2, cy = h / 2;
    const R = Math.min(w, h) * (this.corona ? 0.16 : this.holo ? 0.36 : 0.24);
    const style = STYLES[this.style];
    const breathes = Math.sin(t * 1.3) * 0.03 * (1 - v * 0.5);

    ctx.clearRect(0, 0, w, h);
    ctx.globalCompositeOperation = "lighter";

    // Halo.
    const halo = radialSafe(ctx, cx, cy, R * 0.2, cx, cy, R * 2.2);
    halo.addColorStop(0, rgba(col, 0.16 + v * 0.1 + amp * 0.18));
    halo.addColorStop(1, rgba(col, 0));
    ctx.fillStyle = halo;
    ctx.fillRect(0, 0, w, h);

    // Core: grows with the voice and shines more while thinking.
    if (style.core) {
    const rn = R * (0.42 + amp * 0.16 + c * 0.08 + breathes) * style.core;
    const core = radialSafe(ctx, cx, cy, 0, cx, cy, rn);
    core.addColorStop(0, rgba(lighten(col, 0.9), 0.95));
    core.addColorStop(0.3, rgba(light_shade, 0.55 + c * 0.25));
    core.addColorStop(1, rgba(col, 0));
    ctx.fillStyle = core;
    ctx.beginPath();
    ctx.arc(cx, cy, rn, 0, Math.PI * 2);
    ctx.fill();
    }

    // Common rotation: turn around Y and a tilt that sways slowly.
    const ay = this.turn, ax = 0.35 + Math.sin(t * 0.3) * 0.12;
    const cyR = Math.cos(ay), syR = Math.sin(ay), cxR = Math.cos(ax), sxR = Math.sin(ax);
    const project = (x, y, z) => {
      const x1 = x * cyR + z * syR, z1 = -x * syR + z * cyR;
      const y1 = y * cxR - z1 * sxR, z2 = y * sxR + z1 * cxR;
      const p = 1 / (1.6 - z2 * 0.4); // soft perspective
      return [cx + x1 * R * p * 1.6, cy + y1 * R * p * 1.6, z2];
    };

    // Orbital rings: the back half is fainter.
    for (const an of this.rings) {
      const turnAn = t * an.vel * (0.3 + v);
      const ci = Math.cos(an.incl), yes = Math.sin(an.incl), cn = Math.cos(an.node), sn = Math.sin(an.node);
      const back = new Path2D(), front = new Path2D();
      const N = 96;
      let previous = null;
      for (let i = 0; i <= N; i++) {
        const a = (i / N) * Math.PI * 2 + turnAn;
        const rr = an.radio * (1 + breathes + Math.sin(a * 5 + t * 9) * 0.06 * amp * v);
        let x = Math.cos(a) * rr, y = 0, z = Math.sin(a) * rr;
        [y, z] = [y * ci - z * yes, y * yes + z * ci];
        [x, y] = [x * cn - y * sn, x * sn + y * cn];
        const q = project(x, y, z);
        if (previous) {
          const way = (q[2] + previous[2]) / 2 >= 0 ? front : back;
          way.moveTo(previous[0], previous[1]);
          way.lineTo(q[0], q[1]);
        }
        previous = q;
      }
      ctx.lineWidth = 1;
      ctx.strokeStyle = rgba(col, 0.12 + v * 0.1);
      ctx.stroke(back);
      ctx.lineWidth = 1.4;
      ctx.strokeStyle = rgba(light_shade, 0.3 + v * 0.25 + amp * 0.2);
      ctx.stroke(front);

      // A glint running round the ring.
      const a = turnAn * 2.2 + an.node;
      let x = Math.cos(a) * an.radio, y = 0, z = Math.sin(a) * an.radio;
      [y, z] = [y * ci - z * yes, y * yes + z * ci];
      [x, y] = [x * cn - y * sn, x * sn + y * cn];
      const q = project(x, y, z);
      ctx.fillStyle = rgba(light_shade, q[2] >= 0 ? 0.9 : 0.35);
      ctx.beginPath();
      ctx.arc(q[0], q[1], 2.2, 0, Math.PI * 2);
      ctx.fill();
    }

    if (style.neurons) this._hologram(project, cx, cy, R, col, light_shade, breathes, !!this.holo);
    if (this.holo) {
      const blink = this.reduced ? 1 : 0.92 + 0.08 * Math.sin(t * 31) * Math.sin(t * 7.3);
      drawHolo(ctx, this.holo, { project, cx, cy, R, col, t, amp, liveliness: v, blink, breathes });
    }

    // Sphere particles: they breathe, deform with the voice and concentrate while thinking.
    const radioBase = 1 - c * 0.35;
    for (const p of this.points) {
      const wave = Math.sin(p.x * 4 + t * 8) * Math.cos(p.y * 3 - t * 6);
      const tremor = Math.sin(t * 2 + p.phase) * 0.03 * v;
      const d = radioBase * (1 + breathes + tremor + wave * 0.2 * amp);
      const [sx, sy, z] = project(p.x * d, p.y * d, p.z * d);
      const prof = (z + 1) / 2; // 0 behind, 1 in front
      ctx.fillStyle = rgba(prof > 0.6 ? light_shade : col, 0.15 + prof * (0.55 + v * 0.3));
      const s = p.tam * (0.7 + prof * 1.1) * (1 + amp * 0.4);
      ctx.fillRect(sx - s / 2, sy - s / 2, s, s);
    }

    // Expanding waves.
    for (const pu of this.holo ? [] : this.pulses) {
      const age = (t - pu.is_born) / 1.4;
      ctx.lineWidth = 1.2 + pu.force * 1.5;
      ctx.strokeStyle = rgba(light_shade, (1 - age) * pu.force);
      ctx.beginPath();
      ctx.arc(cx, cy, R * (1.05 + age * 1.1), 0, Math.PI * 2);
      ctx.stroke();
    }

    if (this.corona) this._corona(cx, cy, R, col, light_shade);
    if (style.neurons) this._scan(cx, cy, R, light_shade);

    ctx.globalCompositeOperation = "source-over";
  },

  // Wireframe sphere, projector base, connections, neurons and impulses.
};
