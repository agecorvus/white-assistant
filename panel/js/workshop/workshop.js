// 3D workshop: parts, wires, validation and "show me how it connects" guides.
//
// It only listens to abstract events (grab, move, drop, turn, scale,
// point). Today MouseControls produces them; hands produce them too.

import * as THREE from "../../vendor/three.module.min.js";
import { createScene } from "./scene.js";
import { Exploded } from "./exploded.js";
import { ControlsMouse } from "./controls.js";
import { eventsMethods } from "./bench/events.js";
import { partsMethods } from "./bench/parts.js";
import { explodedMethods } from "./bench/exploded.js";
import { wiresMethods } from "./bench/wires.js";
import { projectMethods } from "./bench/project.js";
import { guideMethods } from "./bench/guide.js";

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
}

Object.assign(Workshop.prototype, eventsMethods, partsMethods, explodedMethods, wiresMethods, projectMethods, guideMethods);
