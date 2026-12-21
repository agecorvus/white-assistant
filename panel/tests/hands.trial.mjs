// node panel/pruebas/manos.prueba.mjs
import assert from "node:assert/strict";
import { Hands, turnPhysical } from "../js/workshop/hands.js";

// Mano inventada con la punta de los dedos índice y pulgar en (x, y) de la imagen.
function hand(x, y, gripper = true) {
  const p = Array.from({ length: 21 }, () => ({ x, y: y + 0.1 }));
  p[0] = { x, y: y + 0.2 }; p[9] = { x, y: y + 0.08 };   // palma = 0,12
  p[4] = { x, y };
  p[8] = gripper ? { x: x + 0.01, y } : { x: x + 0.1, y };
  if (!gripper) for (const t of [8, 12, 16, 20]) { p[t] = { x: x + 0.1, y: y - 0.1 }; p[t - 2] = { x, y: y + 0.05 }; }
  return p;
}

const events = [];
const fresh = () => { events.length = 0; return new Hands((e, d) => events.push([e, d]), { frames: 1, smoothed: 0 }); };

// Coger, mover y soltar; la mano va a la derecha del usuario (izquierda de la imagen).
let m = fresh();
m.process([hand(0.6, 0.5)]);
m.process([hand(0.4, 0.5)]);
m.process([]);
assert.deepEqual(events.map((e) => e[0]), ["grab", "move", "drop"]);
assert.ok(events[1][1].x > events[0][1].x, "la pieza va hacia el mismo lado que la mano");

// Dos manos: separarlas escala hacia arriba y no coge nada al soltar una.
m = fresh();
m.process([hand(0.4, 0.5), hand(0.6, 0.5)]);
m.process([hand(0.3, 0.5), hand(0.7, 0.5)]);
m.process([hand(0.3, 0.5)]);
assert.deepEqual(events.map((e) => e[0]), ["scale_by"]);
assert.ok(events[0][1].factor > 1.5);

// Girar: la mano de la derecha del usuario baja = giro de reloj = ángulo negativo.
m = fresh();
m.process([hand(0.6, 0.5), hand(0.4, 0.5)]);
m.process([hand(0.6, 0.45), hand(0.4, 0.55)]);
const turn = events.find((e) => e[0] === "rotate");
assert.ok(turn && turn[1].angle < 0);

assert.equal(turnPhysical({ turn: 0, flip_h: true, flip_v: false }), 0);
assert.equal(turnPhysical({ turn: 90, flip_v: true }), 270);
console.log("manos: bien");
