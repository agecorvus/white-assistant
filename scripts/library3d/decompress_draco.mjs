// Decompresses the Draco GLB files of the 3D library (mostly NASA's) and leaves them in
// converted/<library>/<same path>.glb. That way the panel does not need the Draco decoder,
// which would require WebAssembly and workers in the CSP.
//
// It runs in Docker (node:22-alpine), see decompress_draco.sh. It can be resumed: it skips
// the ones that already exist. Usage: node decompress_draco.mjs /m
import { NodeIO } from "@gltf-transform/core";
import { ALL_EXTENSIONS } from "@gltf-transform/extensions";
import draco3d from "draco3dgltf";
import { readdirSync, statSync, existsSync, mkdirSync, readFileSync } from "node:fs";
import { join, relative, dirname } from "node:path";

const root = process.argv[2] || "/m";
const sources = join(root, "sources");
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS)
  .registerDependencies({ "draco3d.decoder": await draco3d.createDecoderModule() });

// Does it require Draco? Looks at the JSON header of the GLB without loading the model.
function asksDraco(path) {
  const b = readFileSync(path);
  const n = b.readUInt32LE(12);
  const j = JSON.parse(b.subarray(20, 20 + n).toString("utf8"));
  return (j.extensionsRequired || []).includes("KHR_draco_mesh_compression");
}

function* glbs(dir) {
  for (const n of readdirSync(dir)) {
    if (n === ".git") continue;
    const p = join(dir, n);
    if (statSync(p).isDirectory()) yield* glbs(p);
    else if (n.toLowerCase().endsWith(".glb")) yield p;
  }
}

let done = 0, failures = 0, skipped = 0;
for (const src of glbs(sources)) {
  const dst = join(root, "converted", relative(sources, src)).replace(/\.glb$/i, ".glb");
  if (existsSync(dst)) { skipped++; continue; }
  try {
    if (!asksDraco(src)) continue;
    const doc = await io.read(src);
    for (const ext of doc.getRoot().listExtensionsUsed()) {
      if (ext.extensionName === "KHR_draco_mesh_compression") ext.dispose();
    }
    mkdirSync(dirname(dst), { recursive: true });
    await io.write(dst, doc);
    done++;
  } catch (e) {
    failures++;
    console.log(`failed ${relative(root, src)}: ${e.message}`);
  }
}
console.log(`done ${done}, skipped ${skipped}, failed ${failures}`);
