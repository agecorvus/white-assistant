// Draws in the 3D workshop the house White designs: one box per element.
// Isolated on purpose: if something fails, it does not touch the workshop's parts or wires.
import * as THREE from "../../vendor/three.module.min.js";

const SCALE = 1;   // 1 metre = 1 scene unit
let current = null;

// Puts the house in the scene (replacing the previous one) and returns a short text.
export function drawHome(workshop, data) {
  try {
    const home = data?.home;
    if (!home || !Array.isArray(home.boxes || home.elements)) return "";
    const scene = workshop.e.scene;
    if (current) { scene.remove(current); current.traverse((o) => { o.geometry?.dispose(); o.material?.dispose?.(); }); }
    const group = new THREE.Group();
    group.name = "home";
    for (const el of home.boxes || home.elements) {
      const [x, y, z, a, h, f] = el.box.map(Number);
      const material = new THREE.MeshStandardMaterial({
        color: new THREE.Color(el.color || "#cccccc"), roughness: 0.8,
        transparent: el.kind === "window", opacity: el.kind === "window" ? 0.45 : 1,
      });
      const mesh = new THREE.Mesh(new THREE.BoxGeometry(a * SCALE, h * SCALE, f * SCALE), material);
      // The brain's boxes come with the corner at (x, y, z); Three.js centres them.
      mesh.position.set((x + a / 2) * SCALE, (y + h / 2) * SCALE, (z + f / 2) * SCALE);
      mesh.castShadow = true;
      mesh.receiveShadow = true;
      mesh.name = el.label || el.kind;
      group.add(mesh);
    }
    scene.add(group);
    current = group;
    workshop.e.center(group, { inElevation: true });
    const sim = data.simulation?.status;
    const total = data.budget?.total;
    return ` Drawn in the workshop${sim ? ` (${sim})` : ""}${total != null ? `, budget ${total} €` : ""}.`;
  } catch (e) {
    console.warn("Could not draw the house", e);
    return "";
  }
}
