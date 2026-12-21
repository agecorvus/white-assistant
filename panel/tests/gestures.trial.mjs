// Test of the gesture logic with made-up points: node panel/tests/gestures.trial.mjs
import { analyzeHand, Stable } from "../js/gestures.js";
import assert from "node:assert";

// Hand with the wrist at (0.5,0.9), fingers up; `ext` = extended fingers (0 bent, 1 extended).
function hand(ext = [1, 1, 1, 1], pinch = false) {
  const p = Array.from({ length: 21 }, () => ({ x: 0.5, y: 0.9, z: 0 }));
  p[0] = { x: 0.5, y: 0.9, z: 0 }; p[9] = { x: 0.5, y: 0.7, z: 0 }; p[17] = { x: 0.58, y: 0.78, z: 0 }; p[3] = { x: 0.43, y: 0.78, z: 0 };
  p[4] = { x: 0.4, y: 0.7, z: 0 };
  const bases = [[6, 8, 0.45], [10, 12, 0.5], [14, 16, 0.47], [18, 20, 0.52]];
  bases.forEach(([art, tip, x], i) => {
    p[art] = { x, y: 0.68, z: 0 };
    p[tip] = ext[i] ? { x, y: 0.5, z: 0 } : { x, y: 0.8, z: 0 };
  });
  if (pinch) p[4] = { x: p[8].x + 0.01, y: p[8].y + 0.01, z: 0 };
  return p;
}
assert.equal(analyzeHand(hand([1, 1, 1, 1])).shape, "open");
assert.equal(analyzeHand(hand([0, 0, 0, 0])).shape, "fist");
assert.equal(analyzeHand(hand([1, 0, 0, 0], true)).shape, "pinch");
assert.equal(analyzeHand(hand([1, 0, 0, 0])).fingers.index, true);
assert.equal(analyzeHand(hand([1, 0, 0, 0])).fingers.middle, false);
const e = new Stable(3);
assert.equal(e.put("a"), null); e.put("a"); assert.equal(e.put("a"), "a");
assert.equal(e.put("b"), "a"); assert.equal(e.put("a"), "a");
console.log("gestures: ok");
