// Tests of the pure vision logic: node panel/tests/vision.trial.mjs
import assert from "node:assert/strict";
import { Follower, describe, locate, reply, clsOfWord, position } from "../js/vision.js";

const box = (cls, x, y, w = 0.1, h = 0.1) => ({ cls, x, y, w, h, points: 0.9 });

assert.equal(clsOfWord("mobile"), "cell phone");
assert.equal(clsOfWord("Phone"), "cell phone");
assert.equal(clsOfWord("xyz"), null);

// Tracking: an object that moves a little keeps its id; a new one gets another.
const s = new Follower();
const a = s.update([box("cup", 0.1, 0.1)]);
const b = s.update([box("cup", 0.12, 0.1), box("cup", 0.7, 0.7)]);
assert.equal(b[0].id, a[0].id);
assert.notEqual(b[1].id, a[0].id);
// A track is lost after several frames without seeing it.
for (let i = 0; i < 10; i++) s.update([]);
assert.equal(s.tracks.length, 0);

assert.equal(describe([]), "I cannot make out any object right now.");
assert.equal(describe([box("person", 0, 0)]), "I can see a person.");
assert.equal(describe([box("cup", 0, 0), box("cup", 0.5, 0.5), box("laptop", 0.3, 0.3)]), "I can see 2 cups and a laptop.");

// Mirrored, something on the right of the raw image shows on the left; not mirrored (default) it stays on the right.
assert.equal(position(box("cell phone", 0.85, 0.45), true), "on the left");
assert.equal(position(box("cell phone", 0.85, 0.45), false), "on the right");
assert.equal(locate([box("cell phone", 0.45, 0.05)], "mobile"), "Your phone is in the middle, at the top.");
assert.match(locate([], "mobile"), /I cannot see your phone/);

assert.match(reply("What can you see?", []), /cannot make out/);
assert.match(reply("Where is my phone?", [box("cell phone", 0.45, 0.45)]), /Your phone is in the middle/);
assert.equal(reply("play some music", []), null);
console.log("vision: ok");
