// Start-up, timers, the camera and recovery from a lost WebGL context.
import { api, token } from "../api.js";
import { $ } from "./core.js";
import { applySphereSaved } from "./appearance.js";
import { askToken, safe } from "./access.js";
import { loadReport, loadLights, loadMachines, loadAlerts } from "./overview.js";
import { loadNetwork, loadTasks } from "./network.js";
import { checkNewItems, loadReminders, loadPendingItems } from "./alerts.js";
import { loadSpending, loadHistory } from "./history.js";
import { workshop, simulateAssembly, putPart } from "./parts.js";
import { proposeParts } from "./library3d.js";
import { showView } from "./views.js";
import { showWelcome } from "./settings.js";
import { loadScreen, loadStatusWhite } from "./screen.js";

export let mode = "full";

// ---------- start-up ----------

let timers = [];

// If the PC agent opened the window with ?ticket=…, it is swapped (once) for the token and the URL is cleaned.
async function redeemTicket() {
  const url = new URL(location.href);
  const ticket = url.searchParams.get("ticket");
  if (!ticket) return;
  url.searchParams.delete("ticket");
  history.replaceState(null, "", url.pathname + url.search + url.hash);
  try {
    const r = await fetch("/api/ticket/redeem", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ticket }),
    });
    if (r.ok) token.save((await r.json()).token);
  } catch { /* no network: the token will be asked for as usual */ }
}

export async function begin() {
  await redeemTicket();
  if (!token.read()) return askToken();
  await safe(async () => {
    const status = await api("/api/status");
    mode = status.mode;
    $("alert-mode").hidden = mode !== "query";
    $("btn-silence").hidden = mode === "query";
    safe(async () => applySphereSaved((await api("/api/config")).values.sphere));
    if ($("dialog-token").open) $("dialog-token").close();
    safe(() => showWelcome());   // on its own: if one card fails, the guide still shows
  await Promise.all([loadHistory(), loadPendingItems(), loadSpending(), loadMachines(), loadNetwork(), loadLights(), loadReport(),
    loadTasks(), loadAlerts(), checkNewItems(), loadReminders(), loadScreen(), loadStatusWhite()]);
    timers.forEach(clearInterval);
    timers = [
      setInterval(() => safe(loadPendingItems), 5000),
      setInterval(() => safe(loadMachines), 30000),
      setInterval(() => safe(loadNetwork), 30000),
      setInterval(() => safe(loadLights), 8000),
      setInterval(() => safe(loadReport), 60000),
      setInterval(() => safe(checkNewItems), 30000),
      setInterval(() => safe(loadReminders), 30000),
      setInterval(() => safe(loadAlerts), 30000),
      setInterval(() => safe(loadTasks), 10000),
      setInterval(() => safe(loadSpending), 60000),
      setInterval(() => safe(loadScreen), 4000),
    ];
    $("text").focus();
  });
}

// For the desktop app (two workshops that pass parts to each other): open the workshop from outside.
window.whitePanel = {
  workshop: async () => { await showView("workshop"); return workshop; },
  // Workshop commands coming from the app's mini window (part, exploded view, several, alternatives).
  commandWorkshop: async (d) => {
    await showView("workshop");
    if (d.simulation) return await simulateAssembly(d.simulation);
    if (d.exploded) return await workshop.commandExploded(d.exploded);
    if (d.several) {
      const spoken = [];
      for (const v of d.several) {
        if (v.exploded) spoken.push(await workshop.commandExploded(v.exploded));
        else if (v.part) { await putPart(v.part); spoken.push(v.name ? `I added ${v.name}.` : "I added the part."); }
      }
      return [...new Set(spoken)].join(" ");
    }
    if (d.part) { await putPart(d.part); return ""; }
    if (d.alternatives?.length) { await proposeParts(d.alternatives); return ""; }
    return "";
  },
};

begin();

// ---------- server camera (camera.js) ----------
import("../camera.js").then((m) => m.beginCamera({ $, workshop: () => workshop })).catch((e) => console.warn("Camera:", e));

// ---------- black screen recovery ----------
// If the browser loses the WebGL context (sleep, GPU reset, monitor turning off), the 3D brain
// stayed black forever. Wait 3 s for it to come back and, if not, reload the panel.
let _reloadWebgl = null;
document.addEventListener("webglcontextlost", (e) => {
  e.preventDefault();
  clearTimeout(_reloadWebgl);
  _reloadWebgl = setTimeout(() => location.reload(), 3000);
}, true);
document.addEventListener("webglcontextrestored", () => {
  clearTimeout(_reloadWebgl);
  location.reload();   // the most reliable way: rebuild scene and buffers from scratch
}, true);
