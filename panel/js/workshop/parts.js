// Piezas 3D del taller a partir del catálogo del cerebro.
//
// El cuerpo lo dibuja modelos3d.js con detalle (conectores, chips, serigrafía).
// Aquí se le añaden los pines: una esfera invisible algo más grande que el
// agujero (fácil de acertar con el ratón) que se ilumina al pasar por encima.
// Se podrán sustituir por modelos glTF con el mismo «tipo».

import * as THREE from "../../vendor/three.module.min.js";
import { build } from "./models3d.js";

const geoPin = new THREE.SphereGeometry(0.12, 14, 10);

// Crea la pieza completa con sus pines (esferas que se pueden señalar).
export function createPart(model, id) {
  const group = new THREE.Group();
  group.name = id;
  group.userData = { id, kind: model.kind, model, isPart: true };
  const { group: body, elevation } = build(model);
  body.traverse((o) => {
    if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; }
  });
  group.add(body);
  group.userData.light = body.userData.light;

  group.userData.pins = {};
  for (const p of model.pins) {
    const sphere = new THREE.Mesh(geoPin, new THREE.MeshStandardMaterial({
      color: 0xffffff, emissive: 0x000000, transparent: true, opacity: 0, depthWrite: false,
    }));
    sphere.position.set(p.x, elevation(p) + 0.02, p.z || 0);
    sphere.userData = { isPin: true, part: id, pin: p.name, info: p };
    sphere.renderOrder = 2;
    group.add(sphere);
    group.userData.pins[p.name] = sphere;
  }
  return group;
}

// Encendido: la esfera se ve, en el color dado (cian al señalar, ámbar al tender
// un cable, rojo si el pin tiene un error).
export function highlightPin(sphere, lit, color = 0xffffff) {
  sphere.material.color.setHex(color);
  sphere.material.emissive.setHex(lit ? color : 0x000000);
  sphere.material.emissiveIntensity = lit ? 0.9 : 0;
  sphere.material.opacity = lit ? 0.75 : 0;
  sphere.scale.setScalar(lit ? 1.15 : 1);
}

export function positionPin(sphere) {
  return sphere.getWorldPosition(new THREE.Vector3());
}
