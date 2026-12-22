// Talking to White: the text box, the menu and the voice mode.
import { api } from "../api.js";
import { COMMAND_HUSH } from "../voice.js";
import { beginHandsFree } from "../microphone.js";
import { drawHome } from "../workshop/houses.js";
import { $, orb, voice, hour } from "./core.js";
import { vision } from "./sight.js";
import { addMessage, describeVia } from "./messages.js";
import { safe } from "./access.js";
import { loadMachines, loadAlerts } from "./overview.js";
import { loadNetwork, paintNetwork, loadTasks } from "./network.js";
import { loadReminders, loadPendingItems } from "./alerts.js";
import { loadSpending, loadHistory } from "./history.js";
import { workshop, reloadCatalog, simulateAssembly, putPart } from "./parts.js";
import { paintModels3d, proposeParts } from "./library3d.js";
import { paintProjects, saveProject, openProject } from "./projects.js";
import { showView, teach } from "./views.js";
import { loadScreen } from "./screen.js";

// ---------- conversation ----------

$("text").addEventListener("input", () => {
  if (orb.statusCurrent === "idle" || orb.statusCurrent === "listening") {
    orb.status($("text").value ? "listening" : "idle");
  }
});

// The orb reacts when it hears you, smoothly (no jumps when the state changes).
function toHear(status, amp) {
  if (["thinking", "speaking"].includes(orb.statusCurrent) && status === "idle") return;
  orb.status(status);
  if (amp !== undefined) orb.amplitude(amp);
}
// Hands-free: no button, no tap. If you talk while White is talking, it stops and listens.
// On computers the panel does NOT listen: White's microphone is the one plugged into the server.
// (To also listen from a particular browser: localStorage "white.micro" = "yes".)
if (/Android|iPhone|iPad|iPod|Mobile/i.test(navigator.userAgent) || localStorage.getItem("white.micro") === "yes") {
beginHandsFree({
  field: $("text"), form: $("form"), notify: (t) => showLast(t),
  toUnlock: () => { if (voice.active) voice.unlock(); },   // without unlocking the audio, no speaker makes a sound
  toStatus: toHear,
  speaking: () => orb.statusCurrent === "speaking",
  toInterrupt: () => voice.hush(),
});
}
export function showLast(text) {
  const el = $("last-answer");
  el.textContent = text.length > 280 ? text.slice(0, 277) + "…" : text;
  el.classList.add("visible");
  clearTimeout(showLast.t);
  showLast.t = setTimeout(() => el.classList.remove("visible"), 12000);
}
window.showLast = showLast;
function putCls(cls, enabled) {
  document.body.classList.toggle(cls, enabled);
  try { localStorage.setItem("white_" + cls, enabled ? "1" : "0"); } catch {}
  $("menu-write").setAttribute("aria-pressed", String(document.body.classList.contains("typing")));
  $("menu-panels").setAttribute("aria-pressed", String(document.body.classList.contains("panels")));
}
// On a computer everything shows by default; on mobile, only the orb. The ☰ menu changes both.
const desktop = matchMedia("(pointer: fine) and (min-width: 900px)").matches;
for (const c of ["typing", "panels"]) {
  let v = null;
  try { v = localStorage.getItem("white_" + c); } catch {}
  if (v === "1" || (v === null && desktop)) document.body.classList.add(c);
}
$("btn-menu").addEventListener("click", (e) => {
  e.stopPropagation();
  const opened = $("menu-lines").hidden;
  $("menu-lines").hidden = !opened;
  $("btn-menu").setAttribute("aria-expanded", String(opened));
});
document.addEventListener("click", () => { $("menu-lines").hidden = true; });
$("menu-write").addEventListener("click", () => {
  putCls("typing", !document.body.classList.contains("typing"));
  if (document.body.classList.contains("typing")) $("text").focus();
});
for (const [menu, button] of [["menu-speakers", "btn-speakers"], ["menu-screen", "btn-screen"], ["menu-exit", "btn-exit"]]) {
  $(menu).addEventListener("click", () => $(button).click());
}
$("voice-exit").addEventListener("click", () => voice.activate(false));
$("menu-orb").addEventListener("click", () => document.body.classList.toggle("orb-settings"));
$("menu-data").addEventListener("click", () => voice.data());
$("menu-panels").addEventListener("click", () => putCls("panels", !document.body.classList.contains("panels")));
putCls("typing", document.body.classList.contains("typing"));
putCls("panels", document.body.classList.contains("panels"));
$("form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const field = $("text");
  const text = field.value.trim();
  if (!text) return;
  field.value = "";
  if (COMMAND_HUSH.test(text)) { voice.hush(); orb.status("idle"); showLast("Okay, I'll be quiet."); return; }
  const asksData = /\b(show|bring up|see)\b.*\b(data|stats|statistics|hud)\b/i.test(text);
  const hidesData = /\b(hide|remove|close)\b.*\b(data|stats|statistics|hud)\b/i.test(text);
  if (asksData || hidesData) { voice.data(asksData); showLast(asksData ? "Data on screen." : "Data hidden."); return; }
  addMessage("user", text, hour());
  // Questions about what the camera sees are answered here, without sending anything to the brain.
  if (vision?.active && vision.reply) {
    const local = vision.reply(text, vision.objects || [], false);
    if (local) { addMessage("white", local, hour()); voice.say(local); return; }
  }
  voice.kick_off();
  orb.status("thinking");
  await safe(async () => {
    const body = { text, channel: "panel" };
    if ($("ai-chat").value) body.ai = $("ai-chat").value;
    // If the answer is slow, White says something so there is no silence (voice mode only).
    const FILLER = ["Hmm, let me see.", "One moment.", "Okay, checking.", "Right away, give me a second."];
    const filler = setTimeout(() => {
      if (voice.active || voice.byVoice) voice.say(FILLER[Math.floor(Math.random() * FILLER.length)]);
    }, 1500);
    let r;
    try { r = await api("/api/message", { method: "POST", body }); } finally { clearTimeout(filler); }
    if (r.data?.home) {                   // a house: drawn in the workshop (its "simulation" is not a circuit)
      await showView("workshop");
      r.text += drawHome(workshop, r.data);
    } else if (r.data?.simulation) {             // step by step assembly with explanations
      r.text = await simulateAssembly(r.data.simulation);
    } else if (r.data?.exploded) {               // the workshop does it; the text says what it really did
      await showView("workshop");
      r.text = await workshop.commandExploded(r.data.exploded);
    }
    if (r.data?.several) {                 // several workshop commands in one sentence, in order
      await showView("workshop");
      const spoken = [];
      for (const d of r.data.several) {
        if (d.exploded) spoken.push(await workshop.commandExploded(d.exploded));
        else if (d.part) { putPart(d.part); spoken.push(d.name ? `I added ${d.name}.` : "I added the part."); }
      }
      r.text = [...new Set(spoken)].join(" ");
    }
    addMessage("white", r.text, describeVia(r.via, r.tokens, r.cost_usd, r.data?.ai));
    if (r.alert) addMessage("white", r.alert, "spending alert", true);
    if (/^rule:/.test(r.via || "") && !/chat|help|hour|time/.test(r.via)) orb.status("success");   // the 3D brain turns green for a moment
    voice.say(r.text);
    if (r.pending_items?.length) await loadPendingItems();
    if (r.via === "rule:machines") await loadMachines();
    if (r.tokens) await loadSpending();
    if (r.via === "rule:delete_history" || r.via === "rule:yes") await loadHistory();
    if (r.data?.guide) teach(r.data.guide);
    if (r.data?.screen) safe(loadScreen);
    if (r.data?.models3d) { await showView("workshop"); $("search-model3d").value = r.data.query || ""; paintModels3d(r.data.models3d); }
    if (r.data?.mapping) paintNetwork(r.data.mapping);
    if (r.data?.reminder || r.data?.reminders || r.data?.reminders_listing) safe(loadReminders);
    if (r.data?.devices || r.data?.device) await safe(loadNetwork);
    if (r.data?.silence) safe(loadAlerts);
    if (r.data?.tasks) await safe(loadTasks);
    if (r.data?.fresh || r.data?.verified) await reloadCatalog();
    if (r.data?.save_project) saveProject(r.data.save_project, r.data.note || "");
    if (r.data?.project) openProject(r.data.project);
    if (r.data?.projects) { await showView("workshop"); paintProjects(r.data.projects); }
    if (r.data?.part) putPart(r.data.part);
    else if (r.data?.alternatives?.length) proposeParts(r.data.alternatives);
  });
  if (orb.statusCurrent === "thinking") orb.status("idle");
});

document.addEventListener("keydown", (ev) => {
  if (ev.key === "/" && document.activeElement !== $("text")) {
    ev.preventDefault();
    $("text").focus();
  }
});
