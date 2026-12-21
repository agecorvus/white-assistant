// 3D workshop: parts, wires, validation and "show me how it connects" guides.
//
// It only listens to abstract events (grab, move, drop, turn, scale,
// point). Today MouseControls produces them; hands produce them too.

import * as THREE from "../../vendor/three.module.min.js";
import { createScene } from "./scene.js";
import { createPart, positionPin, highlightPin } from "./parts.js";
import { Exploded, visible } from "./exploded.js";
import { ControlsMouse } from "./controls.js";

const wait = (ms) => new Promise((r) => setTimeout(r, ms));

// Wire colours as in real life: red to power, black to GND and
// the rest, a different one each time to tell the signals apart.
const COLORS_SIGNAL = ["#ffd23f", "#3ddc84", "#2f8bff", "#ff8c1a", "#b06bff", "#ffffff", "#f2f2f2"];
const HEIGHT_TIP = 0.55; // dupont connector at each end of the wire
const geoTip = new THREE.BoxGeometry(0.24, HEIGHT_TIP, 0.24);
const matTip = new THREE.MeshStandardMaterial({ color: 0x18181a, roughness: 0.6 });

export class Workshop {
  constructor(canvas, api, { toMessage, toProblems, toTrack } = {}) {
    this.canvas = canvas;
    this.api = api;
    this.toMessage = toMessage || (() => {});
    this.toProblems = toProblems || (() => {});
    this.toTrack = toTrack || (() => {});
    this.e = createScene(canvas);
    this.parts = new Map();   // id → Group
    this.wires = [];          // {a, b, malla, color}
    this.catalog = {};
    this.grabbed = null;        // part being dragged
    this.selection = null;     // last part touched (to turn and scale)
    this.pinOrigin = null;     // first end of a wire in progress
    this.pinPointed = null;
    this.pinsBad = [];
    this.ray = new THREE.Raycaster();
    this.flat = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);
    this.animating = false;
    this.wireChosen = null;  // touched wire (Del removes it)
    this.signals = 0;          // to keep changing the colour of signal wires
    this.exploded = new Exploded(this);   // look inside, remove and isolate portions

    // Cyan frame around the chosen part.
    this.frame = new THREE.BoxHelper(new THREE.Object3D(), 0xffffff);
    this.frame.material.transparent = true;
    this.frame.material.opacity = 0.7;
    this.frame.visible = false;
    this.e.scene.add(this.frame);
    this.e.eachFrame(() => { if (this.selection && this.frame.visible) this.frame.setFromObject(this.selection); });

    this.controls = new ControlsMouse(canvas);
    this.controls.addEventListener("event", (ev) => this.receive(ev.detail));
    canvas.addEventListener("dblclick", (ev) => {
      const r = canvas.getBoundingClientRect();
      const { part } = this.impact({ x: (ev.clientX - r.left) / r.width, y: (ev.clientY - r.top) / r.height });
      this.e.center(part || this.everything());
    });
    canvas.addEventListener("mousedown", (ev) => { if (ev.button === 1) ev.preventDefault(); }); // no autoscroll
    window.addEventListener("keydown", (ev) => {
      if (ev.target instanceof HTMLInputElement || ev.target instanceof HTMLTextAreaElement || !canvas.offsetParent) return;
      const keycap = ev.key.toLowerCase();
      const d = this.exploded;
      if (d.part) {                       // exploded mode: the keys act on the portions
        if ((ev.key === "Delete" || ev.key === "Backspace") && d.chosen) return void d.remove([d.chosen]);
        if (keycap === "i" && d.chosen) return void d.isolate(d.part, [d.chosen]);
        if (keycap === "o") return void d.explode(d.part);
        if (keycap === "a") return void d.mount(d.part);
        if (ev.key === "Escape" || keycap === "x") { d.deactivate(); return void this.select(null); }
      }
      if (keycap === "x" && this.selection) return void d.activate(this.selection);
      if (ev.key === "Delete" || ev.key === "Backspace") {
        if (this.wireChosen) { this.removeWire(this.wireChosen); this.wireChosen = null; this.validate(); }
        else if (this.selection) this.removePart(this.selection.name);
      } else if (ev.key === "Escape") {
        this.cancelWire();
        this.select(null);
      } else if (keycap === "r" && this.selection) {
        this.selection.rotateY(ev.shiftKey ? -Math.PI / 2 : Math.PI / 2);
        this.updateWires();
      } else if (keycap === "f") {
        this.e.center(this.selection || this.everything());
      } else if (keycap === "d" && (ev.ctrlKey || ev.metaKey) && this.selection) {
        ev.preventDefault();
        this.duplicate(this.selection);
      }
    });
  }

  // Temporary group with all the parts (to centre the camera on the assembly).
  everything() {
    const g = new THREE.Group();
    const box = new THREE.Box3();
    for (const p of this.parts.values()) box.expandByObject(p);
    if (box.isEmpty()) return g;
    const tam = box.getSize(new THREE.Vector3());
    const m = new THREE.Mesh(new THREE.BoxGeometry(tam.x, tam.y, tam.z));
    m.position.copy(box.getCenter(new THREE.Vector3()));
    g.add(m);
    return g;
  }

  duplicate(part) {
    const backup = this.addPart(part.userData.kind);
    if (!backup) return;
    backup.rotation.y = part.rotation.y;
    backup.scale.copy(part.scale);
    backup.position.set(part.position.x + 1.5, 0, part.position.z + 1.5);
    this.toTrack(`Copy: ${backup.name}`);
  }

  async begin() {
    const listing = await this.api("/api/circuits/catalog");
    for (const m of listing) this.catalog[m.kind] = m;
    return listing;
  }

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
  }

  jot({ x, y }) {
    this.ray.setFromCamera(new THREE.Vector2(x * 2 - 1, -(y * 2 - 1)), this.e.camera);
    return this.ray;
  }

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
  }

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
  }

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
  }

  drop() {
    if (!this.grabbed) return;
    this.grabbed.position.y = 0;
    this.grabbed = null;
    this.updateWires();
  }

  // Double tap on a part: enlarges it; another double tap returns it to its size.
  doubleTap(ev) {
    const { part } = this.impact(ev);
    if (!part) return this.e.center(this.e.scene);
    this.select(part);
    const big = part.userData.sizeBefore;
    if (big) { part.scale.setScalar(big); part.userData.sizeBefore = null; }
    else { part.userData.sizeBefore = part.scale.x; part.scale.setScalar(Math.min(20, part.scale.x * 1.8)); }
    this.updateWires();
  }

  scale_by(factor) {
    const s = this.selection;
    if (!s) return;
    const fresh = Math.min(20, Math.max(0.05, s.scale.x * factor));
    s.scale.setScalar(fresh);
    this.updateWires();
  }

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
  }

  select(part) {
    this.selection = part;
    this.frame.visible = !!part;
    if (part) {
      this.frame.setFromObject(part);
      this.toTrack(`${part.name} · ${part.userData.model.name} — R turns 90°, X takes it apart, Ctrl+D duplicates, Del removes it, F centres it`);
    }
  }

  chooseWire(wire) {
    if (this.wireChosen) this.wireChosen.mesh.material.emissiveIntensity = 0.25;
    this.wireChosen = wire;
    if (wire) {
      wire.mesh.material.emissiveIntensity = 1.2;
      this.toTrack(`Wire ${wire.a} → ${wire.b}: Del removes it`);
    }
  }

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
  }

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
  }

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
  }

  // ---------- move parts to another workshop (desktop app) ----------

  // Just enough to rebuild the part in another workshop: kind, rotation and scale.
  export(parts) {
    return parts.map((g) => ({
      kind: g.userData.kind,
      turn: Math.round(g.rotation.y * 10000) / 10000,
      scale: Math.round(g.scale.x * 1000) / 1000,
    }));
  }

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
  }

  // ---------- exploded view by voice (the brain's "exploded" rule) ----------

  // Part an order refers to: the chosen one, else the last library model or the only one.
  partOfCommand() {
    if (this.selection) return this.selection;
    const all_of = [...this.parts.values()];
    return all_of.filter((p) => String(p.userData.kind).startsWith("model3d:")).pop() || (all_of.length === 1 ? all_of[0] : null);
  }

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
  }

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
  }

  removePart(id) {
    if (this.exploded.part?.name === id) this.exploded.deactivate();
    const g = this.parts.get(id);
    if (!g) return;
    this.wires.filter((c) => c.a.startsWith(id + ".") || c.b.startsWith(id + ".")).forEach((c) => this.removeWire(c));
    this.e.scene.remove(g);
    this.parts.delete(id);
    if (this.selection === g) this.select(null);
    this.validate();
  }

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
  }

  // ---------- wires ----------

  sphere(ref) {
    const [id, pin] = ref.split(".");
    return this.parts.get(id)?.userData.pins[pin];
  }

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
  }

  cancelWire() {
    if (this.pinOrigin) highlightPin(this.pinOrigin, false);
    this.pinOrigin = null;
    this.toTrack("");
  }

  wireColor(a, b) {
    const kinds = [a, b].map((r) => this.sphere(r)?.userData.info.kind);
    if (kinds.includes("gnd")) return "#3a3a3c";
    if (kinds.includes("vcc") || kinds.includes("power")) return "#e53935";
    return COLORS_SIGNAL[this.signals++ % COLORS_SIGNAL.length];
  }

  // The wire leaves its dupont connector vertically and arcs to the other one.
  curve(a, b) {
    const up = new THREE.Vector3(0, HEIGHT_TIP, 0);
    const pa = positionPin(this.sphere(a)).add(up), pb = positionPin(this.sphere(b)).add(up);
    const upload = new THREE.Vector3(0, 0.35, 0);
    const middle = pa.clone().lerp(pb, 0.5);
    middle.y = Math.max(pa.y, pb.y) + 0.5 + pa.distanceTo(pb) * 0.12;
    return new THREE.CatmullRomCurve3([pa, pa.clone().add(upload), middle, pb.clone().add(upload), pb]);
  }

  placeTips(c) {
    [c.a, c.b].forEach((ref, i) => {
      const p = positionPin(this.sphere(ref));
      c.tips[i].position.set(p.x, p.y + HEIGHT_TIP / 2 - 0.02, p.z);
      c.tips[i].rotation.y = this.parts.get(ref.split(".")[0])?.rotation.y || 0;
    });
  }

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
  }

  removeWire(c) {
    this.e.scene.remove(c.mesh);
    c.tips.forEach((p) => this.e.scene.remove(p));
    c.mesh.geometry.dispose();
    this.wires = this.wires.filter((x) => x !== c);
    if (this.wireChosen === c) this.wireChosen = null;
  }

  removeWires() {
    [...this.wires].forEach((c) => this.removeWire(c));
    this.validate();
  }

  updateWires() {
    for (const c of this.wires) {
      c.mesh.geometry.dispose();
      c.mesh.geometry = new THREE.TubeGeometry(this.curve(c.a, c.b), 48, 0.05, 10);
      this.placeTips(c);
    }
    return true;
  }

  // ---------- validation (done by the brain: a single implementation, with tests) ----------

  assembly() {
    const parts = {};
    for (const [id, g] of this.parts) if (!g.userData.kind.startsWith("model3d:")) parts[id] = g.userData.kind;
    return { parts, wires: this.wires.map((c) => [c.a, c.b]) };
  }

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
  }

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
  }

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
  }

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
  }

  // ---------- animated guide ----------

  async teach(name) {
    if (this.animating) return;
    const g = await this.api(`/api/circuits/guides/${encodeURIComponent(name)}`);
    this.drain();
    this.animating = true;
    this.toMessage(`Let me show you: ${g.title}.`);
    try {
      for (const p of g.parts) {
        const part = this.addPart(p.kind, p.id, [p.pos[0], 6, p.pos[2]]);
        await this.animate(450, (t) => { part.position.y = 6 * (1 - t) * (1 - t); this.updateWires(); });
      }
      for (const [i, step] of g.steps.entries()) {
        const [a, b] = step.wire;
        const ea = this.sphere(a), eb = this.sphere(b);
        highlightPin(ea, true); highlightPin(eb, true);
        this.toMessage(`Step ${i + 1}: ${step.text}`);
        const wire = this.addWire(a, b, step.color);
        const total = wire.mesh.geometry.index.count;
        await this.animate(900, (t) => wire.mesh.geometry.setDrawRange(0, Math.floor(total * t)));
        wire.mesh.geometry.setDrawRange(0, Infinity);
        await wait(1300);
        highlightPin(ea, false); highlightPin(eb, false);
      }
      if (g.code) this.toMessage(`Done, boss. I leave the example code in the chat.\n${g.code}`);
    } finally {
      this.animating = false;
    }
    return this.validate();
  }

  animate(ms, step) {
    return new Promise((end) => {
      const ini = performance.now();
      const task = (now) => {
        const t = Math.min(1, (now - ini) / ms);
        step(t);
        if (t >= 1) { this.e.removeTask(task); end(); }
      };
      this.e.eachFrame(task);
    });
  }

  // ---------- shopping list ----------

  listingPurchase() {
    const account = {};
    for (const g of this.parts.values()) {
      const name = g.userData.model.name;
      account[name] = (account[name] || 0) + 1;
    }
    if (this.wires.length) account["Male-to-male dupont wires"] = this.wires.length;
    return Object.entries(account).map(([name, n]) => ({
      name, n,
      link: `https://www.google.com/search?tbm=shop&q=${encodeURIComponent(name)}`,
    }));
  }
}
