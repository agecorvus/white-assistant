// Pruebas de la lógica pura de visión: node pruebas/vision.prueba.mjs
import assert from "node:assert/strict";
import { Follower, describe, locate, reply, clsOfWord, position } from "../js/vision.js";

const box = (cls, x, y, w = 0.1, h = 0.1) => ({ cls, x, y, w, h, points: 0.9 });

assert.equal(clsOfWord("móvil"), "cell phone");
assert.equal(clsOfWord("Teléfono"), "cell phone");
assert.equal(clsOfWord("xyz"), null);

// Seguimiento: mismo objeto que se mueve poco conserva el id; uno nuevo recibe otro.
const s = new Follower();
const a = s.update([box("cup", 0.1, 0.1)]);
const b = s.update([box("cup", 0.12, 0.1), box("cup", 0.7, 0.7)]);
assert.equal(b[0].id, a[0].id);
assert.notEqual(b[1].id, a[0].id);
// Una pista se pierde tras varios fotogramas sin verla.
for (let i = 0; i < 10; i++) s.update([]);
assert.equal(s.tracks.length, 0);

assert.equal(describe([]), "Ahora mismo no distingo ningún objeto.");
assert.equal(describe([box("person", 0, 0)]), "Veo una persona.");
assert.equal(describe([box("cup", 0, 0), box("cup", 0.5, 0.5), box("laptop", 0.3, 0.3)]), "Veo 2 tazas y un portátil.");

// Con espejo activado, algo en la derecha de la imagen cruda sale a la izquierda; sin espejo (por defecto) se queda a la derecha.
assert.equal(position(box("cell phone", 0.85, 0.45), true), "a la izquierda");
assert.equal(position(box("cell phone", 0.85, 0.45), false), "a la derecha");
assert.equal(locate([box("cell phone", 0.45, 0.05)], "móvil"), "Tu móvil está en el centro, arriba.");
assert.match(locate([], "móvil"), /No veo tu móvil/);

assert.match(reply("¿Qué ves?", []), /no distingo/);
assert.match(reply("¿Dónde está mi móvil?", [box("cell phone", 0.45, 0.45)]), /Tu móvil está en el centro/);
assert.equal(reply("pon música", []), null);
console.log("vision: ok");
