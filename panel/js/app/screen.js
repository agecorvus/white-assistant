// White watches the screen (agents/screen) and its on, idle and off states.
import { api, ErrorAccess } from "../api.js";
import { $, element } from "./core.js";
import { mode } from "./start.js";
import { addMessage } from "./messages.js";
import { safe } from "./access.js";
import { loadPendingItems } from "./alerts.js";

// ---------- White watches the screen (agents/screen) ----------

let screenLooking = null;

export async function loadScreen() {
  let e;
  try {
    e = await api("/api/screen");
  } catch (err) {
    if (err instanceof ErrorAccess) throw err;
    $("chip-screen").hidden = true; $("card-screen").hidden = true;   // query-only brain
    return;
  }
  screenLooking = e.looking;
  const chip = $("chip-screen");
  chip.hidden = false;
  chip.classList.toggle("looking", e.looking && e.connected && !e.pause);
  chip.classList.toggle("pause", e.looking && !!e.pause);
  chip.textContent = !e.looking ? "👁 not looking" : !e.connected ? "👁 no watcher" : e.pause ? "👁 private" : "👁 looking";
  $("card-screen").hidden = false;
  $("screen-status").textContent = !e.looking ? "I am not looking at your screen."
    : !e.connected ? "I would look, but the watcher on the PC is not connected."
    : e.pause ? "Paused: private window or locked screen."
    : `Looking at ${e.app || "the active window"} on ${e.machine}.`;
  $("btn-screen-look").textContent = e.looking ? "Stop looking" : "Watch my screen";
  $("btn-screen-look").hidden = mode === "query";
  const ul = $("screen-alerts");
  ul.replaceChildren();
  for (const a of e.alerts || []) {
    const li = element("li", a.kind === "safety" ? "alert" : "error");
    li.append(element("b", "", `${a.kind === "safety" ? "Safety" : "Error"} · ${a.at}`),
      element("div", "", a.advice), element("code", "dim", a.line));
    ul.append(li);
  }
}

async function changeScreen() {
  if (screenLooking === null || mode === "query") return;
  const r = await api("/api/screen/look", { method: "POST", body: { look: !screenLooking } });
  addMessage("white", r.text);
  await loadScreen();
}
$("chip-screen").addEventListener("click", () => safe(changeScreen));
// ---- White's states: on, idle and off ----
export async function loadStatusWhite() {
  const box = $("status-white");
  let e;
  try { e = await api("/api/white/status"); } catch (err) {
    if (err instanceof ErrorAccess) throw err;
    box.hidden = true; return;   // query-only brain: it has no states
  }
  box.hidden = false;
  for (const b of box.querySelectorAll("button")) {
    b.classList.toggle("active", b.dataset.status === e.status);
    b.disabled = mode === "query";
  }
}

async function changeStatusWhite(target) {
  if (mode === "query") return;
  if (target === "off" && !confirm('Turn White off? It will only come back with "White, wake up" or by starting it by hand.')) return;
  const r = await api("/api/white/status", { method: "POST", body: { status: target } });
  addMessage("white", r.text);
  await loadStatusWhite();
  if (target === "off") await loadPendingItems();
}
for (const b of document.querySelectorAll("#status-white button")) {
  b.addEventListener("click", () => safe(() => changeStatusWhite(b.dataset.status)));
}

$("btn-screen-look").addEventListener("click", () => safe(changeScreen));
