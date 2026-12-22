// Workshop projects (Obsidian vault), problems, code and shopping list.
import { api, ErrorAccess } from "../api.js";
import { $, element } from "./core.js";
import { addMessage } from "./messages.js";
import { safe } from "./access.js";
import { workshop } from "./parts.js";
import { showView } from "./views.js";

// ---------- workshop projects (Obsidian vault) ----------

export let projectChosen = null;
const ICONS = { works: "✔", "works with warnings": "⚠", "does not work": "✖" };

export async function loadProjects() {
  paintProjects(await api("/api/projects"));
}

export function paintProjects(listing) {
  const ul = $("projects");
  ul.replaceChildren();
  for (const p of listing) {
    const li = element("li", p.name === projectChosen ? "chosen" : "");
    const b = element("button", "link-project", `${ICONS[p.status] || "•"} ${p.name}`);
    b.title = `${p.versions} version(s) · ${p.updated.replace("T", " ")}`;
    b.addEventListener("click", () => safe(() => chooseProject(p.name)));
    li.append(b, element("span", "dim", ` ${p.versions} v.`));
    ul.append(li);
  }
  if (!listing.length) ul.append(element("li", "dim", "No saved projects."));
}

async function chooseProject(name) {
  const p = await api(`/api/projects/${encodeURIComponent(name)}`);
  projectChosen = p.name;
  $("project-name").value = p.name;
  const sel = $("versions-project");
  sel.replaceChildren();
  for (const v of p.versions) {
    const date = v.date.replace("T", " ").slice(0, 16);
    const o = element("option", "", `${date} · ${v.status}${v.note ? " · " + v.note : ""}`);
    o.value = v.version;
    sel.append(o);
  }
  $("detail-project").hidden = false;
  for (const li of $("projects").children) {
    li.classList.toggle("chosen", li.firstChild?.textContent.endsWith(" " + p.name));
  }
  await paintCapture(sel.value);
  return p;
}

export async function paintCapture(version) {
  const img = $("capture-project");
  try {
    const r = await api(`/api/projects/${encodeURIComponent(projectChosen)}/capture?version=${encodeURIComponent(version)}`);
    img.src = r.image;
    img.hidden = false;
  } catch {
    img.hidden = true; // that version has no capture
  }
}

export async function saveProject(name, note = "") {
  await showView("workshop");
  await safe(async () => {
    if (!name) throw new Error("Give the project a name.");
    if (!workshop.parts.size) throw new Error("The workshop is empty: add parts before saving.");
    const r = await api("/api/projects", {
      method: "POST",
      body: { name, note, assembly: workshop.status(), capture: workshop.capture() },
    });
    $("project-note").value = "";
    addMessage("white", `Saved "${r.name}" in Obsidian (version ${r.version}, ${r.status}).`, "workshop");
    await loadProjects();
    await chooseProject(r.name);
  });
}

export async function openProject(name, version = "") {
  await showView("workshop");
  await safe(async () => {
    const path = `/api/projects/${encodeURIComponent(name)}` + (version ? `?version=${encodeURIComponent(version)}` : "");
    const p = await api(path);
    const missed = workshop.load(p.assembly);
    paintPurchase();
    await chooseProject(p.name);
    $("versions-project").value = p.version;
    $("subtitle").textContent = `${p.name} · ${p.date.replace("T", " ").slice(0, 16)}`;
    $("track").textContent = missed.length
      ? `⚠ These parts are no longer in the catalogue: ${missed.join(", ")}.`
      : `Project "${p.name}" opened.`;
  });
}

export function paintProblems(r) {
  const ul = $("problems"), see = $("verdict"), corr = $("currents");
  ul.replaceChildren();
  corr.replaceChildren();
  see.hidden = !r;
  if (!r) return ul.append(element("li", "dim", "No wires yet."));
  const cls = { "works": "works", "works with warnings": "alerts", "does not work": "no-works" }[r.status] || "alerts";
  see.className = `verdict ${cls}`;
  see.textContent = { works: "✔ Works", alerts: "⚠ Works with warnings", "no-works": "✖ Does not work" }[cls]
    + (r.verified === false ? " · some parts are not verified" : "");
  if (!r.problems.length) ul.append(element("li", "ok", "I see no problems."));
  // Errors first, then warnings and information last.
  const command = { error: 0, alert: 1, info: 2 };
  for (const p of [...r.problems].sort((a, b) => command[a.level] - command[b.level])) ul.append(element("li", p.level, p.message));
  for (const c of r.currents || []) {
    const cls = c.limit && c.ma > c.limit ? "excesiva" : c.limit && c.ma > c.limit * 0.5 ? "high" : "";
    const li = element("li", cls);
    li.append(element("span", "", c.pin),
      element("span", "", `${Math.round(c.ma)} mA` + (c.pico_ma > c.ma ? ` (peak ${Math.round(c.pico_ma)})` : "")
        + (c.limit ? ` / ${c.limit}` : "")));
    corr.append(li);
  }
  paintPurchase();
}

// .ino code: the brain generates it (templates, 0 tokens) with the pins of the assembly.
export async function generateCode() {
  const notes = $("notes-code");
  notes.replaceChildren();
  let r;
  try {
    r = await api("/api/circuits/code", { method: "POST", body: workshop.assembly() });
  } catch (err) {
    if (err instanceof ErrorAccess) throw err;
    notes.append(element("li", "error", err.message || "The code could not be generated."));
    for (const id of ["code", "btn-copy-code", "btn-lower-code"]) $(id).hidden = true;
    return;
  }
  for (const n of r.notes) notes.append(element("li", r.ok ? "" : "error", n));
  $("code").textContent = r.code;
  for (const id of ["code", "btn-copy-code", "btn-lower-code"]) $(id).hidden = false;
}

export function lowerCode() {
  const blob = new Blob([$("code").textContent], { type: "text/plain" });
  const a = element("a");
  a.href = URL.createObjectURL(blob);
  a.download = "assembly.ino";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

export function paintPurchase() {
  const ul = $("purchase");
  ul.replaceChildren();
  const listing = workshop ? workshop.listingPurchase() : [];
  if (!listing.length) return ul.append(element("li", "dim", "Add parts to the workshop."));
  for (const item of listing) {
    const li = element("li");
    const a = element("a", "", `${item.n} × ${item.name}`);
    a.href = item.link;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    li.append(a);
    ul.append(li);
  }
}
