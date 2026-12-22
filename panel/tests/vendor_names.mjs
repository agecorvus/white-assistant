// The panel imports MediaPipe by name: a wrong name only fails once the camera is on.
import { readFileSync, readdirSync } from "node:fs";

const bundle = readFileSync("vendor/mediapipe/vision_bundle.mjs", "utf8");
const exported = new Set([...bundle.matchAll(/export\{([^}]*)\}/g)]
  .flatMap((m) => m[1].split(",").map((n) => n.split(" as ").pop().trim())));

let imports = 0;
for (const file of readdirSync("js", { recursive: true }).filter((f) => f.endsWith(".js"))) {
  const code = readFileSync(`js/${file}`, "utf8");
  for (const m of code.matchAll(/\{([^{}]*)\}\s*=\s*await import\("[./]*vendor\/mediapipe\/vision_bundle\.mjs"\)/g)) {
    for (const name of m[1].split(",").map((n) => n.trim()).filter(Boolean)) {
      imports += 1;
      if (!exported.has(name)) throw new Error(`js/${file}: MediaPipe does not export "${name}"`);
    }
  }
}
if (!imports) throw new Error("no MediaPipe imports found");
console.log(`MediaPipe names: ${imports} imports ok`);
