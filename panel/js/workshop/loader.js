// Loads a model from the 3D library (library3d.py) and leaves it ready for the
// workshop: in centimetres, Y up, resting on the floor and centred.
//
// Files are requested with the token (fetch) and read in memory: GLB/glTF,
// STL and OBJ. The loaders come from three 0.170 (panel/vendor/addons).

import * as THREE from "../../vendor/three.module.min.js";
import { token } from "../api.js";

const TAM_AUTO = 6;        // comfortable size (cm) for models with no known scale
const SCALES = { m: 100, mm: 0.1 };
const cache = new Map();   // id → ArrayBuffer (not downloaded twice)

async function lower(id) {
  if (cache.has(id)) return cache.get(id);
  const r = await fetch(`/api/models3d/${id}/file`, { headers: { Authorization: `Bearer ${token.read()}` } });
  if (!r.ok) throw new Error(`I could not download the model (${r.status})`);
  const data = await r.arrayBuffer();
  cache.set(id, data);
  return data;
}

// Does the GLB require Draco? (JSON header of the GLB, without loading it whole)
function asksDraco(data) {
  const length = new DataView(data, 12, 4).getUint32(0, true);
  const json = JSON.parse(new TextDecoder().decode(new Uint8Array(data, 20, length)));
  return (json.extensionsRequired || []).includes("KHR_draco_mesh_compression");
}

// ---------- enhancement: so library models look like the hand-made parts ----------

// GLBs coming out of OpenCascade (STEP from KiCad and FreeCAD) only carry colour: with no metalness or
// roughness, three.js applies the glTF default (metal 1, roughness 1) and everything looks like a dull
// dark metal. Here it is decided by colour: light grey or golden → polished metal (legs, casings);
// the rest → plastic or epoxy, with its sheen.
const hsl = { h: 0, s: 0, l: 0 };
function tuneMaterial(mat) {
  if (!mat || !mat.isMeshStandardMaterial) return mat;
  if (!(mat.metalness === 1 && mat.roughness === 1)) return mat;  // the author already decided
  mat.color.getHSL(hsl, THREE.SRGBColorSpace);
  const golden = hsl.h > 0.08 && hsl.h < 0.17 && hsl.s > 0.3 && hsl.l > 0.35;
  const silver = hsl.s < 0.22 && hsl.l > 0.45;
  if (golden || silver) {
    mat.metalness = 0.9;
    mat.roughness = golden ? 0.25 : 0.3;
  } else {
    mat.metalness = 0.0;
    mat.roughness = hsl.l < 0.12 ? 0.42 : 0.55;  // black epoxy shines a little
  }
  mat.envMapIntensity = 1.0;
  mat.needsUpdate = true;
  return mat;
}

// Thin edges (those over 28°), as in a CAD program: chamfers, legs and small
// pieces show up. The mouse cannot pick them (they do not get in the way of selecting) and huge
// meshes are skipped so the workshop does not slow down.
const MAX_VERTICES_EDGES = 80000;
function edges(mesh) {
  const geo = mesh.geometry;
  if (!geo?.attributes?.position || geo.attributes.position.count > MAX_VERTICES_EDGES) return;
  const base = Array.isArray(mesh.material) ? mesh.material[0] : mesh.material;
  const color = base?.color ? base.color.clone().multiplyScalar(0.35) : new THREE.Color(0x111111);
  const lines = new THREE.LineSegments(
    new THREE.EdgesGeometry(geo, 28),
    new THREE.LineBasicMaterial({ color, transparent: true, opacity: 0.55 }),
  );
  lines.name = "edges";
  lines.raycast = () => {};
  lines.castShadow = false;
  mesh.add(lines);
}

export function enhance(object) {
  let vertices = 0;
  object.traverse((o) => { if (o.isMesh) vertices += o.geometry?.attributes?.position?.count || 0; });
  const usingEdges = vertices < 400000;
  const meshes = [];
  object.traverse((o) => { if (o.isMesh) meshes.push(o); });
  for (const o of meshes) {
    if (Array.isArray(o.material)) o.material.forEach(tuneMaterial);
    else tuneMaterial(o.material);
    if (usingEdges) edges(o);
  }
  return object;
}

const materialSTL = () => new THREE.MeshStandardMaterial({ color: 0xb8c4cc, roughness: 0.45, metalness: 0.35 });

export async function loadModel(m) {
  const data = await lower(m.id);
  let object;
  if (m.format === "glb" || m.format === "gltf") {
    const { GLTFLoader } = await import("../../vendor/addons/loaders/GLTFLoader.js");
    if (m.format === "glb" && asksDraco(data))
      throw new Error("it is Draco compressed; run scripts/library3d/decompress_draco.sh and reindex");
    const gltf = await new GLTFLoader().parseAsync(data, "");
    object = gltf.scene;
  } else if (m.format === "stl") {
    const { STLLoader } = await import("../../vendor/addons/loaders/STLLoader.js");
    const geo = new STLLoader().parse(data);
    geo.computeVertexNormals();
    object = new THREE.Mesh(geo, materialSTL());
  } else if (m.format === "obj") {
    const { OBJLoader } = await import("../../vendor/addons/loaders/OBJLoader.js");
    object = new OBJLoader().parse(new TextDecoder().decode(data));
    object.traverse((o) => { if (o.isMesh) o.material = materialSTL(); });
  } else {
    throw new Error(`Format ${m.format} cannot be opened in the panel yet`);
  }

  enhance(object);

  // Wrapper: orientation (Z up → Y up) and real scale.
  const env = new THREE.Group();
  env.add(object);
  if (m.axis === "z") object.rotation.x = -Math.PI / 2;
  let k = SCALES[m.scale];
  if (!k) {
    const tam = new THREE.Box3().setFromObject(object).getSize(new THREE.Vector3());
    k = TAM_AUTO / Math.max(tam.x, tam.y, tam.z, 1e-6);
  }
  object.scale.multiplyScalar(k);
  // Very small (1 mm SMD resistors): enlarged so you can see and grab it.
  let box = new THREE.Box3().setFromObject(env);
  const largest = Math.max(...box.getSize(new THREE.Vector3()).toArray());
  if (largest < 0.6) object.scale.multiplyScalar(0.6 / largest);
  // Resting on the floor and centred on its origin.
  box = new THREE.Box3().setFromObject(env);
  const middle = box.getCenter(new THREE.Vector3());
  object.position.sub(new THREE.Vector3(middle.x, box.min.y, middle.z));
  env.traverse((o) => {
    if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; }
  });
  return env;
}
