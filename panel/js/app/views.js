// Tabs, the address bar and full screen.
import { $ } from "./core.js";
import { safe } from "./access.js";
import { context } from "./alerts.js";
import { workshop, openWorkshop } from "./parts.js";
import { paintPurchase } from "./projects.js";
import { loadLog } from "./log.js";
import { loadSettings } from "./settings.js";

export async function showView(name) {
  // "camera": just the camera, large, without the rest of the panel (opened by "turn on the camera").
  document.body.classList.toggle("only-camera", name === "camera");
  if (name === "camera") {
    for (const id of ["view-assistant", "view-workshop", "view-log", "view-settings"]) $(id).hidden = true;
    return;
  }
  for (const b of document.querySelectorAll(".tab")) b.classList.toggle("enabled", b.dataset.view === name);
  $("view-assistant").hidden = name !== "assistant";
  $("view-workshop").hidden = name !== "workshop";
  $("view-log").hidden = name !== "log";
  $("view-settings").hidden = name !== "settings";
  if (name === "settings") await safe(() => loadSettings());
  if (name === "log") await safe(() => loadLog());
  if (name === "workshop") {
    await safe(openWorkshop);
    safe(() => context("open 3d workshop"));
  }
}

export async function teach(guide) {
  await showView("workshop");
  await safe(async () => { await workshop.teach(guide); paintPurchase(); });
}

for (const b of document.querySelectorAll(".tab")) {
  b.addEventListener("click", () => showView(b.dataset.view));
}

// Open the panel straight on a view: http://…:8700/#workshop (used by the PC agents).
const VIEWS_PANEL = ["assistant", "workshop", "log", "settings", "camera"];
function viewOfHash() {
  const v = location.hash.replace("#", "").toLowerCase();
  return VIEWS_PANEL.includes(v) ? v : "";
}
window.addEventListener("hashchange", () => { const v = viewOfHash(); if (v) showView(v); });
if (viewOfHash()) setTimeout(() => showView(viewOfHash()), 0);

// ---------- full screen ----------

$("btn-screen").addEventListener("click", () => {
  if (document.fullscreenElement) document.exitFullscreen();
  else document.documentElement.requestFullscreen().catch(() => {});
});
