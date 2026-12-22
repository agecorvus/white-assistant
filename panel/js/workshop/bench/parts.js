// Workshop: adding parts, models and photos, and moving them to another workshop.
import * as THREE from "../../../vendor/three.module.min.js";
import { createPart } from "../parts.js";

export const partsMethods = {
  // ---------- parts ----------

  addPart(kind, id, pos) {
    const model = this.catalog[kind];
    if (!model) return null;
    if (!id) {
      let n = 1;
      while (this.parts.has(`${kind}${n}`)) n++;
      id = `${kind}${n}`;
    }
    const g = createPart(model, id);
    if (pos) g.position.set(pos[0], pos[1], pos[2]);
    else g.position.copy(this.gapFree(g));
    this.e.scene.add(g);
    this.parts.set(id, g);
    this.select(g);
    // Part placed by hand (not when opening a project): the camera moves close to it.
    if (!pos) this.e.center(g);
    return g;
  },

  // Model from the 3D library (no pins): it moves, turns and stretches like any part.
  async addModel(m, id, pos) {
    const { loadModel } = await import("./loader.js");
    const body = await loadModel(m);
    if (!id) {
      let n = 1;
      while (this.parts.has(`model${n}`)) n++;
      id = `model${n}`;
    }
    const g = new THREE.Group();
    g.name = id;
    g.add(body);
    g.userData = { id, kind: `model3d:${m.id}`, isPart: true, pins: {}, sheet: m,
      model: { name: m.name, kind: `model3d:${m.id}`, category: "model3d", pins: [] } };
    if (pos) g.position.set(pos[0], pos[1], pos[2]);
    else g.position.copy(this.gapFree(g));
    this.e.scene.add(g);
    this.parts.set(id, g);
    this.select(g);
    this.e.center(g);
    return g;
  },

  // Photo or drawing turned into 3D (photo3d.js): one more object in the workshop.
  async addPhoto(file, mode) {
    const { modelSinceImage } = await import("./photo3d.js");
    const body = await modelSinceImage(file, mode);
    let n = 1;
    while (this.parts.has(`photo${n}`)) n++;
    const id = `photo${n}`;
    const g = new THREE.Group();
    g.name = id;
    g.add(body);
    const name = `${mode === "flat" ? "Flat" : "Relief"} of ${file.name || "photo"}`;
    g.userData = { id, kind: "photo3d", isPart: true, pins: {}, sheet: { name },
      model: { name, kind: "photo3d", category: "model3d", pins: [] } };
    g.position.copy(this.gapFree(g));
    this.e.scene.add(g);
    this.parts.set(id, g);
    this.select(g);
    this.e.center(g);
    return g;
  },

  // ---------- move parts to another workshop (desktop app) ----------

  // Just enough to rebuild the part in another workshop: kind, rotation and scale.
  export(parts) {
    return parts.map((g) => ({
      kind: g.userData.kind,
      turn: Math.round(g.rotation.y * 10000) / 10000,
      scale: Math.round(g.scale.x * 1000) / 1000,
    }));
  },

  // Places parts arriving from another workshop in free spots. Returns how many got in.
  async import_data(listing) {
    let placed = 0;
    for (const p of listing || []) {
      if (typeof p?.kind !== "string") continue;
      let g = null;
      try {
        if (p.kind.startsWith("model3d:")) g = await this.addModel(await this.api(`/api/models3d/${encodeURIComponent(p.kind.slice(9))}`));
        else g = this.addPart(p.kind);
      } catch { g = null; }
      if (!g) continue;
      g.rotation.y = Number(p.turn) || 0;
      g.scale.setScalar(Number(p.scale) || 1);
      placed++;
    }
    if (placed) { this.updateWires(); this.validate(); }
    return placed;
  },
};
