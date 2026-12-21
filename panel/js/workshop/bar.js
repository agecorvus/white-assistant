// Barra del taller: deshacer/rehacer ilimitado, vistas fijas (Iso, Arriba, Frente, Derecha), giro de 15°,
// medir, inspector de la pieza elegida y barra de estado (piezas, consumo, avisos).
// No toca la lógica del taller: lo observa. El historial guarda una foto de `taller.estado()` cada vez que cambia.

const MM = 10;          // 1 unidad de la escena = 10 mm (la rejilla de 0,127 son los 1,27 mm de medio paso de pin)
const MAX_HISTORY = 500;

function el(label, cls, text) {
  const e = document.createElement(label);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

export class BarWorkshop {
  constructor(workshop, { bar, status, inspector }) {
    this.workshop = workshop;
    this.THREE = workshop.e.THREE;
    this.past = [];
    this.future = [];
    this.current = JSON.stringify(workshop.status());
    this.restoring = false;
    this.measuring = false;
    this.pointMeasurement = null;
    this.result = null;      // último análisis del simulador (para consumo y avisos)
    this.lastSelection = undefined;

    this.buttons = {};
    this._buildBar(bar);
    this.statusThe = status;
    this.inspectorThe = inspector;
    this._buildInspector();
    this._shortcuts();
    this._measurement();
    let t = 0;
    workshop.e.eachFrame((ms) => {   // unas 4 veces por segundo basta
      if (ms - t < 250) return;
      t = ms;
      this._watch();
    });
    this.paintStatus();
  }

  // ---------- historial ----------

  _watch() {
    const t = this.workshop;
    if (t.grabbed) return;           // no se guarda a mitad de arrastre
    const now = JSON.stringify(t.status());
    if (!this.restoring && now !== this.current) {
      this.past.push(this.current);
      if (this.past.length > MAX_HISTORY) this.past.shift();
      this.future = [];
      this.current = now;
      this._buttonsHistory();
    }
    if (t.selection !== this.lastSelection) {
      this.lastSelection = t.selection;
      this.paintInspector();
    } else if (t.selection && this._turnVisible !== this._turnOf(t.selection)) {
      this.paintInspector();
    }
    this.paintStatus();
  }

  _ir(target) {
    this.restoring = true;
    this.workshop.load(JSON.parse(target));
    this.current = JSON.stringify(this.workshop.status());
    this.restoring = false;
    this._buttonsHistory();
    this.lastSelection = undefined;
  }

  undo() {
    if (!this.past.length) return this.workshop.toTrack("Nada que deshacer.");
    this.future.push(this.current);
    this._ir(this.past.pop());
    this.workshop.toTrack(`Deshecho (${this.past.length} pasos atrás disponibles).`);
  }

  redo() {
    if (!this.future.length) return this.workshop.toTrack("Nada que rehacer.");
    this.past.push(this.current);
    this._ir(this.future.pop());
    this.workshop.toTrack("Redone.");
  }

  _buttonsHistory() {
    this.buttons.undo.disabled = !this.past.length;
    this.buttons.redo.disabled = !this.future.length;
    this.buttons.undo.title = `Deshacer (Ctrl+Z) · ${this.past.length} pasos`;
    this.buttons.redo.title = `Rehacer (Ctrl+Y) · ${this.future.length} pasos`;
  }

  // ---------- barra ----------

  _buildBar(bar) {
    const group = (...bs) => {
      const g = el("div", "group-bar");
      g.append(...bs);
      bar.append(g);
    };
    const button = (key, text, title, action) => {
      const b = el("button", "button-bar", text);
      b.type = "button";
      b.title = title;
      b.addEventListener("click", action);
      this.buttons[key] = b;
      return b;
    };
    const t = this.workshop;
    group(button("undo", "↶ Deshacer", "Deshacer (Ctrl+Z)", () => this.undo()),
      button("redo", "↷ Rehacer", "Rehacer (Ctrl+Y)", () => this.redo()));
    group(...[["iso", "Iso"], ["up", "Up"], ["front", "Front"], ["right", "Right"]].map(([v, n]) =>
      button(v, n, `Vista ${n.toLowerCase()}`, () => t.e.view(v, t.selection || t.everything()))));
    group(button("center", "⌖ Centrar", "Centrar la cámara (F)", () => t.e.center(t.selection || t.everything())),
      button("more", "+", "ZoomIn", () => t.e.zoom(1.25)), button("less", "−", "ZoomOut", () => t.e.zoom(0.8)));
    group(button("left", "⟲ 15°", "Girar la pieza 15° a la izquierda", () => this.rotate(-15)),
      button("der", "⟳ 15°", "Girar la pieza 15° a la derecha", () => this.rotate(15)),
      button("dup", "⧉ Duplicar", "Duplicar la pieza (Ctrl+D)", () => t.selection && t.duplicate(t.selection)),
      button("erase", "🗑 Borrar", "Quitar la pieza (Supr)", () => t.selection && t.removePart(t.selection.name)));
    group(button("measure", "📏 Medir", "Medir entre dos puntos de la mesa (clic, clic)", () => this.toggleMeasurement()),
      button("photo", "📷 Captura", "Guardar una foto del taller", () => this.capture()));
    this._buttonsHistory();
  }

  rotate(degrees) {
    const t = this.workshop;
    if (!t.selection) return t.toTrack("Elige primero una pieza.");
    t.selection.rotateY((degrees * Math.PI) / 180);
    t.updateWires();
  }

  capture() {
    const t = this.workshop;
    const a = el("a");
    a.href = t.capture();
    a.download = `workshop-${new Date().toISOString().slice(0, 19).replace(/[:T]/g, "-")}.png`;
    a.click();
  }

  // ---------- medir ----------

  toggleMeasurement(force) {
    this.measuring = force ?? !this.measuring;
    this.buttons.measure.classList.toggle("active", this.measuring);
    this.workshop.canvas.style.cursor = this.measuring ? "crosshair" : "";
    this.pointMeasurement = null;
    if (!this.measuring) this._removeRule();
    else this.workshop.toTrack("Medir: haz clic en un punto de la mesa y luego en otro. Esc termina.");
  }

  _measurement() {
    const t = this.workshop;
    t.canvas.addEventListener("pointerdown", (ev) => {
      if (!this.measuring || ev.button !== 0) return;
      ev.stopImmediatePropagation();
      ev.preventDefault();
      const r = t.canvas.getBoundingClientRect();
      const p = new this.THREE.Vector3();
      t.jot({ x: (ev.clientX - r.left) / r.width, y: (ev.clientY - r.top) / r.height }).ray.intersectPlane(t.flat, p);
      if (!this.pointMeasurement) {
        this._removeRule();
        this.pointMeasurement = p;
        return;
      }
      this._drawRule(this.pointMeasurement, p);
      this.pointMeasurement = null;
    }, true);
  }

  _removeRule() {
    if (this.rule) {
      this.workshop.e.scene.remove(this.rule);
      this.rule.traverse((o) => { o.geometry?.dispose(); o.material?.map?.dispose(); o.material?.dispose(); });
      this.rule = null;
    }
  }

  _drawRule(a, b) {
    const T = this.THREE;
    const mm = a.distanceTo(b) * MM;
    const dx = Math.abs(a.x - b.x) * MM, dz = Math.abs(a.z - b.z) * MM;
    const text = `${mm.toFixed(1)} mm  (Δx ${dx.toFixed(1)} · Δy ${dz.toFixed(1)})`;
    const g = new T.Group();
    const points = [a.clone().setY(0.05), b.clone().setY(0.05)];
    g.add(new T.Line(new T.BufferGeometry().setFromPoints(points), new T.LineBasicMaterial({ color: 0xffd166, depthTest: false })));
    for (const p of points) {
      const orb = new T.Mesh(new T.SphereGeometry(0.06, 12, 8), new T.MeshBasicMaterial({ color: 0xffd166, depthTest: false }));
      orb.position.copy(p);
      g.add(orb);
    }
    const canvas = document.createElement("canvas");
    canvas.width = 512; canvas.height = 80;
    const c = canvas.getContext("2d");
    c.fillStyle = "rgba(6,12,20,.85)"; c.fillRect(0, 0, 512, 80);
    c.fillStyle = "#ffd166"; c.font = "bold 34px monospace"; c.textAlign = "center"; c.textBaseline = "middle";
    c.fillText(`${mm.toFixed(1)} mm`, 256, 40);
    const label = new T.Sprite(new T.SpriteMaterial({ map: new T.CanvasTexture(canvas), depthTest: false }));
    label.scale.set(2.4, 0.375, 1);
    label.position.copy(a.clone().add(b).multiplyScalar(0.5)).setY(0.6);
    g.add(label);
    g.renderOrder = 999;
    this.rule = g;
    this.workshop.e.scene.add(g);
    this.workshop.toTrack(`Distancia: ${text}`);
  }

  // ---------- inspector ----------

  _turnOf(g) { return Math.round(((g.rotation.y * 180) / Math.PI) % 360 * 10) / 10; }

  _buildInspector() {
    const cont = this.inspectorThe;
    this.fields = {};
    this.title = el("p", "inspector-title", "Elige una pieza para cambiarla.");
    cont.append(this.title);
    const row = (key, label, step, apply) => {
      const l = el("label", "field-inspector");
      l.append(el("span", "", label));
      const i = el("input");
      Object.assign(i, { type: "number", step: String(step) });
      i.addEventListener("change", () => {
        const g = this.workshop.selection;
        const v = parseFloat(i.value);
        if (!g || Number.isNaN(v)) return;
        apply(g, v);
        this.workshop.updateWires();
        this.workshop.validate?.();
      });
      l.append(i);
      cont.append(l);
      this.fields[key] = i;
    };
    row("x", "X (mm)", 1.27, (g, v) => { g.position.x = v / MM; });
    row("z", "Y (mm)", 1.27, (g, v) => { g.position.z = v / MM; });
    row("turn", "Girar (°)", 15, (g, v) => { g.rotation.y = (v * Math.PI) / 180; });
    row("scale", "Tamaño (×)", 0.1, (g, v) => { g.scale.setScalar(Math.min(20, Math.max(0.1, v))); });
    this.infoPart = el("p", "dim");
    cont.append(this.infoPart);
    for (const c of Object.values(this.fields)) c.disabled = true;
  }

  paintInspector() {
    const g = this.workshop.selection;
    for (const c of Object.values(this.fields)) c.disabled = !g;
    if (!g) {
      this.title.textContent = "Elige una pieza para cambiarla.";
      this.infoPart.textContent = "";
      for (const c of Object.values(this.fields)) c.value = "";
      return;
    }
    const m = g.userData.model || {};
    this.title.textContent = `${g.name} · ${m.name || g.userData.kind}`;
    this._turnVisible = this._turnOf(g);
    this.fields.x.value = (g.position.x * MM).toFixed(2);
    this.fields.z.value = (g.position.z * MM).toFixed(2);
    this.fields.turn.value = this._turnVisible;
    this.fields.scale.value = g.scale.x.toFixed(2);
    this.infoPart.textContent = [m.fn, m.voltage ? `${m.voltage} V` : "", m.consumption_ma ? `≈ ${m.consumption_ma} mA` : "",
      m.price != null ? `${m.price.toFixed(2)} €` : ""]
      .filter(Boolean).join(" · ");
  }

  // ---------- estado ----------

  analysis(r) {   // lo llama el panel cuando el simulador responde
    this.result = r;
    this.paintStatus();
  }

  paintStatus() {
    const t = this.workshop;
    const r = this.result;
    const problems = r?.problems?.filter((p) => p.level !== "info") || [];
    const ma = (r?.currents || []).reduce((s, c) => s + (c.ma || 0), 0);
    let total = 0;
    for (const g of t.parts.values()) total += g.userData?.model?.price || 0;
    const portions = [
      `Unidades mm`, `Piezas ${t.parts.size}`, `Cables ${t.wires.length}`,
      t.selection ? `Elegida: ${t.selection.name}` : "Nada elegido",
      ma ? `≈ ${Math.round(ma)} mA` : "",
      total ? `Total ≈ ${total.toFixed(2)} €` : "",
      problems.length ? `⚠ ${problems.length} ${problems.length === 1 ? "problem" : "problems"}` : (r ? "✔ sin problemas" : ""),
      this.pointMeasurement ? "Midiendo…" : "",
    ].filter(Boolean);
    const text = portions.join("  ·  ");
    if (this.statusThe.textContent !== text) this.statusThe.textContent = text;
  }

  // ---------- atajos ----------

  _shortcuts() {
    window.addEventListener("keydown", (ev) => {
      if (ev.target instanceof HTMLInputElement || ev.target instanceof HTMLTextAreaElement || !this.workshop.canvas.offsetParent) return;
      const keycap = ev.key.toLowerCase();
      const ctrl = ev.ctrlKey || ev.metaKey;
      if (ctrl && keycap === "z") { ev.preventDefault(); return void (ev.shiftKey ? this.redo() : this.undo()); }
      if (ctrl && keycap === "y") { ev.preventDefault(); return void this.redo(); }
      if (ev.key === "Escape" && this.measuring) this.toggleMeasurement(false);
      if (!ctrl && keycap === "m") this.toggleMeasurement();
      if (!ctrl && ["1", "2", "3", "4"].includes(keycap)) {
        this.workshop.e.view(["iso", "up", "front", "right"][Number(keycap) - 1], this.workshop.selection || this.workshop.everything());
      }
    });
  }
}
