// Orb colour and style (saved in this browser) and the 3D holographic brain.
import { api } from "../api.js";
import { COLORS, STYLES } from "../orb.js";
import { $, orb } from "./core.js";
import { mode } from "./start.js";
import { safe } from "./access.js";

// ---------- orb colour and style (saved in this browser) ----------

function prepareSettingsOrb() {
  const selColor = $("orb-color"), selStyle = $("orb-style"), free = $("orb-color-free");
  for (const name of Object.keys(COLORS)) selColor.append(new Option(name, name));
  selColor.append(new Option("custom", "custom"));
  for (const [key, e] of Object.entries(STYLES)) selStyle.append(new Option(e.title, key));

  const current = orb.configure({}, false);
  const isFree = !(current.color in COLORS);
  selColor.value = isFree ? "custom" : current.color;
  free.value = isFree ? current.color : COLORS[current.color];
  selStyle.value = current.style;

  selColor.addEventListener("change", () => {
    const color = selColor.value === "custom" ? free.value : selColor.value;
    orb.configure({ color });
    if (selColor.value !== "custom") free.value = COLORS[selColor.value];
  });
  free.addEventListener("input", () => {
    selColor.value = "custom";
    orb.configure({ color: free.value });
  });
  selStyle.addEventListener("change", () => {
    orb.configure({ style: selStyle.value });
    saveSphere({ style: selStyle.value });
  });
  selColor.addEventListener("change", () => saveSphere({ color: orb.configure({}, false).color }));
  free.addEventListener("change", () => saveSphere({ color: free.value }));
}

// The orb is also saved in White (panel settings), so it looks the same in every browser.
export function saveSphere(sphere) {
  if (mode === "query") return;
  safe(() => api("/api/config", { method: "PUT", body: { sphere } }));
}

export function applySphereSaved(sphere) {
  if (!sphere || (!sphere.color && !sphere.style)) return;
  const current = orb.configure(sphere);
  const selColor = $("orb-color"), free = $("orb-color-free");
  const isFree = !(current.color in COLORS);
  selColor.value = isFree ? "custom" : current.color;
  if (isFree) free.value = current.color;
  $("orb-style").value = current.style;
}
prepareSettingsOrb();

// ---------- 3D holographic brain (the orb's "brain" style) ----------
// Its own WebGL canvas on top of the orb; Three.js is only loaded when that style is chosen.
export let brain = null;
async function putBrain(active) {
  const canvas = $("brain");
  canvas.hidden = !active;
  if (!active || brain) return;
  try {
    const { Brain } = await import("../brain.js");
    brain = new Brain(canvas);
    brain.status(orb.statusReal || orb.statusCurrent);
    window.brain = brain;     // for gestures and the test console
  } catch (err) {
    console.warn("3D brain not available:", err);
    canvas.hidden = true;
    orb.configure({ style: "white" });
  }
}
orb.toChange = (kind, value) => {
  if (kind === "style") putBrain(value === "brain");
  else if (kind === "status") {
    brain?.status(value);
    // Success and error are short notices: the orb goes back to rest by itself.
    if (value === "success" || value === "error") setTimeout(() => { if (orb.statusReal === value) orb.status("idle"); }, value === "error" ? 2600 : 1800);
  }
  else if (kind === "amplitude") brain?.amplitude(value);
};
if (orb.style === "brain") putBrain(true);
