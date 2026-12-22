// White's object vision. All in the browser: MediaPipe ObjectDetector with the local
// EfficientDet-Lite0 model (no CDN). The image does not leave this browser and is not stored.
// The pure logic (naming, tracking objects, describing, locating) is exported so it can be tested.

const PATH = "./vendor/mediapipe/";

// The COCO classes most useful at home → spoken name (singular, plural).
export const NAMES = {
  person: ["person", "people"], "cell phone": ["phone", "phones"], laptop: ["laptop", "laptops"],
  keyboard: ["keyboard", "keyboards"], mouse: ["mouse", "mice"], tv: ["screen", "screens"], remote: ["remote", "remotes"],
  cup: ["cup", "cups"], bottle: ["bottle", "bottles"], book: ["book", "books"], chair: ["chair", "chairs"],
  couch: ["couch", "couches"], bed: ["bed", "beds"], "dining table": ["table", "tables"], clock: ["clock", "clocks"],
  scissors: ["pair of scissors", "pairs of scissors"], backpack: ["backpack", "backpacks"], umbrella: ["umbrella", "umbrellas"],
  cat: ["cat", "cats"], dog: ["dog", "dogs"], bowl: ["bowl", "bowls"], vase: ["vase", "vases"],
  "potted plant": ["plant", "plants"], toothbrush: ["toothbrush", "toothbrushes"],
  handbag: ["bag", "bags"], knife: ["knife", "knives"], fork: ["fork", "forks"], spoon: ["spoon", "spoons"],
  oven: ["oven", "ovens"], microwave: ["microwave", "microwaves"], refrigerator: ["fridge", "fridges"], sink: ["sink", "sinks"],
};
// Words the user may say → COCO class.
const SYNONYMS = {
  "cell phone": ["mobile", "phone", "smartphone", "cellphone"], laptop: ["computer", "notebook"],
  tv: ["tv", "telly", "television", "monitor"], couch: ["sofa"], cup: ["mug", "glass"],
  person: ["person", "people"], handbag: ["handbag", "purse"], refrigerator: ["refrigerator"],
  "dining table": ["desk"], scissors: ["scissors"],
};
const withoutAccents = (s) => s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

export function name(cls, n = 1) {
  const par = NAMES[cls];
  return par ? par[n === 1 ? 0 : 1] : cls;
}

/** COCO class a word of the user refers to, or null. */
export function clsOfWord(word) {
  const p = withoutAccents(word || "");
  for (const [cls, listing] of Object.entries(SYNONYMS)) if (listing.includes(p)) return cls;
  for (const [cls, names] of Object.entries(NAMES)) if (cls === p || names.includes(p)) return cls;
  return null;
}

const iou = (a, b) => {
  const x1 = Math.max(a.x, b.x), y1 = Math.max(a.y, b.y);
  const x2 = Math.min(a.x + a.w, b.x + b.w), y2 = Math.min(a.y + a.h, b.y + b.h);
  const inter = Math.max(0, x2 - x1) * Math.max(0, y2 - y1);
  const union = a.w * a.h + b.w * b.h - inter;
  return union > 0 ? inter / union : 0;
};

/** Simple tracking: each detection inherits the id of the previous track of its class that overlaps most. */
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

/** Position of a box in words (normalised 0-1 coordinates; mirror = image shown as in a mirror). */
export function position(c, mirror = false) {
  let cx = c.x + c.w / 2; const cy = c.y + c.h / 2;
  if (mirror) cx = 1 - cx;   // the video is mirrored: left of the screen = the user's left
  const h = cx < 0.34 ? "on the left" : cx > 0.66 ? "on the right" : "in the middle";
  const v = cy < 0.34 ? "at the top" : cy > 0.66 ? "at the bottom" : "";
  return v ? `${h}, ${v}` : h;
}

/** "I can see a person and two cups." */
export function describe(objects) {
  if (!objects.length) return "I cannot make out any object right now.";
  const account = {};
  for (const o of objects) account[o.cls] = (account[o.cls] || 0) + 1;
  const chunks = Object.entries(account).map(([c, n]) => (n === 1 ? `${/^[aeiou]/.test(name(c)) ? "an" : "a"} ${name(c)}` : `${n} ${name(c, n)}`));
  const listing = chunks.length > 1 ? `${chunks.slice(0, -1).join(", ")} and ${chunks.at(-1)}` : chunks[0];
  return `I can see ${listing}.`;
}

/** "Your phone is on the right, at the top." */
export function locate(objects, word, mirror = false) {
  const cls = clsOfWord(word);
  if (!cls) return `I cannot recognise "${word}" yet.`;
  const has = objects.filter((o) => o.cls === cls);
  if (!has.length) return `I cannot see your ${name(cls)} right now.`;
  if (has.length === 1) return `Your ${name(cls)} is ${position(has[0], mirror)}.`;
  return `I can see ${has.length} ${name(cls, 2)}: ${has.map((o) => position(o, mirror)).join("; ")}.`;
}

/** If the text is a question about what the camera sees, returns the answer; otherwise null. */
export function reply(text, objects, mirror = false) {
  const t = withoutAccents(text);
  if (/\bwhat (can you see|do you see|are you seeing|is around you)\b/.test(t) || /\blook around\b/.test(t)) return describe(objects);
  const m = t.match(/\bwhere (?:is|are|did i (?:leave|put))\s+(?:my|the)\s+([a-z]+)/);
  if (m && clsOfWord(m[1])) return locate(objects, m[1], mirror);
  return null;
}

export class Vision {
  constructor({ video, canvas, toStatus, toObjects, threshold = 0.4 }) {
    Object.assign(this, { video, canvas, toStatus: toStatus || (() => {}), toObjects: toObjects || (() => {}), threshold });
    this.active = false; this.objects = []; this.follower = new Follower(); this.detector = null; this.flow = null; this._raf = 0; this._last = -1;
  }

  async begin() {
    if (this.active) return;
    this.toStatus("loading", "Asking for the camera…");
    try {
      this.flow = await navigator.mediaDevices.getUserMedia({ video: { width: 640, height: 480, frameRate: 30 }, audio: false });
      this.video.srcObject = this.flow; await this.video.play();
      if (!this.detector) {
        this.toStatus("loading", "Loading the detector (local)…");
        const { FilesetResolver, ObjectDetector } = await import("../vendor/mediapipe/vision_bundle.mjs");
        const wasm = await FilesetResolver.forVisionTasks(PATH);
        const base = (delegate) => ({ baseOptions: { modelAssetPath: PATH + "efficientdet_lite0.tflite", delegate }, runningMode: "VIDEO", scoreThreshold: this.threshold, maxResults: 12 });
        try { this.detector = await ObjectDetector.createFromOptions(wasm, base("GPU")); }
        catch { this.detector = await ObjectDetector.createFromOptions(wasm, base("CPU")); }
      }
      this.active = true; this.toStatus("active", "Looking…");
      this._loop();
    } catch (e) {
      this.stop(); this.toStatus("error", e?.name === "NotAllowedError" ? "Camera permission denied." : "I could not start the vision.");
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
      this.toStatus("active", this.objects.length ? describe(this.objects) : "I see no objects.");
    }
    this._raf = requestAnimationFrame(() => this._loop());
  }

  _paint() {
    const c = this.canvas.getContext("2d"), { width: W, height: H } = this.canvas;
    c.clearRect(0, 0, W, H); c.lineWidth = 2; c.font = "11px sans-serif";
    for (const o of this.objects) {
      const x = o.x * W, y = o.y * H, w = o.w * W, h = o.h * H;   // like the video, not mirrored
      c.strokeStyle = "#50dcff"; c.strokeRect(x, y, w, h);
      const et = `#${o.id} ${name(o.cls)} ${Math.round(o.points * 100)}%`;
      c.fillStyle = "rgba(0,20,30,.75)"; c.fillRect(x, Math.max(0, y - 14), c.measureText(et).width + 6, 14);
      c.fillStyle = "#50dcff"; c.fillText(et, x + 3, Math.max(11, y - 3));
    }
  }
}
