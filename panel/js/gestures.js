// Webcam gestures (MediaPipe Hands, all in the browser: no image leaves the machine).
// It only starts when you press the button and grant permission; while it runs there is a visible notice with "Stop".
//
// Default gestures (on the 3D brain):
//   · one hand pinching (thumb+index)     → drag the brain
//   · one open hand                       → turn it (depending on where the hand is)
//   · one hand in a fist                  → shrink it
//   · two hands                           → moving apart = zoom in and expand; together = zoom out and gather
//   · swipe the open hand ←/→             → change view
// Everything can be tuned (`CONFIG_FALLBACK`) and is saved in this browser.

const PATH = "./vendor/mediapipe/";
export const CONFIG_FALLBACK = {
  thresholdPinch: 0.32,     // thumb–index distance / palm size; below it = pinch
  thresholdFist: 1.15,      // if the tips are closer than this to the wrist (in palms), the finger counts as bent
  smoothed: 0.35,       // 0 = no smoothing, 0.9 = very smooth and slow
  framesConfirm: 3,    // consecutive frames needed to accept a gesture change (avoids flicker)
  speedSlide: 1.6, // palms per second to count as a swipe
  mirror: false,         // no mirror effect: the camera is shown as it is (turn on to swap left/right)
  slideChangesStyle: true,
  fps: 30,
};

const TIPS = [8, 12, 16, 20], JOINTS = [6, 10, 14, 18];
const dist = (a, b) => Math.hypot(a.x - b.x, a.y - b.y, (a.z || 0) - (b.z || 0));

// ---- pure logic (no camera): can be tested with made-up points ----

// A hand from its 21 points: size, extended fingers, pinch, fist, centre.
export function analyzeHand(p, cfg = CONFIG_FALLBACK) {
  const palm = dist(p[0], p[9]) || 1e-6;
  const extended = TIPS.map((t, i) => dist(p[t], p[0]) > dist(p[JOINTS[i]], p[0]) * 1.05 && dist(p[t], p[0]) / palm > cfg.thresholdFist);
  const thumb = dist(p[4], p[17]) > dist(p[3], p[17]) * 1.05;
  const pinched = dist(p[4], p[8]) / palm < cfg.thresholdPinch;
  const nExt = extended.filter(Boolean).length;
  const middle = { x: (p[0].x + p[9].x) / 2, y: (p[0].y + p[9].y) / 2 };
  let shape = "other";
  if (pinched) shape = "pinch";
  else if (nExt === 0) shape = "fist";
  else if (nExt >= 4) shape = "open";
  return { shape, fingers: { thumb, index: extended[0], middle: extended[1], ring: extended[2], pinky: extended[3] }, middle, palm };
}

// Avoids flicker: a new value is only accepted after N equal frames in a row.
export class Stable {
  constructor(n) { this.n = n; this.value = null; this.cand = null; this.account = 0; }
  put(v) {
    if (v === this.value) { this.cand = null; this.account = 0; return this.value; }
    if (v === this.cand) this.account++; else { this.cand = v; this.account = 1; }
    if (this.account >= this.n) { this.value = v; this.cand = null; this.account = 0; }
    return this.value;
  }
}

export class Gestures {
  constructor({ video, canvas, alert, toRemote, toEvent, toStatus }) {
    this.video = video; this.canvas = canvas; this.alert = alert;
    this.toRemote = toRemote || (() => {});      // (remote) → move/turn/scale the brain
    this.toEvent = toEvent || (() => {});    // ({kind, ...}) → swipe, pinch, etc.
    this.toStatus = toStatus || (() => {});    // ("off"|"loading"|"active"|"error", text)
    this.cfg = { ...CONFIG_FALLBACK, ...JSON.parse(localStorage.getItem("white.gestures") || "{}") };
    this.active = false;
    this.hands = [];
    this.stable = [new Stable(this.cfg.framesConfirm), new Stable(this.cfg.framesConfirm)];
    this.soft = null;
    this.hist = [];
    this.lastSlide = 0;
    this.fpsReal = 0;
  }

  configure(partial) {
    Object.assign(this.cfg, partial);
    localStorage.setItem("white.gestures", JSON.stringify(this.cfg));
    this.stable = [new Stable(this.cfg.framesConfirm), new Stable(this.cfg.framesConfirm)];
  }

  async begin() {
    if (this.active) return;
    this.toStatus("loading", "Asking for the camera…");
    try {
      this.flow = await navigator.mediaDevices.getUserMedia({ video: { width: 640, height: 480, frameRate: 30 }, audio: false });
    } catch (e) {
      this.toStatus("error", e.name === "NotAllowedError" ? "Camera permission denied." : "No camera available.");
      throw e;
    }
    this.video.srcObject = this.flow;
    await this.video.play();
    this.toStatus("loading", "Loading the hand model…");
    try {
      if (!this.detector) {
        const { FilesetResolver, HandLandmarker } = await import("../vendor/mediapipe/vision_bundle.mjs");
        const wasm = await FilesetResolver.forVisionTasks(PATH);
        const create = (delegate) => HandLandmarker.createFromOptions(wasm, {
          baseOptions: { modelAssetPath: PATH + "hand_landmarker.task", delegate },
          runningMode: "VIDEO", numHands: 2,
        });
        try { this.detector = await create("GPU"); } catch { this.detector = await create("CPU"); }
      }
    } catch (e) {
      this.stop();
      this.toStatus("error", "The hand model could not be loaded.");
      throw e;
    }
    this.active = true;
    this.toStatus("active", "Camera on: following your hands.");
    this._loop();
  }

  stop() {
    this.active = false;
    this.flow?.getTracks().forEach((t) => t.stop());
    this.flow = null;
    this.video.srcObject = null;
    this.canvas?.getContext("2d").clearRect(0, 0, this.canvas.width, this.canvas.height);
    this.soft = null; this.hist = [];
    this.toRemote({ restart: true });
    this.toStatus("off", "Camera off.");
  }

  _loop() {
    if (!this.active) return;
    const step = 1000 / this.cfg.fps;
    const now = performance.now();
    if (this.video.readyState >= 2 && now - (this._last || 0) >= step && this.video.currentTime !== this._tv) {
      this._tv = this.video.currentTime;
      this.fpsReal = 0.9 * this.fpsReal + 0.1 * (1000 / Math.max(1, now - (this._last || now - step)));
      this._last = now;
      let r;
      try { r = this.detector.detectForVideo(this.video, now); } catch { r = null; }
      this._process(r, now);
    }
    requestAnimationFrame(() => this._loop());
  }

  _process(r, now) {
    const hands = (r?.landmarks || []).map((p, i) => {
      const a = analyzeHand(p, this.cfg);
      a.points = p;
      a.side = r.handednesses?.[i]?.[0]?.categoryName || "?";
      a.confidence = r.handednesses?.[i]?.[0]?.score || 0;
      if (this.cfg.mirror) { a.middle = { x: 1 - a.middle.x, y: a.middle.y }; a.side = a.side === "Left" ? "Right" : a.side === "Right" ? "Left" : a.side; }
      return a;
    }).sort((a, b) => a.middle.x - b.middle.x);
    this.hands = hands;
    this._draw();
    if (!hands.length) { this.soft = null; this.hist = []; this.toRemote({ restart: true }); return; }
    // Stable shape of the main hand (the first from left to right).
    hands.forEach((m, i) => { m.shape = this.stable[i]?.put(m.shape) || m.shape; });
    const remote = hands.length >= 2 ? this._twoHands(hands) : this._oneHand(hands[0]);
    const s = this.cfg.smoothed;
    this.soft = this.soft ? Object.fromEntries(Object.keys(remote).map((c) => [c, this.soft[c] === undefined ? remote[c] : this.soft[c] * s + remote[c] * (1 - s)])) : remote;
    this.toRemote(this.soft);
    this._slide(hands[0], now);
  }

  _oneHand(m) {
    const x = (m.middle.x - 0.5) * 2, y = -(m.middle.y - 0.5) * 2;
    if (m.shape === "pinch") return { x, y, scale: 1, turnX: 0, turnY: 0, expand: 0, scatter: 0 };
    if (m.shape === "open") return { x: 0, y: 0, scale: 1, turnY: x * 1.6, turnX: -y * 0.9, expand: 0, scatter: 0 };
    if (m.shape === "fist") return { x: 0, y: 0, scale: 0.7, turnX: 0, turnY: 0, expand: 0, scatter: 0 };
    return { x: 0, y: 0, scale: 1, turnX: 0, turnY: 0, expand: 0, scatter: 0 };
  }

  _twoHands(hands) {
    const [a, b] = hands;
    const d = Math.hypot(a.middle.x - b.middle.x, a.middle.y - b.middle.y);   // 0.1 together … 0.8 far apart
    const t = Math.max(0, Math.min(1, (d - 0.15) / 0.55));
    return { x: 0, y: 0, scale: 0.6 + t * 1.2, turnX: 0, turnY: 0, expand: t, scatter: t > 0.7 ? (t - 0.7) / 0.3 : 0 };
  }

  // Swipe with the open hand: high horizontal speed for a few frames.
  _slide(m, now) {
    if (m.shape !== "open") { this.hist = []; return; }
    this.hist.push({ t: now, x: m.middle.x, y: m.middle.y });
    this.hist = this.hist.filter((h) => now - h.t < 350);
    if (this.hist.length < 4 || now - this.lastSlide < 900) return;
    const a = this.hist[0], b = this.hist[this.hist.length - 1];
    const dt = (b.t - a.t) / 1000 || 1;
    const vx = (b.x - a.x) / dt, vy = (b.y - a.y) / dt;
    const lim = this.cfg.speedSlide * 0.35;   // coordinates go from 0 to 1, one palm ≈ 0.18
    let dir = null;
    if (Math.abs(vx) > lim && Math.abs(vx) > Math.abs(vy) * 1.5) dir = vx > 0 ? "right" : "left";
    else if (Math.abs(vy) > lim && Math.abs(vy) > Math.abs(vx) * 1.5) dir = vy > 0 ? "down" : "up";
    if (!dir) return;
    this.lastSlide = now; this.hist = [];
    this.toEvent({ kind: "slide", address: dir });
  }

  _draw() {
    const c = this.canvas; if (!c) return;
    const ctx = c.getContext("2d");
    ctx.clearRect(0, 0, c.width, c.height);
    const mirror = false;   // the points are painted over the image as it is (not mirrored)
    for (const m of this.hands) {
      ctx.fillStyle = m.shape === "pinch" ? "#7dffb0" : "#7be8ff";
      for (const p of m.points) {
        ctx.beginPath();
        ctx.arc((mirror ? 1 - p.x : p.x) * c.width, p.y * c.height, 2.5, 0, 7);
        ctx.fill();
      }
      ctx.fillStyle = "#fff"; ctx.font = "11px sans-serif";
      ctx.fillText(m.shape, (this.cfg.mirror ? 1 - m.middle.x : m.middle.x) * c.width - 14, m.middle.y * c.height - 12);
    }
  }
}
