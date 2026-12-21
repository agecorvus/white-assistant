// Dibuja en el taller 3D la casa que diseña White (punto 25): una caja por elemento.
// Aislado a propósito: si algo falla, no toca las piezas ni los cables del taller.
import * as THREE from "../../vendor/three.module.min.js";

const SCALE = 1;   // 1 metro = 1 unidad de la escena
let current = null;

// Pone la casa en la escena (sustituye a la anterior) y devuelve un texto corto.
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
      // Las cajas del cerebro vienen con la esquina en (x, y, z); Three.js las centra.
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
    return ` Dibujada en el taller${sim ? ` (${sim})` : ""}${total != null ? `, presupuesto ${total} €` : ""}.`;
  } catch (e) {
    console.warn("No pude dibujar la casa", e);
    return "";
  }
}
