// Settings from the panel and the welcome guide.
import { api, ErrorAccess } from "../api.js";
import { $, element } from "./core.js";
import { mode } from "./start.js";
import { askToken, safe } from "./access.js";
import { NAMES, loadSpending } from "./history.js";
import { PROVIDERS } from "./log.js";

// ---------- settings from the panel ----------

let settings = null;

function paintSettings(d) {
  settings = d;
  const v = d.values;
  $("set-name").value = v.name;
  $("set-treatment").value = v.treatment;
  for (const [id, options, value] of [["set-tone", d.options.tones, v.tone], ["set-voice", d.options.voices, v.voice]]) {
    const sel = $(id);
    sel.replaceChildren(...options.map((o) => new Option(o, o)));
    sel.value = value;
  }
  $("set-silence").value = v.silence;
  $("set-ai").value = v.ai || "auto";
  const lim = $("set-limits");
  lim.replaceChildren();
  for (const p of PROVIDERS) {
    const l = v.limits[p];
    if (!l) continue;
    const box = element("label", "", NAMES[p]);
    for (const field of ["daily", "monthly"]) {
      const inp = element("input");
      Object.assign(inp, { type: "number", min: "0", max: "1000", step: "0.5", value: String(l[field]) });
      inp.dataset.prov = p; inp.dataset.field = field;
      inp.setAttribute("aria-label", `${NAMES[p]} ${field}`);
      box.append(element("span", "dim", field), inp);
    }
    lim.append(box);
  }
  const body = $("set-permissions");
  body.replaceChildren();
  for (const h of d.tools) {
    const tr = element("tr");
    const name = element("td", "", h.name);
    name.title = h.description;
    tr.append(name);
    // Every box can only tighten: what ships as protected cannot be loosened.
    for (const [field, fixed] of [["enabled", false], ["confirm", h.confirm_of_series], ["only_admin", h.level === "admin"]]) {
      const td = element("td");
      const c = element("input");
      c.type = "checkbox";
      c.checked = h[field];
      c.disabled = fixed || mode === "query";
      c.setAttribute("aria-label", `${h.name}: ${field}`);
      c.addEventListener("change", () => safe(async () => {
        const r = await api("/api/config", { method: "PUT", body: { permissions: { [h.name]: { [field]: c.checked } } } });
        paintSettings(r);
        $("set-status").textContent = `Saved: ${h.name}.`;
      }));
      td.append(c);
      tr.append(td);
    }
    body.append(tr);
  }
  $("set-changed").textContent = d.changed_in_panel.length
    ? `Changed in the panel: ${d.changed_in_panel.join(", ")}.` : "Everything as in .env.";
}

export async function loadSettings() {
  paintSettings(await api("/api/config"));
}

// Puts the assistant's name (e.g. "White") in the panel's fixed texts.
const NAME_ORIGINAL = "White";
function rename(name) {
  if (!name || name === NAME_ORIGINAL) return;
  const jump = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let n = jump.nextNode(); n; n = jump.nextNode()) {
    if (n.nodeValue.includes(NAME_ORIGINAL) && !n.parentElement.closest("script,textarea")) {
      n.nodeValue = n.nodeValue.replaceAll(NAME_ORIGINAL, name);
    }
  }
  for (const el of document.querySelectorAll("[title],[aria-label],[placeholder]")) {
    for (const a of ["title", "aria-label", "placeholder"]) {
      const v = el.getAttribute(a);
      if (v && v.includes(NAME_ORIGINAL)) el.setAttribute(a, v.replaceAll(NAME_ORIGINAL, name));
    }
  }
  document.title = document.title.replace(NAME_ORIGINAL, name);
}
api("/api/config").then((d) => rename(d.values.name)).catch(() => {});

$("form-settings").addEventListener("submit", (e) => {
  e.preventDefault();
  const limits = {};
  for (const inp of $("set-limits").querySelectorAll("input")) {
    limits[inp.dataset.prov] = { ...(limits[inp.dataset.prov] || {}), [inp.dataset.field]: Number(inp.value) };
  }
  const body = { name: $("set-name").value, treatment: $("set-treatment").value, tone: $("set-tone").value,
    voice: $("set-voice").value, silence: $("set-silence").value, ai: $("set-ai").value, limits };
  (async () => {
    try {
      paintSettings(await api("/api/config", { method: "PUT", body }));
      $("set-status").textContent = "Saved. Already in use.";
      $("set-status").className = "dim";
      await safe(loadSpending);
    } catch (err) {
      if (err instanceof ErrorAccess) return askToken(true);
      $("set-status").textContent = `Not saved: ${err.message}`;
      $("set-status").className = "error";
    }
  })();
});

$("set-reset").addEventListener("click", () => safe(async () => {
  paintSettings(await api("/api/config/reset", { method: "POST" }));
  $("set-status").textContent = "Back to what .env says.";
}));

// ---------- welcome mode ----------

export async function showWelcome(force = false) {
  const d = await api("/api/welcome");
  if (!d.first_time && !force) return;
  const marks = { ok: "✓", missing: "✗", later: "·" };
  $("welcome-steps").replaceChildren(...d.steps.map((p) => {
    const li = element("li", p.status);
    const body = element("div", "", p.name);
    body.append(element("small", "", p.detail));
    li.append(element("span", "stamp-step", marks[p.status] || "·"), body);
    return li;
  }));
  $("welcome-following").textContent = d.following
    ? `Next step: ${d.following.following || d.following.detail}` : "Everything connected.";
  $("dialog-welcome").showModal();
}

$("dialog-welcome").addEventListener("close", () => safe(() => api("/api/welcome/view", { method: "POST" })));
$("set-welcome").addEventListener("click", () => safe(() => showWelcome(true)));
