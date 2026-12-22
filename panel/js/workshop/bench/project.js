// Workshop: validation by the brain, saving and loading projects and captures.
import { highlightPin } from "../parts.js";

export const projectMethods = {
  // ---------- validation (done by the brain: a single implementation, with tests) ----------

  assembly() {
    const parts = {};
    for (const [id, g] of this.parts) if (!g.userData.kind.startsWith("model3d:")) parts[id] = g.userData.kind;
    return { parts, wires: this.wires.map((c) => [c.a, c.b]) };
  },

  // ---------- projects (saved in Obsidian) ----------

  // Complete assembly: position, rotation and scale of each part and colour of each wire.
  status() {
    const parts = {};
    for (const [id, g] of this.parts) {
      parts[id] = {
        kind: g.userData.kind,
        pos: [g.position.x, 0, g.position.z].map((n) => Math.round(n * 1000) / 1000),
        turn: Math.round(g.rotation.y * 10000) / 10000,
        scale: Math.round(g.scale.x * 1000) / 1000,
      };
    }
    return { parts, wires: this.wires.map((c) => [c.a, c.b, c.color]) };
  },

  // Rebuilds the scene from a saved state. Returns the parts no longer in the catalogue.
  load(status) {
    this.drain();
    const missed = [];
    for (const [id, p] of Object.entries(status.parts || {})) {
      if (p.kind.startsWith("model3d:")) {
        // Library models are loaded separately (they take a while).
        this.api(`/api/models3d/${p.kind.slice(9)}`).then((m) => this.addModel(m, id, p.pos))
          .then((g) => { g.rotation.y = p.turn || 0; g.scale.setScalar(p.scale || 1); })
          .catch(() => missed.push(p.kind));
        continue;
      }
      const g = this.addPart(p.kind, id, p.pos || [0, 0, 0]);
      if (!g) { missed.push(p.kind); continue; }
      g.rotation.y = p.turn || 0;
      g.scale.setScalar(p.scale || 1);
    }
    this.select(null);
    for (const [a, b, color] of status.wires || []) {
      if (this.sphere(a) && this.sphere(b)) this.addWire(a, b, color || "#ffffff");
    }
    this.updateWires();
    this.validate();
    return missed;
  },

  // Snapshot of the workshop (PNG, at most 960 px wide) for the Obsidian note.
  capture() {
    const { renderer, scene, camera } = this.e;
    renderer.render(scene, camera); // without preserveDrawingBuffer you must paint right before reading
    const origin = renderer.domElement;
    const k = Math.min(1, 960 / origin.width);
    const canvas = document.createElement("canvas");
    canvas.width = Math.round(origin.width * k);
    canvas.height = Math.round(origin.height * k);
    canvas.getContext("2d").drawImage(origin, 0, 0, canvas.width, canvas.height);
    return canvas.toDataURL("image/png");
  },

  async validate() {
    this.pinsBad.forEach((p) => highlightPin(p, false));
    this.pinsBad = [];
    if (!this.wires.length) return this.toProblems(null);
    const r = await this.api("/api/circuits/validate", { method: "POST", body: this.assembly() });
    // Wires touching a pin with an error: in red, to see at a glance what fails.
    const usingError = new Set(r.problems.filter((p) => p.level === "error").flatMap((p) => p.pins));
    for (const c of this.wires) {
      const bad = usingError.has(c.a) || usingError.has(c.b);
      c.mesh.material.color.set(bad ? "#ff2244" : c.color);
      c.mesh.material.emissive.set(bad ? "#ff2244" : c.color);
    }
    for (const prob of r.problems) {
      if (prob.level === "info") continue;
      for (const ref of prob.pins) {
        const esf = this.sphere(ref);
        if (esf) { highlightPin(esf, true, prob.level === "error" ? 0xff2244 : 0xffc857); this.pinsBad.push(esf); }
      }
    }
    // LED on if the assembly has no errors (visual effect).
    for (const g of this.parts.values()) {
      if (g.userData.light) g.userData.light.emissiveIntensity = r.ok && this.wires.length ? 1.4 : 0.25;
    }
    this.toProblems(r);
    return r;
  },
};
