// Manos vistas por la cámara del servidor → los mismos eventos que emite controles.js.
//
//   una mano en pinza          coger / mover / soltar
//   dos manos en pinza         separarlas o juntarlas = escalar; girar una sobre otra = girar
//   una mano abierta           señalar
//
// Los puntos llegan de la imagen derecha y SIN espejo (la cámara mira al usuario), así que aquí
// se invierte la x: la pieza va hacia el mismo lado que la mano. Los botones de voltear solo
// cambian cómo se ve la imagen, no hacia dónde se mueve la pieza.

import { analyzeHand, Stable } from "../gestures.js";

/** Giro (grados) que de verdad endereza la imagen: voltear en vertical es girar 180° y reflejar. */
export const turnPhysical = (a) => ((a.turn || 0) + (a.flip_v ? 180 : 0)) % 360;

// No hace falta llegar al borde de la imagen: el 70 % central cubre todo el taller.
const stretch = (v) => Math.max(0, Math.min(1, (v - 0.15) / 0.7));

export class Hands {
  constructor(emit, { frames = 2, smoothed = 0.4 } = {}) {
    this.emit = emit;
    this.smoothed = smoothed;
    this.how_many = new Stable(frames);
    this.how_many.value = 0;
    this.grabbing = false;
    this.point = null;      // último punto suavizado de la mano que coge
    this.par = null;        // {d, angulo} del fotograma anterior con dos pinzas
    this.waitForEmpty = false;
  }

  /** `manos`: lista de manos, cada una con sus 21 puntos {x, y} de 0 a 1. */
  process(hands) {
    const views = hands.map((p) => {
      const shape = analyzeHand(p).shape;
      return { shape, x: 1 - (p[4].x + p[8].x) / 2, y: (p[4].y + p[8].y) / 2 };
    }).sort((a, b) => a.x - b.x);
    const pinch = views.filter((m) => m.shape === "gripper");
    const n = this.how_many.put(Math.min(2, pinch.length));
    if (n === 0) {
      this.drop();
      this.par = null;
      this.waitForEmpty = false;
      if (views.length === 1 && views[0].shape === "opened") this.emit("point_at", this.position_at(views[0]));
      return;
    }
    if (pinch.length < n) return;   // parpadeo: se espera al siguiente fotograma
    if (n === 2) return this.two(pinch);
    this.par = null;
    if (this.waitForEmpty) return;   // tras usar dos manos, hay que abrirlas antes de volver a coger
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
    // 4:3, para que las distancias y los ángulos sean los reales.
    const dx = (b.x - a.x) * 4, dy = (b.y - a.y) * 3;
    const d = Math.hypot(dx, dy), angle = Math.atan2(dy, dx);
    if (!this.par) { this.par = { d, angle }; return; }
    const factor = d / this.par.d;
    let delta = angle - this.par.angle;
    if (delta > Math.PI) delta -= 2 * Math.PI;
    if (delta < -Math.PI) delta += 2 * Math.PI;
    // Zona muerta: el temblor no cambia nada (y se acumula hasta que el cambio es claro).
    if (Math.abs(factor - 1) > 0.03) { this.emit("scale_by", { factor }); this.par.d = d; }
    // En pantalla la y crece hacia abajo: girar las manos a la derecha es girar negativo en el taller.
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
