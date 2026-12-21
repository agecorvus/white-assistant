// Visión de objetos de White (fase 3). Todo en el navegador: ObjectDetector de MediaPipe con
// el modelo EfficientDet-Lite0 local (sin CDN). La imagen no sale de este navegador y no se guarda.
// La lógica pura (traducir, seguir objetos, describir, localizar) va exportada y tiene pruebas.

const PATH = "./vendor/mediapipe/";

// Clases COCO más útiles en una casa → español (singular, plural).
export const NAMES = {
  person: ["persona", "personas"], "cell phone": ["móvil", "móviles"], laptop: ["portátil", "portátiles"],
  keyboard: ["keyboard", "teclados"], mouse: ["ratón", "ratones"], tv: ["tele", "teles"], remote: ["remote", "mandos"],
  cup: ["taza", "tazas"], bottle: ["botella", "botellas"], book: ["libro", "libros"], chair: ["silla", "sillas"],
  couch: ["sofá", "sofás"], bed: ["bed", "camas"], "dining table": ["table_top", "mesas"], clock: ["clock", "relojes"],
  scissors: ["tijeras", "tijeras"], backpack: ["mochila", "mochilas"], umbrella: ["umbrella", "umbrella"],
  cat: ["gato", "gatos"], dog: ["perro", "perros"], bowl: ["cuenco", "cuencos"], vase: ["jarrón", "jarrones"],
  "potted plant": ["floor", "floors"], toothbrush: ["cepillo de dientes", "cepillos de dientes"],
  handbag: ["bolso", "bolsos"], knife: ["cuchillo", "cuchillos"], fork: ["tenedor", "tenedores"], spoon: ["cuchara", "cucharas"],
  oven: ["horno", "hornos"], microwave: ["microondas", "microondas"], refrigerator: ["nevera", "neveras"], sink: ["fregadero", "fregaderos"],
};
// Palabras que dice el usuario → clase COCO.
const SYNONYMS = {
  "cell phone": ["mobile", "telefono", "smartphone", "celular"], laptop: ["portable", "ordenador", "laptop"],
  keyboard: ["keyboard"], mouse: ["mouse"], tv: ["tele", "television", "monitor", "screen"], remote: ["remote"],
  cup: ["taza", "vaso"], bottle: ["botella"], book: ["libro"], scissors: ["tijeras"], backpack: ["mochila"],
  clock: ["clock"], person: ["persona"], cat: ["gato"], dog: ["perro"], handbag: ["bolso"], umbrella: ["umbrella"],
};
const withoutAccents = (s) => s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

export function name(cls, n = 1) {
  const par = NAMES[cls];
  return par ? par[n === 1 ? 0 : 1] : cls;
}

/** Clase COCO a la que se refiere una palabra del usuario, o null. */
export function clsOfWord(word) {
  const p = withoutAccents(word || "");
  for (const [cls, listing] of Object.entries(SYNONYMS)) if (listing.includes(p)) return cls;
  for (const [cls, [s]] of Object.entries(NAMES)) if (withoutAccents(s) === p) return cls;
  return null;
}

const iou = (a, b) => {
  const x1 = Math.max(a.x, b.x), y1 = Math.max(a.y, b.y);
  const x2 = Math.min(a.x + a.w, b.x + b.w), y2 = Math.min(a.y + a.h, b.y + b.h);
  const inter = Math.max(0, x2 - x1) * Math.max(0, y2 - y1);
  const union = a.w * a.h + b.w * b.h - inter;
  return union > 0 ? inter / union : 0;
};

/** Seguimiento simple: cada detección hereda el id de la pista previa de su clase con más solape. */
export class Follower {
  constructor({ threshold = 0.3, lost = 8 } = {}) { this.threshold = threshold; this.lost = lost; this.tracks = []; this.following = 1; }
  update(detections) {
    const free = new Set(this.tracks);
    const output = [];
    for (const d of detections) {
      let best = null, bestIou = this.threshold;
      for (const p of free) {
        if (p.cls !== d.cls) continue;
        const v = iou(p, d);
        if (v > bestIou) { best = p; bestIou = v; }
      }
      if (best) { free.delete(best); Object.assign(best, d, { seen: best.seen + 1, withoutSee: 0 }); output.push(best); }
      else { const p = { ...d, id: this.following++, seen: 1, withoutSee: 0 }; this.tracks.push(p); output.push(p); }
    }
    for (const p of free) p.withoutSee++;
    this.tracks = this.tracks.filter((p) => p.withoutSee <= this.lost);
    return output;
  }
}

/** Posición en palabras de una caja (coordenadas normalizadas 0-1; espejo = imagen como en un espejo). */
export function position(c, mirror = false) {
  let cx = c.x + c.w / 2; const cy = c.y + c.h / 2;
  if (mirror) cx = 1 - cx;   // el vídeo se ve en espejo: izquierda de la pantalla = izquierda de Sam
  const h = cx < 0.34 ? "a la izquierda" : cx > 0.66 ? "a la derecha" : "en el centro";
  const v = cy < 0.34 ? "up" : cy > 0.66 ? "down" : "";
  return v ? `${h}, ${v}` : h;
}

/** «Veo una persona y dos tazas.» */
export function describe(objects) {
  if (!objects.length) return "Ahora mismo no distingo ningún objeto.";
  const account = {};
  for (const o of objects) account[o.cls] = (account[o.cls] || 0) + 1;
  const chunks = Object.entries(account).map(([c, n]) => (n === 1 ? `${/a$/.test(name(c)) ? "one" : "un"} ${name(c)}` : `${n} ${name(c, n)}`));
  const listing = chunks.length > 1 ? `${chunks.slice(0, -1).join(", ")} y ${chunks.at(-1)}` : chunks[0];
  return `Veo ${listing}.`;
}

/** «Tu móvil está a la derecha, arriba.» */
export function locate(objects, word, mirror = false) {
  const cls = clsOfWord(word);
  if (!cls) return `No sé reconocer «${word}» todavía.`;
  const has = objects.filter((o) => o.cls === cls);
  if (!has.length) return `No veo ${name(cls) === "tele" ? "la tele" : "tu " + name(cls)} ahora mismo.`;
  if (has.length === 1) return `Tu ${name(cls)} está ${position(has[0], mirror)}.`;
  return `Veo ${has.length} ${name(cls, 2)}: ${has.map((o) => position(o, mirror)).join("; ")}.`;
}

/** Si el texto es una pregunta de visión, devuelve la respuesta; si no, null. */
export function reply(text, objects, mirror = false) {
  const t = withoutAccents(text);
  if (/\bque (ves|estas viendo|hay a tu alrededor)\b/.test(t) || /\bmira (a tu alrededor|que hay)\b/.test(t)) return describe(objects);
  const m = t.match(/\bdonde (esta|estan|tengo|dejo|he dejado)\s+(?:mi|mis|el|la|los|las)\s+([a-zñ]+)/);
  if (m) return locate(objects, m[2], mirror);
  return null;
}

export class Vision {
  constructor({ video, canvas, toStatus, toObjects, threshold = 0.4 }) {
    Object.assign(this, { video, canvas, toStatus: toStatus || (() => {}), toObjects: toObjects || (() => {}), threshold });
    this.active = false; this.objects = []; this.follower = new Follower(); this.detector = null; this.flow = null; this._raf = 0; this._last = -1;
  }

  async begin() {
    if (this.active) return;
    this.toStatus("loading", "Pidiendo la cámara…");
    try {
      this.flow = await navigator.mediaDevices.getUserMedia({ video: { width: 640, height: 480, frameRate: 30 }, audio: false });
      this.video.srcObject = this.flow; await this.video.play();
      if (!this.detector) {
        this.toStatus("loading", "Cargando el detector (local)…");
        const { FilesetResolve, ObjectDetector } = await import("../vendor/mediapipe/vision_bundle.mjs");
        const wasm = await FilesetResolve.forVisionTasks(PATH);
        const base = (delegate) => ({ baseOptions: { modelAssetPath: PATH + "efficientdet_lite0.tflite", delegate }, runningMode: "VIDEO", scoreThreshold: this.threshold, maxResults: 12 });
        try { this.detector = await ObjectDetector.createFromOptions(wasm, base("GPU")); }
        catch { this.detector = await ObjectDetector.createFromOptions(wasm, base("CPU")); }
      }
      this.active = true; this.toStatus("active", "Mirando…");
      this._loop();
    } catch (e) {
      this.stop(); this.toStatus("error", e?.name === "NotAllowedError" ? "Permiso de cámara denegado." : "No pude iniciar la visión.");
      throw e;
    }
  }

  stop() {
    this.active = false; cancelAnimationFrame(this._raf);
    this.flow?.getTracks().forEach((t) => t.stop()); this.flow = null; this.video.srcObject = null;
    this.objects = []; this.follower = new Follower();
    const c = this.canvas.getContext("2d"); c.clearRect(0, 0, this.canvas.width, this.canvas.height);
    this.toStatus("off", "—");
  }

  _loop() {
    if (!this.active) return;
    if (this.video.readyState >= 2 && this.video.currentTime !== this._last) {
      this._last = this.video.currentTime;
      const r = this.detector.detectForVideo(this.video, performance.now());
      const W = this.video.videoWidth || 640, H = this.video.videoHeight || 480;
      const dets = (r.detections || []).map((d) => ({
        cls: d.categories[0].categoryName, points: d.categories[0].score,
        x: d.boundingBox.originX / W, y: d.boundingBox.originY / H, w: d.boundingBox.width / W, h: d.boundingBox.height / H,
      }));
      this.objects = this.follower.update(dets);
      this._paint(); this.toObjects(this.objects);
      this.toStatus("active", this.objects.length ? describe(this.objects) : "No veo objetos.");
    }
    this._raf = requestAnimationFrame(() => this._loop());
  }

  _paint() {
    const c = this.canvas.getContext("2d"), { width: W, height: H } = this.canvas;
    c.clearRect(0, 0, W, H); c.lineWidth = 2; c.font = "11px sans-serif";
    for (const o of this.objects) {
      const x = o.x * W, y = o.y * H, w = o.w * W, h = o.h * H;   // como el vídeo, sin espejo
      c.strokeStyle = "#50dcff"; c.strokeRect(x, y, w, h);
      const et = `#${o.id} ${name(o.cls)} ${Math.round(o.points * 100)}%`;
      c.fillStyle = "rgba(0,20,30,.75)"; c.fillRect(x, Math.max(0, y - 14), c.measureText(et).width + 6, 14);
      c.fillStyle = "#50dcff"; c.fillText(et, x + 3, Math.max(11, y - 3));
    }
  }
}
