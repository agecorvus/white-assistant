// Workshop: wires between pins.
import * as THREE from "../../../vendor/three.module.min.js";
import { positionPin, highlightPin } from "../parts.js";
import { COLORS_SIGNAL, HEIGHT_TIP, geoTip, matTip } from "./shared.js";

export const wiresMethods = {
  // ---------- wires ----------

  sphere(ref) {
    const [id, pin] = ref.split(".");
    return this.parts.get(id)?.userData.pins[pin];
  },

  touchPin(pin) {
    const ref = `${pin.userData.part}.${pin.userData.pin}`;
    if (!this.pinOrigin) {
      this.pinOrigin = pin;
      highlightPin(pin, true, 0xffc857);
      this.toTrack(`Wire from ${ref}: tap another pin (Esc to cancel)`);
      return;
    }
    const origin = `${this.pinOrigin.userData.part}.${this.pinOrigin.userData.pin}`;
    highlightPin(this.pinOrigin, false);
    this.pinOrigin = null;
    if (origin !== ref) {
      this.addWire(origin, ref, this.wireColor(origin, ref));
      this.validate();
    }
  },

  cancelWire() {
    if (this.pinOrigin) highlightPin(this.pinOrigin, false);
    this.pinOrigin = null;
    this.toTrack("");
  },

  wireColor(a, b) {
    const kinds = [a, b].map((r) => this.sphere(r)?.userData.info.kind);
    if (kinds.includes("gnd")) return "#3a3a3c";
    if (kinds.includes("vcc") || kinds.includes("power")) return "#e53935";
    return COLORS_SIGNAL[this.signals++ % COLORS_SIGNAL.length];
  },

  // The wire leaves its dupont connector vertically and arcs to the other one.
  curve(a, b) {
    const up = new THREE.Vector3(0, HEIGHT_TIP, 0);
    const pa = positionPin(this.sphere(a)).add(up), pb = positionPin(this.sphere(b)).add(up);
    const upload = new THREE.Vector3(0, 0.35, 0);
    const middle = pa.clone().lerp(pb, 0.5);
    middle.y = Math.max(pa.y, pb.y) + 0.5 + pa.distanceTo(pb) * 0.12;
    return new THREE.CatmullRomCurve3([pa, pa.clone().add(upload), middle, pb.clone().add(upload), pb]);
  },

  placeTips(c) {
    [c.a, c.b].forEach((ref, i) => {
      const p = positionPin(this.sphere(ref));
      c.tips[i].position.set(p.x, p.y + HEIGHT_TIP / 2 - 0.02, p.z);
      c.tips[i].rotation.y = this.parts.get(ref.split(".")[0])?.rotation.y || 0;
    });
  },

  addWire(a, b, color = "#ffffff") {
    if (this.wires.some((c) => (c.a === a && c.b === b) || (c.a === b && c.b === a))) return null;
    const mesh = new THREE.Mesh(
      new THREE.TubeGeometry(this.curve(a, b), 48, 0.05, 10),
      new THREE.MeshStandardMaterial({ color, emissive: color, emissiveIntensity: 0.25, roughness: 0.45 }),
    );
    mesh.castShadow = true;
    this.e.scene.add(mesh);
    const tips = [0, 1].map(() => {
      const m = new THREE.Mesh(geoTip, matTip);
      m.castShadow = true;
      this.e.scene.add(m);
      return m;
    });
    const wire = { a, b, mesh, color, tips };
    mesh.userData.wire = wire;
    this.placeTips(wire);
    this.wires.push(wire);
    return wire;
  },

  removeWire(c) {
    this.e.scene.remove(c.mesh);
    c.tips.forEach((p) => this.e.scene.remove(p));
    c.mesh.geometry.dispose();
    this.wires = this.wires.filter((x) => x !== c);
    if (this.wireChosen === c) this.wireChosen = null;
  },

  removeWires() {
    [...this.wires].forEach((c) => this.removeWire(c));
    this.validate();
  },

  updateWires() {
    for (const c of this.wires) {
      c.mesh.geometry.dispose();
      c.mesh.geometry = new THREE.TubeGeometry(this.curve(c.a, c.b), 48, 0.05, 10);
      this.placeTips(c);
    }
    return true;
  },
};
