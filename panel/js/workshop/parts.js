// 3D workshop parts built from the brain's catalogue.
//
// The body is drawn by models3d.js in detail (connectors, chips, silkscreen).
// Here the pins are added: an invisible sphere slightly bigger than the
// hole (easy to hit with the mouse) that lights up when you hover over it.
// They could be replaced with glTF models with the same "kind".

import * as THREE from "../../vendor/three.module.min.js";
import { build } from "./models3d.js";

const geoPin = new THREE.SphereGeometry(0.12, 14, 10);

// Creates the complete part with its pins (spheres you can point at).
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

// Lit: the sphere shows, in the given colour (cyan when pointing, amber while laying
// a wire, red if the pin has an error).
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
