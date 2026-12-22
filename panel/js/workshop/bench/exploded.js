// Workshop: exploded view by voice, removing parts and emptying the bench.
import * as THREE from "../../../vendor/three.module.min.js";

export const explodedMethods = {
  // ---------- exploded view by voice (the brain's "exploded" rule) ----------

  // Part an order refers to: the chosen one, else the last library model or the only one.
  partOfCommand() {
    if (this.selection) return this.selection;
    const all_of = [...this.parts.values()];
    return all_of.filter((p) => String(p.userData.kind).startsWith("model3d:")).pop() || (all_of.length === 1 ? all_of[0] : null);
  },

  async commandExploded({ action, what = "", value }) {
    if (action === "view") {   // camera: fixed views and zoom, without touching the parts
      if (what === "zoom_in" || what === "zoom_out") {
        this.e.zoom(what === "zoom_in" ? 1.5 : 1 / 1.5);
        return what === "zoom_in" ? "Zooming in." : "Zooming out.";
      }
      const names = { iso: "Isometric", up: "Top", front: "Front", right: "Side" };
      if (!names[what]) return "Which view: top, front, side or isometric?";
      this.e.view(what, this.selection || this.partOfCommand());
      return `${names[what]} view.`;
    }
    if (action === "scale_by" || action === "rotate" || action === "delete" || action === "move") {
      const p = this.selection || this.partOfCommand();
      if (!p) return "First tap the part you want to change.";
      this.select(p);
      if (action === "delete") {
        const n = p.userData.model?.name || p.name;
        this.removePart(p.name);
        return `Removed: ${n}.`;
      }
      if (action === "scale_by") {
        this.scale_by(Number(value) || 1);
        return `Done: it is now ${Math.round(p.scale.x * 100)}% of its size.`;
      }
      if (action === "move") {
        const u = (Number(value) || 2) * 0.1;   // 1 cm = 0.1 scene units
        const mov = { left: [-u, 0, 0], right: [u, 0, 0], up: [0, u, 0], down: [0, -u, 0], forward: [0, 0, u], back: [0, 0, -u] }[what];
        if (!mov) return "Which way do I move it: left, right, up, down, forward or back?";
        p.position.add(new THREE.Vector3(...mov));
        if (p.position.y < 0) p.position.y = 0;   // it does not sink into the table
        this.updateWires();
        return `Moved ${value ?? 2} cm ${what}.`;
      }
      const g = (Number(value) || 0) * Math.PI / 180;
      const axis = String(what || "y").toLowerCase();
      if (axis === "x") p.rotateX(g); else if (axis === "z") p.rotateZ(g); else p.rotateY(g);
      this.updateWires();
      return `Turned ${Math.abs(Number(value) || 0)}°${axis === "y" || !what ? "" : ` on the ${axis} axis`}.`;
    }
    const d = this.exploded;
    const part = this.selection || d.part || this.partOfCommand();
    if (!part) return "First choose a part in the workshop (click it) or bring a model from the library.";
    this.select(part);
    d.activate(part);
    const name = part.userData.model?.name || part.name;
    switch (action) {
      case "explode": {
        const n = d.portions(part).length;
        if (n < 2) return `${name} comes in a single piece: it cannot be taken apart.`;
        await d.explode(part, true);
        return `${name} opened into ${n} portions. Click one to see what it is; Del removes it.`;
      }
      case "mount":
        d.mount(part);
        return `${name} put back together.`;
      case "launch": {
        const n = d.launch(part);
        return n ? `I removed ${n} outer ${n === 1 ? "portion" : "portions"} to see inside.`
          : `I see nothing inside ${name}: the model is hollow or a single piece.`;
      }
      case "remove": {
        const portions = what ? d.search(part, what) : (d.chosen ? [d.chosen] : []);
        if (!portions.length) return what ? `I cannot find "${what}" in ${name}.` : "Click the portion you want to remove.";
        d.remove(portions);
        return `Removed: ${portions.length} ${portions.length === 1 ? "portion" : "portions"}${what ? ` of "${what}"` : ""}.`;
      }
      case "focus": {
        const portions = what ? d.search(part, what) : (d.chosen ? [d.chosen] : []);
        if (!portions.length) return what ? `I cannot find "${what}" in ${name}.` : "Click the portion you want to see on its own.";
        d.isolate(part, portions);
        if (portions.length === 1) d.light_up(portions[0]);
        return `Showing only ${portions.length === 1 ? d.name(portions[0]) : `${portions.length} portions of "${what}"`}. Say "put it back together" to see it whole.`;
      }
    }
    return "I cannot do that in the exploded view.";
  },

  // First free spot in rows in front of the scene, without overlapping other parts.
  gapFree(g) {
    const measurement = new THREE.Box3().setFromObject(g).getSize(new THREE.Vector3());
    const busy = [...this.parts.values()].map((p) => new THREE.Box3().setFromObject(p).expandByScalar(0.4));
    for (let row = 0; row < 8; row++) {
      for (let x = -8; x <= 8; x += 0.5) {
        const pos = new THREE.Vector3(x, 0, 5 + row * 3.5);
        const box = new THREE.Box3().setFromCenterAndSize(
          pos.clone().setY(measurement.y / 2), measurement);
        if (!busy.some((o) => o.intersectsBox(box))) return pos;
      }
    }
    return new THREE.Vector3(0, 0, 5);
  },

  removePart(id) {
    if (this.exploded.part?.name === id) this.exploded.deactivate();
    const g = this.parts.get(id);
    if (!g) return;
    this.wires.filter((c) => c.a.startsWith(id + ".") || c.b.startsWith(id + ".")).forEach((c) => this.removeWire(c));
    this.e.scene.remove(g);
    this.parts.delete(id);
    if (this.selection === g) this.select(null);
    this.validate();
  },

  drain() {
    for (const id of [...this.parts.keys()]) {
      const g = this.parts.get(id);
      this.e.scene.remove(g);
    }
    this.wires.forEach((c) => this.e.scene.remove(c.mesh));
    this.wires.forEach((c) => c.tips.forEach((p) => this.e.scene.remove(p)));
    this.parts.clear();
    this.wires = [];
    this.select(null);
    this.wireChosen = null;
    this.pinOrigin = null;
    this.pinsBad = [];
    this.toProblems(null);
  },
};
