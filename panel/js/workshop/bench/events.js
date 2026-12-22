// Workshop: abstract events (mouse or hands): grab, move, drop, scale, point and select.
import * as THREE from "../../../vendor/three.module.min.js";
import { highlightPin } from "../parts.js";
import { visible } from "../exploded.js";

export const eventsMethods = {
  // ---------- abstract events (mouse or hands) ----------

  receive(ev) {
    if (this.animating) return;
    switch (ev.event) {
      case "grab": return this.grab(ev);
      case "move": return this.move(ev);
      case "drop": return this.drop();
      case "rotate": return this.selection && this.selection.rotateY(ev.angle) && this.updateWires();
      case "scale_by": return this.scale_by(ev.factor);
      case "pinch": return this.selection ? this.scale_by(ev.factor) : this.e.zoom(ev.factor);
      case "double": return this.doubleTap(ev);
      case "point_at": return this.point_at(ev);
    }
  },

  jot({ x, y }) {
    this.ray.setFromCamera(new THREE.Vector2(x * 2 - 1, -(y * 2 - 1)), this.e.camera);
    return this.ray;
  },

  impact({ x, y }) {
    const objects = [...this.parts.values(), ...this.wires.map((c) => c.mesh)];
    const hits = this.jot({ x, y }).intersectObjects(objects, true);
    for (const h of hits) {
      if (!visible(h.object)) continue;    // portions removed in the exploded view
      if (h.object.userData.isPin) return { pin: h.object };
      if (h.object.userData.wire) return { wire: h.object.userData.wire };
      let o = h.object;
      while (o && !o.userData.isPart) o = o.parent;
      if (o) return { part: o, point: h.point, object: h.object };
    }
    return {};
  },

  grab(ev) {
    const { pin, part, point, wire, object } = this.impact(ev);
    this.chooseWire(null);
    if (this.exploded.part && part === this.exploded.part) return void this.exploded.choose(object);
    if (pin) return this.touchPin(pin);
    if (wire) return this.chooseWire(wire);
    if (!part) this.select(null);
    if (part) {
      this.grabbed = part;
      this.select(part);
      this.phase_shift = part.position.clone().sub(new THREE.Vector3(point.x, 0, point.z));
      part.position.y = 0.3; // lifts a little when grabbed
      this.updateWires();
    }
  },

  move(ev) {
    if (!this.grabbed) return this.point_at(ev);
    const p = new THREE.Vector3();
    if (this.jot(ev).ray.intersectPlane(this.flat, p)) {
      p.add(this.phase_shift);
      // Snaps to the 1.27 mm grid (half a pin step): that way the pins fit the breadboard's.
      const grid = 0.127;
      this.grabbed.position.set(Math.round(p.x / grid) * grid, 0.3, Math.round(p.z / grid) * grid);
      this.updateWires();
    }
  },

  drop() {
    if (!this.grabbed) return;
    this.grabbed.position.y = 0;
    this.grabbed = null;
    this.updateWires();
  },

  // Double tap on a part: enlarges it; another double tap returns it to its size.
  doubleTap(ev) {
    const { part } = this.impact(ev);
    if (!part) return this.e.center(this.e.scene);
    this.select(part);
    const big = part.userData.sizeBefore;
    if (big) { part.scale.setScalar(big); part.userData.sizeBefore = null; }
    else { part.userData.sizeBefore = part.scale.x; part.scale.setScalar(Math.min(20, part.scale.x * 1.8)); }
    this.updateWires();
  },

  scale_by(factor) {
    const s = this.selection;
    if (!s) return;
    const fresh = Math.min(20, Math.max(0.05, s.scale.x * factor));
    s.scale.setScalar(fresh);
    this.updateWires();
  },

  point_at(ev) {
    const { pin, part, wire } = this.impact(ev);
    if (!pin) this.canvas.style.cursor = part ? "grab" : wire ? "pointer" : "default";
    if (pin === this.pinPointed) return;
    if (this.pinPointed && this.pinPointed !== this.pinOrigin && !this.pinsBad.includes(this.pinPointed)) {
      highlightPin(this.pinPointed, false);
    }
    this.pinPointed = pin || null;
    if (pin) this.canvas.style.cursor = "crosshair";
    if (pin) {
      highlightPin(pin, true);
      const i = pin.userData.info;
      const traits = [i.volts && `${i.volts} V`, i.pwm && "PWM", i.adc && "ADC", i.only_input && "input only"].filter(Boolean);
      this.toTrack(`${pin.userData.part} · ${i.name} (${i.kind}${traits.length ? ", " + traits.join(", ") : ""})`);
    } else {
      this.toTrack("");
    }
  },

  select(part) {
    this.selection = part;
    this.frame.visible = !!part;
    if (part) {
      this.frame.setFromObject(part);
      this.toTrack(`${part.name} · ${part.userData.model.name} — R turns 90°, X takes it apart, Ctrl+D duplicates, Del removes it, F centres it`);
    }
  },

  chooseWire(wire) {
    if (this.wireChosen) this.wireChosen.mesh.material.emissiveIntensity = 0.25;
    this.wireChosen = wire;
    if (wire) {
      wire.mesh.material.emissiveIntensity = 1.2;
      this.toTrack(`Wire ${wire.a} → ${wire.b}: Del removes it`);
    }
  },
};
