// Hands seen by the server camera → the same events controls.js emits.
//
//   one hand pinching          grab / move / drop
//   two hands pinching         apart or together = scale; one rotating over the other = rotate
//   one open hand              point at
//
// The points come from the unflipped image (the camera faces the user), so x is
// inverted here: the part goes the same way as the hand. The flip buttons only
// change how the image looks, not where the part moves.

import { analyzeHand, Stable } from "../gestures.js";

/** Rotation (degrees) that really straightens the image: flipping vertically is rotating 180° and mirroring. */
export const turnPhysical = (a) => ((a.turn || 0) + (a.flip_v ? 180 : 0)) % 360;

// No need to reach the edge of the image: the central 70 % covers the whole workshop.
const stretch = (v) => Math.max(0, Math.min(1, (v - 0.15) / 0.7));

export class Hands {
  constructor(emit, { frames = 2, smoothed = 0.4 } = {}) {
    this.emit = emit;
    this.smoothed = smoothed;
    this.how_many = new Stable(frames);
    this.how_many.value = 0;
    this.grabbing = false;
    this.point = null;      // last smoothed point of the grabbing hand
    this.par = null;        // {d, angle} of the previous frame with two pinches
    this.waitForEmpty = false;
  }

  /** `hands`: list of hands, each with its 21 {x, y} points from 0 to 1. */
  process(hands) {
    const views = hands.map((p) => {
      const shape = analyzeHand(p).shape;
      return { shape, x: 1 - (p[4].x + p[8].x) / 2, y: (p[4].y + p[8].y) / 2 };
    }).sort((a, b) => a.x - b.x);
    const pinch = views.filter((m) => m.shape === "pinch");
    const n = this.how_many.put(Math.min(2, pinch.length));
    if (n === 0) {
      this.drop();
      this.par = null;
      this.waitForEmpty = false;
      if (views.length === 1 && views[0].shape === "open") this.emit("point_at", this.position_at(views[0]));
      return;
    }
    if (pinch.length < n) return;   // flicker: wait for the next frame
    if (n === 2) return this.two(pinch);
    this.par = null;
    if (this.waitForEmpty) return;   // after using two hands, open them before grabbing again
    const m = pinch[0];
    if (!this.grabbing) {
      this.grabbing = true;
      this.point = null;
      this.emit("grab", this.position_at(m));
    } else this.emit("move", this.position_at(m));
  }

  position_at(m) {
    const fresh = { x: stretch(m.x), y: stretch(m.y) };
    const s = this.point ? this.smoothed : 0;
    this.point = { x: fresh.x * (1 - s) + (this.point?.x || 0) * s, y: fresh.y * (1 - s) + (this.point?.y || 0) * s };
    return { ...this.point };
  }

  two([a, b]) {
    this.drop();
    this.waitForEmpty = true;
    // 4:3, so distances and angles are the real ones.
    const dx = (b.x - a.x) * 4, dy = (b.y - a.y) * 3;
    const d = Math.hypot(dx, dy), angle = Math.atan2(dy, dx);
    if (!this.par) { this.par = { d, angle }; return; }
    const factor = d / this.par.d;
    let delta = angle - this.par.angle;
    if (delta > Math.PI) delta -= 2 * Math.PI;
    if (delta < -Math.PI) delta += 2 * Math.PI;
    // Dead zone: shaking changes nothing (and accumulates until the change is clear).
    if (Math.abs(factor - 1) > 0.03) { this.emit("scale_by", { factor }); this.par.d = d; }
    // On screen y grows downwards: rotating the hands to the right is a negative rotation in the workshop.
    if (Math.abs(delta) > 0.05) { this.emit("rotate", { angle: -delta }); this.par.angle = angle; }
  }

  drop() {
    if (!this.grabbing) return;
    this.grabbing = false;
    this.emit("drop", this.point);
    this.point = null;
  }

  stop() { this.drop(); this.par = null; }
}
