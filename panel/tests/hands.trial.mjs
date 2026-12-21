// Test of the hand control: node panel/tests/hands.trial.mjs
import assert from "node:assert/strict";
import { Hands, turnPhysical } from "../js/workshop/hands.js";

// Made-up hand with the index and thumb tips at (x, y) of the image.
function hand(x, y, pinch = true) {
  const p = Array.from({ length: 21 }, () => ({ x, y: y + 0.1 }));
  p[0] = { x, y: y + 0.2 }; p[9] = { x, y: y + 0.08 };   // palm = 0.12
  p[4] = { x, y };
  p[8] = pinch ? { x: x + 0.01, y } : { x: x + 0.1, y };
  if (!pinch) for (const t of [8, 12, 16, 20]) { p[t] = { x: x + 0.1, y: y - 0.1 }; p[t - 2] = { x, y: y + 0.05 }; }
  return p;
}

const events = [];
const fresh = () => { events.length = 0; return new Hands((e, d) => events.push([e, d]), { frames: 1, smoothed: 0 }); };

// Grab, move and drop; the hand goes to the user's right (left of the image).
let m = fresh();
m.process([hand(0.6, 0.5)]);
m.process([hand(0.4, 0.5)]);
m.process([]);
assert.deepEqual(events.map((e) => e[0]), ["grab", "move", "drop"]);
assert.ok(events[1][1].x > events[0][1].x, "the part goes the same way as the hand");

// Two hands: moving them apart scales up, and nothing is grabbed when one lets go.
m = fresh();
m.process([hand(0.4, 0.5), hand(0.6, 0.5)]);
m.process([hand(0.3, 0.5), hand(0.7, 0.5)]);
m.process([hand(0.3, 0.5)]);
assert.deepEqual(events.map((e) => e[0]), ["scale_by"]);
assert.ok(events[0][1].factor > 1.5);

// Rotate: the user's right hand going down = clockwise = negative angle.
m = fresh();
m.process([hand(0.6, 0.5), hand(0.4, 0.5)]);
m.process([hand(0.6, 0.45), hand(0.4, 0.55)]);
const turn = events.find((e) => e[0] === "rotate");
assert.ok(turn && turn[1].angle < 0);

assert.equal(turnPhysical({ turn: 0, flip_h: true, flip_v: false }), 0);
assert.equal(turnPhysical({ turn: 90, flip_v: true }), 270);
console.log("hands: ok");
