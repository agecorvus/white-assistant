// 3D workshop: the parts palette, the step-by-step assembly and opening the bench.
import { api } from "../api.js";
import { $, voice, element } from "./core.js";
import { mode } from "./start.js";
import { addMessage } from "./messages.js";
import { safe } from "./access.js";
import { showLast } from "./conversation.js";
import { projectChosen, loadProjects, paintCapture, saveProject, openProject, paintProblems, generateCode, lowerCode, paintPurchase } from "./projects.js";
import { showView, teach } from "./views.js";

// ---------- tabs and 3D workshop ----------

export let workshop = null;
let catalog = [];

const CATEGORIES = {
  board: "Boards", basic: "Basics", sensor: "Sensors", actuator: "Actuators",
  screen: "Screens", communication: "Communication", module: "Modules", "": "Other",
};

// Search in the browser (without asking the brain): name, aliases and function.
function withoutAccents(t) {
  return t.normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/,/g, ".");
}

export function paintPaleta(featured = []) {
  const q = withoutAccents($("search-part").value.trim());
  const words = q.split(/\s+/).filter((p) => p.length > 1);
  const asks33 = /3\.3|3v3/.test(q), asks5 = /\b5 ?v\b/.test(q);
  const groups = {};
  for (const m of catalog) {
    const text = withoutAccents([m.kind, m.name, m.fn, m.category, ...(m.alias || [])].join(" "));
    const rest = words.filter((p) => !/^(3\.3|3v3|5v|5|v)$/.test(p));
    if (rest.length && !rest.every((p) => text.includes(p))) continue;
    if ((asks33 && m.voltage?.length && !m.voltage.includes(3.3)) || (asks5 && m.voltage?.length && !m.voltage.includes(5))) continue;
    (groups[m.category || ""] ||= []).push(m);
  }
  const box = $("palette");
  box.replaceChildren();
  for (const [cat, title] of Object.entries(CATEGORIES)) {
    if (!groups[cat]) continue;
    const sec = element("div");
    sec.append(element("h3", "", title));
    const row = element("div", "palette");
    for (const m of groups[cat]) {
      const b = element("button", "button" + (m.verified === false ? " without-verify" : "") +
        (featured.includes(m.kind) ? " destacada" : ""),
        m.price != null ? `${m.name} · ${m.price.toFixed(2)} €` : m.name);
      b.title = [m.fn || m.description, m.voltage?.length ? `Voltage: ${m.voltage.join(" or ")} V` : "",
        m.price != null ? `Approximate price: ${m.price.toFixed(2)} €` : "",
        m.verified === false ? "Not verified: check its datasheet." : ""].filter(Boolean).join("\n");
      b.addEventListener("click", () => putPart(m.kind));
      row.append(b);
      if (m.verified === false) {
        // Separate button to approve it: that is the user's confirmation.
        const v = element("button", "button verify", "✔");
        v.title = `I have checked the pins of ${m.name}: approve it`;
        v.addEventListener("click", () => verifyPart(m));
        row.append(v);
      }
    }
    sec.append(row);
    box.append(sec);
  }
  if (!box.children.length) box.append(element("p", "dim", "No part matches. Ask White for it in the chat."));
}

export async function reloadCatalog() {
  catalog = await workshop.begin();
  paintPaleta();
}

async function verifyPart(m) {
  if (!confirm(`Have you checked the pins of ${m.name} against its datasheet?\nSource: ${m.source || "?"}`)) return;
  await safe(async () => {
    await api(`/api/circuits/parts/${encodeURIComponent(m.kind)}/verify`, { method: "POST" });
    addMessage("white", `${m.name} is now verified.`, "workshop");
    await reloadCatalog();
  });
}

// Assembly simulation: one part at a time, with White explaining each step. "Stop" or tapping the orb cuts it.
// putPart below also warns when a part's voltage does not match the boards in the assembly.
let simulating = false;
export async function simulateAssembly(sim) {
  await showView("workshop");
  if (simulating) return "I am already building; say \"stop\" to cancel.";
  simulating = true;
  let cut_off = false;
  const short = () => { cut_off = true; };
  window.addEventListener("white-hush", short);
  const sleep = (ms) => new Promise((ok) => {
    const t0 = Date.now();
    const id = setInterval(() => { if (cut_off || Date.now() - t0 >= ms) { clearInterval(id); ok(); } }, 100);
  });
  let placed = 0;
  try {
    for (const [i, step] of sim.steps.entries()) {
      if (cut_off) break;
      await putPart(step.part);
      placed += 1;
      const text = `Step ${i + 1} of ${sim.steps.length}: ${step.text}`;
      showLast(text);
      // No voice while building: White only speaks when asked (so it does not talk over you).
      await sleep(600); // brisk pace: the whole assembly in 3-4 seconds
    }
  } finally {
    window.removeEventListener("white-hush", short);
    simulating = false;
  }
  return cut_off ? `Simulation stopped after ${placed} ${placed === 1 ? "part" : "parts"}.`
    : `"${sim.title}" assembled: ${placed} ${placed === 1 ? "part" : "parts"}.`;
}

export async function putPart(kind) {
  await showView("workshop");
  await safe(async () => {
    // A part White has just created (e.g. a Flipper): reload the catalogue before adding it.
    if (!workshop.catalog[kind]) await workshop.begin();
    const g = workshop.addPart(kind);
    if (!g) { $("track").textContent = `I could not add "${kind}" to the workshop.`; return; }
    paintPurchase();
    const boards = [...workshop.parts.values()].map((p) => p.userData.model)
      .filter((m) => m.category === "board").map((m) => m.kind);
    const model = g.userData.model;
    // The new part against the boards; if it is a board, the parts already there against it.
    const review = model.category === "board"
      ? [...new Set([...workshop.parts.values()].map((p) => p.userData.model)
        .filter((m) => m.category !== "board").map((m) => m.kind))].map((t) => ({ kind: t, boards: [kind] }))
      : [{ kind, boards }];
    const alerts = [];
    for (const body of review) {
      alerts.push(...(await api("/api/circuits/compatibility", { method: "POST", body })).alerts);
    }
    $("track").textContent = alerts.length ? "⚠ " + alerts.join(" ") : `${g.userData.model.name} added.`;
  });
}

let barWorkshop = null;
export async function openWorkshop() {
  if (workshop) return workshop;
  const { Workshop } = await import("../workshop/workshop.js");
  workshop = new Workshop($("canvas-workshop"), api, {
    toMessage: (t) => {
      $("subtitle").textContent = t.split("\n")[0];
      addMessage("white", t, "workshop");
      voice.say(t);
    },
    toTrack: (t) => { $("track").textContent = t; },
    toProblems: (r) => { paintProblems(r); barWorkshop?.analysis(r); },
  });
  catalog = await workshop.begin();
  const { BarWorkshop } = await import("../workshop/bar.js");
  barWorkshop = new BarWorkshop(workshop, {
    bar: $("bar-workshop"), status: $("status-workshop"), inspector: $("inspector-workshop"),
  });
  paintPaleta();
  $("search-part").addEventListener("input", () => paintPaleta());
  for (const g of await api("/api/circuits/guides")) {
    const b = element("button", "button", g.title);
    b.addEventListener("click", () => teach(g.name));
    $("guides").append(b);
  }
  $("btn-code").addEventListener("click", () => safe(generateCode));
  $("btn-copy-code").addEventListener("click", () => navigator.clipboard?.writeText($("code").textContent));
  $("btn-lower-code").addEventListener("click", lowerCode);
  $("btn-remove-wires").addEventListener("click", () => workshop.removeWires());
  $("btn-drain").addEventListener("click", () => { workshop.drain(); paintPurchase(); $("subtitle").textContent = ""; });
  $("form-project").addEventListener("submit", (ev) => {
    ev.preventDefault();
    saveProject($("project-name").value.trim(), $("project-note").value.trim());
  });
  $("btn-open-project").addEventListener("click", () =>
    openProject(projectChosen, $("versions-project").value));
  $("versions-project").addEventListener("change", () => safe(() => paintCapture($("versions-project").value)));
  $("form-project").hidden = mode === "query";
  await safe(loadProjects);
  return workshop;
}
