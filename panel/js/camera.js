// The camera plugged into the server: shown here as in a mirror, with an indicator, and your hands
// can move the workshop parts. Single frames are requested with the token; nothing is stored.

import { api, token } from "./api.js";
import { Hands, turnPhysical } from "./workshop/hands.js";

const PERIOD_MS = 66;   // about 15 frames per second

export function beginCamera({ $, workshop }) {
  const panel = $("panel-camera"), canvas = $("canvas-camera"), status = $("status-camera");
  const withoutMirror = document.createElement("canvas");   // the unflipped image, to look for hands
  let settings = { turn: 0, flip_h: false, flip_v: false, size: 1 };
  let lit = false, viendo = false, hands = null, detector = null, handsError = "";

  function applySize() {
    for (let n = 1; n <= 4; n++) document.body.classList.toggle("cam-t" + n, (settings.size || 1) === n);
  }

  function show(yes) {
    lit = yes;
    panel.hidden = !yes;
    $("btn-camera").setAttribute("aria-pressed", String(yes));
    if (!yes) stopHands();
    else if (!viendo) loop();
  }

  async function consult() {
    if (!token.read()) return true;
    try {
      const r = await api("/api/camera");
      settings = r.settings;
      applySize();
      show(r.lit);
    } catch (e) {
      if (e.message === "There is no camera service" || e.message === "Not Found") { $("btn-camera").hidden = true; return false; }   // "Not Found": a brain without a camera yet
      show(false);
    }
    return true;
  }

  async function put(yes) {
    try {
      const r = await api("/api/camera", { method: "POST", body: { turn_on: yes } });
      show(r.lit);
      if (yes && !r.lit) alert(r.text);
    } catch (e) { alert(e.message); }
  }

  async function adjust(changes) {
    try { settings = await api("/api/camera/settings", { method: "POST", body: changes }); }
    catch (e) { status.textContent = e.message; }
  }

  function draw(target, image, turn, scaleX, scaleY) {
    const lying = turn % 180 !== 0;
    const width = lying ? image.height : image.width, height = lying ? image.width : image.height;
    if (target.width !== width || target.height !== height) { target.width = width; target.height = height; }
    const ctx = target.getContext("2d");
    ctx.save();
    ctx.translate(width / 2, height / 2);
    ctx.rotate(turn * Math.PI / 180);
    ctx.scale(scaleX, scaleY);
    ctx.drawImage(image, -image.width / 2, -image.height / 2);
    ctx.restore();
  }

  async function loop() {
    viendo = true;
    while (lit) {
      const starts = performance.now();
      try {
        const r = await fetch("/api/camera/photo", { headers: { Authorization: `Bearer ${token.read()}` } });
        if (r.ok) {
          const image = await createImageBitmap(await r.blob());
          if (lit) {
            // Shown as in a mirror (head to the left → image to the left). Hands use the unflipped image.
            draw(canvas, image, settings.turn, settings.flip_h ? 1 : -1, settings.flip_v ? -1 : 1);
            if (hands) searchHands(image);
            else status.textContent = handsError || "Camera on. Nothing is recorded.";
          }
          image.close();
        } else status.textContent = "Waiting for the image…";
      } catch { status.textContent = "No connection to the camera."; }
      await new Promise((f) => setTimeout(f, Math.max(10, PERIOD_MS - (performance.now() - starts))));
    }
    viendo = false;
    canvas.getContext("2d").clearRect(0, 0, canvas.width, canvas.height);
  }

  function searchHands(image) {
    draw(withoutMirror, image, turnPhysical(settings), 1, 1);
    let r;
    try { r = detector.detectForVideo(withoutMirror, performance.now()); } catch { return; }
    const views = r?.landmarks || [];
    hands.process(views);
    status.textContent = views.length ? `Hands in the workshop: ${views.length}` : "Hands in the workshop: show a hand.";
  }

  async function kickOffHands() {
    handsError = "";
    const t = workshop();
    if (!t) { status.textContent = "Open the 3D workshop first."; return; }
    status.textContent = "Loading the hand model…";
    if (!detector) {
      const { FilesetResolver, HandLandmarker } = await import("../vendor/mediapipe/vision_bundle.mjs");
      const wasm = await FilesetResolver.forVisionTasks("./vendor/mediapipe/");
      const create = (delegate) => HandLandmarker.createFromOptions(wasm, {
        baseOptions: { modelAssetPath: "./vendor/mediapipe/hand_landmarker.task", delegate },
        runningMode: "VIDEO", numHands: 2,
      });
      try { detector = await create("GPU"); } catch { detector = await create("CPU"); }
    }
    if (!lit) return;
    hands = new Hands((event, data) => workshop()?.controls.emit(event, data));
    $("btn-camera-hands").setAttribute("aria-pressed", "true");
  }

  function stopHands() {
    hands?.stop();
    hands = null;
    $("btn-camera-hands").setAttribute("aria-pressed", "false");
  }

  $("btn-camera").addEventListener("click", () => put(!lit));
  $("btn-camera-turn-off").addEventListener("click", () => put(false));
  $("btn-camera-rotate").addEventListener("click", () => adjust({ turn: (settings.turn + 90) % 360 }));
  $("btn-camera-flip-h").addEventListener("click", () => adjust({ flip_h: !settings.flip_h }));
  $("btn-camera-flip-v").addEventListener("click", () => adjust({ flip_v: !settings.flip_v }));
  $("btn-camera-hands").addEventListener("click", () => (hands ? stopHands() : kickOffHands().catch(() => {
    status.textContent = handsError = "The hand model could not be loaded.";
  })));

  // It can be turned on by voice: checked every few seconds.
  (async function watch() {
    if (await consult()) setTimeout(watch, document.body.classList.contains("only-camera") ? 1000 : 4000);
  })();
}
