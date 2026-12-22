// Camera gestures and object vision, both running locally (MediaPipe).
import { $, orb } from "./core.js";
import { saveSphere, brain } from "./appearance.js";

// ---------- camera gestures (MediaPipe, local) ----------
let gestures = null;
async function toggleGestures() {
  const btn = $("btn-gestures"), panel = $("panel-gestures");
  if (gestures?.active) { gestures.stop(); return; }
  try {
    if (!gestures) {
      const { Gestures } = await import("../gestures.js");
      const { STYLES } = await import("../orb.js");
      const puts = (id, v) => { const el = $(id); if (el.type === "checkbox") el.checked = v; else el.value = v; };
      gestures = new Gestures({
        video: $("video-gestures"), canvas: $("canvas-gestures"),
        toRemote: (m) => { if (m.restart) brain?.restartRemote(); else brain?.drive(m); },
        toEvent: (ev) => {
          if (ev.kind === "slide" && gestures.cfg.slideChangesStyle && (ev.address === "left" || ev.address === "right")) {
            const ids = Object.keys(STYLES), i = ids.indexOf(orb.style);
            const fresh = ids[(i + (ev.address === "right" ? 1 : ids.length - 1)) % ids.length];
            orb.configure({ style: fresh });
            $("orb-style").value = fresh;
            saveSphere({ style: fresh });
          }
        },
        toStatus: (e, text) => {
          $("status-gestures").textContent = text;
          btn.setAttribute("aria-pressed", String(e === "active"));
          panel.hidden = e === "off";
        },
      });
      puts("g-smoothed", gestures.cfg.smoothed); puts("g-pinch", gestures.cfg.thresholdPinch); puts("g-frames", gestures.cfg.framesConfirm);
      puts("g-mirror", gestures.cfg.mirror); puts("g-slide", gestures.cfg.slideChangesStyle);
      $("g-smoothed").oninput = (e) => gestures.configure({ smoothed: +e.target.value });
      $("g-pinch").oninput = (e) => gestures.configure({ thresholdPinch: +e.target.value });
      $("g-frames").oninput = (e) => gestures.configure({ framesConfirm: +e.target.value });
      $("g-mirror").onchange = (e) => gestures.configure({ mirror: e.target.checked });
      $("g-slide").onchange = (e) => gestures.configure({ slideChangesStyle: e.target.checked });
    }
    if (orb.style !== "brain") { orb.configure({ style: "brain" }); $("orb-style").value = "brain"; }
    panel.hidden = false;
    await gestures.begin();
  } catch (e) { console.warn("Gestures:", e); }
}
$("btn-gestures").addEventListener("click", toggleGestures);
$("btn-gestures-stop").addEventListener("click", () => gestures?.stop());

// ---------- object vision (MediaPipe ObjectDetector, local) ----------
export let vision = null;
async function toggleVision() {
  const btn = $("btn-vision"), panel = $("panel-vision");
  if (vision?.active) { vision.stop(); return; }
  try {
    if (!vision) {
      const m = await import("../vision.js");
      vision = new m.Vision({
        video: $("video-vision"), canvas: $("canvas-vision"),
        toStatus: (e, text) => {
          $("status-vision").textContent = text;
          btn.setAttribute("aria-pressed", String(e === "active"));
          panel.hidden = e === "off";
        },
      });
      vision.reply = m.reply;
    }
    panel.hidden = false;
    await vision.begin();
  } catch (e) { console.warn("Vision:", e); }
}
$("btn-vision").addEventListener("click", toggleVision);
$("btn-vision-stop").addEventListener("click", () => vision?.stop());
