// White's panel: chat, orb, voice mode, machines, confirmations and spending.

import { api, token, ErrorAccess } from "./api.js";
import { Orb, COLORS, STYLES } from "./orb.js";
import { ModeVoice, COMMAND_HUSH } from "./voice.js";
import { beginHandsFree } from "./microphone.js";
import "./downloads.js";
import { drawHome } from "./workshop/houses.js";

const $ = (id) => document.getElementById(id);
const orb = new Orb($("orb"), $("status-orb"));
// Speakers connected: just the core, no written chat, and White answers out loud.
const voice = new ModeVoice(orb, $);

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
function saveSphere(sphere) {
  if (mode === "query") return;
  safe(() => api("/api/config", { method: "PUT", body: { sphere } }));
}

function applySphereSaved(sphere) {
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
let brain = null;
async function putBrain(active) {
  const canvas = $("brain");
  canvas.hidden = !active;
  if (!active || brain) return;
  try {
    const { Brain } = await import("./brain.js");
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
// ---------- camera gestures (MediaPipe, local) ----------
let gestures = null;
async function toggleGestures() {
  const btn = $("btn-gestures"), panel = $("panel-gestures");
  if (gestures?.active) { gestures.stop(); return; }
  try {
    if (!gestures) {
      const { Gestures } = await import("./gestures.js");
      const { STYLES } = await import("./orb.js");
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
let vision = null;
async function toggleVision() {
  const btn = $("btn-vision"), panel = $("panel-vision");
  if (vision?.active) { vision.stop(); return; }
  try {
    if (!vision) {
      const m = await import("./vision.js");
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

let mode = "full";

// ---------- drawing helpers (always textContent: no injected HTML) ----------

function element(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

function hour(iso) {
  return iso ? iso.slice(11, 16) : new Date().toTimeString().slice(0, 5);
}

function addMessage(role, text, meta = "", alert = false) {
  const li = element("li", `msg msg-${role}${alert ? " msg-alert" : ""}`, text);
  if (meta) li.append(element("span", "msg-meta", meta));
  $("history").append(li);
  li.scrollIntoView({ block: "end" });
  if (role === "white" && window.showLast) window.showLast(text);
}

function describeVia(via, tokens, cost, ai) {
  if (via?.startsWith("rule")) return "no AI · 0 tokens";
  if (via === "claude" || via === "gemini") {
    const who = via === "gemini" ? "Gemini" : ai?.name ? `Claude ${ai.name}` : "Claude";
    const cents = typeof cost === "number" ? ` · ${(cost * 100).toFixed(2)} US cents` : "";
    return `${who} · ${tokens} tokens${cents}`;
  }
  return "";
}

// The choice in the chat's AI selector is remembered in this browser.
$("ai-chat").value = localStorage.getItem("white-ai-chat") || "";
$("ai-chat").addEventListener("change", () => localStorage.setItem("white-ai-chat", $("ai-chat").value));

// ---------- access ----------

function askToken(error = false) {
  $("error-token").hidden = !error;
  $("field-token").value = "";
  if (!$("dialog-token").open) $("dialog-token").showModal();
}

$("form-token").addEventListener("submit", (ev) => {
  ev.preventDefault();
  token.save($("field-token").value);
  $("dialog-token").close();
  begin();
});

$("btn-exit").addEventListener("click", () => {
  token.erase();
  location.reload();
});

async function safe(fn) {
  try {
    return await fn();
  } catch (e) {
    if (e instanceof ErrorAccess) askToken(true);
    else { console.warn(e); orb.status("error"); setTimeout(() => { if (orb.statusReal === "error") orb.status("idle"); }, 2600); }
  }
}

// ---------- traffic lights ----------
// One card per machine: colour + icon + text (never colour alone). Click for the detail.

// Daily report: 10 lines at most, built by the brain.
async function loadReport() {
  const d = await api("/api/report");
  $("report").replaceChildren(...(d.lines || []).map((l) => element("li", "", l)));
  $("report-hour").textContent = d.hour_configured ? `· daily at ${d.hour_configured}` : "";
}

let lightOpened = null;

async function loadLights() {
  const d = await api("/api/lights");
  const box = $("lights");
  box.replaceChildren();
  for (const eq of d.machines || []) {
    const t = element("div", `light ${eq.status}`);
    t.setAttribute("role", "button");
    t.tabIndex = 0;
    const cab = element("div", "light-cab");
    cab.append(element("span", "light-icon", eq.icon), element("b", "", eq.name),
      element("span", "light-text", eq.text));
    t.append(cab);
    t.append(element("small", "dim", eq.reasons.length ? eq.reasons[0] : "No alerts"));
    const det = element("div", "light-detail");
    det.hidden = lightOpened !== eq.name;
    const m = eq.metrics || {};
    const figures = [["CPU", m.cpu_pct, "%"], ["RAM", m.ram_pct, "%"], ["Temp.", m.temp_c, " °C"],
      ["Disk", m.disk_max_pct, "%"]].filter(([, v]) => v != null)
      .map(([n, v, u]) => `${n} ${Math.round(v)}${u}`);
    if (figures.length) det.append(element("div", "", figures.join(" · ")));
    for (const mo of eq.reasons) det.append(element("div", "", `${eq.icon} ${mo}`));
    if (eq.ip) det.append(element("small", "dim", `${eq.ip} · ${eq.online ? "online" : "no answer"}`));
    det.append(element("b", "", "White's latest actions"));
    if (!(eq.actions || []).length) det.append(element("small", "dim", "None yet"));
    for (const a of eq.actions || []) {
      det.append(element("small", "", `${a.ok ? "✔" : "✖"} ${a.action}: ${a.result}`));
    }
    t.append(det);
    const toggle = () => {
      lightOpened = lightOpened === eq.name ? null : eq.name;
      det.hidden = lightOpened !== eq.name;
    };
    t.addEventListener("click", toggle);
    t.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); toggle(); } });
    box.append(t);
  }
  if (!box.children.length) box.append(element("span", "dim", "No machines configured."));
}

// ---------- cards ----------

async function loadMachines() {
  const d = await api("/api/machines");
  const ul = $("machines");
  ul.replaceChildren();
  const alerts = [];
  for (const eq of d.machines || []) {
    const li = element("li", "machine");
    const row = element("div", "row-machine");
    row.append(element("span", `point${eq.online ? " on" : ""}`), element("span", "", eq.name),
      element("span", "ip", eq.ip));
    li.append(row);
    li.title = eq.online ? "Online" : "Off or not answering";
    // With an agent: CPU, RAM, temperature and the fullest disk.
    if (eq.agent) {
      const a = eq.agent, figures = [];
      if (a.cpu_pct != null) figures.push(`CPU ${Math.round(a.cpu_pct)} %`);
      if (a.ram_pct != null) figures.push(`RAM ${Math.round(a.ram_pct)} %`);
      if (a.temp_c != null) figures.push(`${Math.round(a.temp_c)} °C`);
      if (a.disk_max_pct != null) figures.push(`disk ${Math.round(a.disk_max_pct)} %`);
      li.append(element("small", eq.up_to_date ? "metrics" : "metrics dim", figures.join(" · ")));
    }
    ul.append(li);
  }
  if (!ul.children.length) ul.append(element("li", "dim", "No machines configured."));
}

// Alerts from the agents and the fleet, grouped by priority. Loaded apart from
// the machines so they do not wait for the pings.
async function loadAlerts() {
  paintAlerts(await api("/api/alerts/summary"));
}

// ---------- network and agents ----------

async function loadNetwork() {
  paintNetwork(await api("/api/network/mapping"));
  paintDevices(await api("/api/network/devices"));
}

// Devices seen in the agents' ARP tables: unknown ones on top.
const STATES_DEVICE = { unknown: "alert", "not reviewed": "", known: "ok" };

function paintDevices(r) {
  const ul = $("devices");
  const box = $("devices-known");
  const ulKnown = box.querySelector("ul");
  ul.replaceChildren();
  ulKnown.replaceChildren();
  const listing = r.devices || [];
  const n = (e) => listing.filter((d) => d.status === e).length;
  $("devices-summary").textContent = listing.length
    ? `· ${listing.length} (${n("unknown")} unknown)${r.training ? " · learning" : ""}` : "";
  for (const d of listing) {
    const li = element("li", STATES_DEVICE[d.status]);
    const title = d.name || (d.random ? "Random MAC (a phone?)" : d.status);
    li.append(element("div", "", `${d.ip} · ${title}`), element("small", "dim", `${d.mac} · seen by ${d.seen_by}`));
    if (d.status !== "known" && mode !== "query") {
      const b = element("button", "button button-mini", "I know it");
      b.addEventListener("click", () => knowDevice(d));
      li.append(b);
    }
    (d.status === "known" ? ulKnown : ul).append(li);
  }
  if (!ul.children.length) {
    ul.append(element("li", "dim", listing.length ? "No unknown devices." : "None seen yet (agent with ARP=1)."));
  }
  box.hidden = !ulKnown.children.length;
}

async function knowDevice(d) {
  const name = prompt(`What is ${d.ip} (${d.mac})? For example: "Ana's phone".`, d.name || "");
  if (!name || !name.trim()) return;
  await safe(async () => {
    await api(`/api/network/devices/${encodeURIComponent(d.mac)}`, { method: "POST", body: { name: name.trim() } });
    await loadNetwork();
    await safe(loadAlerts);
  });
}

function paintNetwork(nodes) {
  const ul = $("network");
  ul.replaceChildren();
  for (const n of nodes) {
    const li = element("li", "node");
    const row = element("div", "row-machine");
    row.append(element("span", `point${n.up_to_date ? " on" : ""}`), element("span", "", n.name),
      element("span", "ip", n.ip || ""));
    li.append(row);
    const marks = [];
    if (!n.agent) marks.push(["no agent", "dim"]);
    else marks.push(n.token_own ? ["own token", "ok"] : ["shared token (no tasks)", "dim"]);
    if (n.new) marks.push(["new", "alert"]);
    if (n.vanished) marks.push(["no news", "bad"]);
    if (n.terminal) marks.push(["terminal allowed", "alert"]);
    const labels = element("div", "marks");
    for (const [t, c] of marks) labels.append(element("span", `stamp ${c}`, t));
    li.append(labels);
    if (n.system || n.capacities?.length) {
      li.append(element("small", "dim", [n.system, n.capacities.join(", ")].filter(Boolean).join(" · ")));
    }
    if (mode !== "query") {
      const actions = element("div", "actions");
      const bt = element("button", "button button-mini", n.token_own ? "New token" : "Give own token");
      bt.addEventListener("click", () => tokenAgent(n.name, n.token_own));
      const term = element("button", `button button-mini${n.terminal ? " button-danger" : ""}`,
        n.terminal ? "Remove terminal" : "Allow terminal");
      term.addEventListener("click", () => terminalAgent(n.name, !n.terminal));
      // "Allow terminal" only if that machine's agent offers it (or it is already allowed, so it can be removed).
      if (n.agent) actions.append(bt, ...(n.terminal || n.capacities?.includes("terminal") ? [term] : []));
      else actions.append(bt);   // no agent: only the token, to be able to install it (the machine name is the agent's MACHINE)
      li.append(actions);
    }
    ul.append(li);
  }
  if (!nodes.length) ul.append(element("li", "dim", "I do not know any machine yet."));
}

async function tokenAgent(machine, yaHas) {
  // No confirm() here: in the desktop app browser dialogs may not show and the button "did nothing".
  await safe(async () => {
    const r = await api(`/api/agents/${encodeURIComponent(machine)}/token`, { method: "POST" });
    $("token-machine").textContent = r.machine;
    $("token-value").value = r.token;
    $("token-new").hidden = false;
    $("token-value").select();
    await loadNetwork();
  });
}

async function terminalAgent(machine, allow) {
  const text = allow
    ? `Allow the remote terminal on ${machine}? Its agent also needs TERMINAL=1, and every command will ask for confirmation.`
    : `Remove the remote terminal from ${machine}?`;
  if (!confirm(text)) return;
  await safe(async () => {
    await api(`/api/agents/${encodeURIComponent(machine)}/terminal`, { method: "POST", body: { allow } });
    await loadNetwork();
  });
}

$("btn-token-hide").addEventListener("click", () => {
  $("token-value").value = "";
  $("token-new").hidden = true;
});

const STATES_TASK = { done: "ok", failed: "error", expired: "alert", pending: "info", delivered: "info" };

async function loadTasks() {
  paintTasks(await api("/api/tasks?n=8"));
}

function paintTasks(tasks) {
  const ul = $("tasks");
  ul.replaceChildren();
  for (const t of tasks) {
    const what = [t.action, ...Object.values(t.params)].join(" ");
    const li = element("li", STATES_TASK[t.status] || "");
    li.append(element("span", "", `${t.machine} · ${what}${t.trial ? " (test)" : ""} — ${t.status}`));
    if (t.output) {
      const pre = element("pre", "output-task", t.output);
      li.append(pre);
    }
    ul.append(li);
  }
  if (!tasks.length) ul.append(element("li", "dim", "None."));
}

// Priority → colour class of the list (urgent in red, important in amber).
const CLS_PRIORITY = { urgent: "error", important: "alert", info: "dim-info" };
let silenceActive = false;

function paintAlerts(r) {
  const ul = $("alerts");
  ul.replaceChildren();
  for (const g of r.groups || []) {
    const li = element("li", CLS_PRIORITY[g.priority] || "alert");
    li.append(element("span", `priority ${g.priority}`, g.priority),
      element("span", "", ` ${g.machines.join(", ")}: ${g.message}`));
    ul.append(li);
  }
  if (!(r.groups || []).length) ul.append(element("li", "dim", "No alerts."));
  paintSilence(r.silence || {});
}

function paintSilence(s) {
  silenceActive = !!s.active;
  const until = s.until ? s.until.slice(11, 16) : "";
  $("silence").textContent = s.active
    ? `Quiet until ${until}${s.reason === "band" ? " (schedule)" : ""}: urgent only.`
    : (s.band ? `Quiet hours ${s.band.replace("-", " to ")}.` : "");
  $("btn-silence").textContent = s.active && s.reason === "manual" ? "Unmute" : "Mute 1 h";
  $("btn-silence").dataset.manual = s.active && s.reason === "manual" ? "1" : "";
}

async function toggleSilence() {
  const minutes = $("btn-silence").dataset.manual ? 0 : 60;
  paintSilence(await api("/api/alerts/silence", { method: "POST", body: { minutes } }));
}

// Popups: each alert shows once (the brain respects quiet hours).
async function checkNewItems() {
  for (const a of await api("/api/alerts/new_items")) popup(a);
}

function popup(a) {
  const box = element("div", `popup ${a.priority}`);
  if (a.machine?.startsWith("reminder ")) {
    // Reminders have their own title and stay until you close them.
    box.append(element("strong", "", "Reminder"), element("span", "", ` ${a.message.replace(/^Reminder: /, "")}`));
    safe(loadReminders);
  } else {
    box.append(element("strong", "", a.priority === "urgent" ? "⚠ Urgent" : "Alert"),
      element("span", "", ` ${a.machine}: ${a.message}`));
  }
  box.addEventListener("click", () => box.remove());
  $("popups").append(box);
  if (a.priority !== "urgent") setTimeout(() => box.remove(), 15000);
}

// ---------- reminders ----------

function whenReminder(r) {
  if (r.status === "notified") return `went off at ${hour(r.triggered)}${r.reason && r.reason !== "hour" ? ` (${r.reason})` : ""}`;
  if (r.kind === "hour") return `${r.at.slice(8, 10)}/${r.at.slice(5, 7)} at ${r.at.slice(11, 16)}`;
  if (r.kind === "machine") return `when ${r.machine} turns on`;
  return `when ${r.context}`;
}

async function loadReminders() {
  const listing = await api("/api/reminders");
  const ul = $("reminders");
  ul.replaceChildren();
  for (const r of listing) {
    const li = element("li", r.status === "notified" ? "alert" : "");
    li.append(element("div", "", `${r.id}. ${r.text}`), element("small", "dim", whenReminder(r)));
    if (mode !== "query") {
      const b = element("button", "button button-mini", r.status === "notified" ? "Done" : "Remove");
      b.addEventListener("click", () => safe(async () => {
        await api(`/api/reminders/${r.id}/remove`, { method: "POST" });
        await loadReminders();
        await safe(loadAlerts);
      }));
      li.append(b);
    }
    ul.append(li);
  }
  if (!listing.length) ul.append(element("li", "dim", 'None. Try: "remind me to buy resistors when I open the Arduino project".'));
}

// What the user does in the panel is also context for the reminders.
async function context(event) {
  const r = await api("/api/context", { method: "POST", body: { event } });
  if (r.reminders?.length) {
    const text = r.reminders.map((x) => `Reminder: ${x.text}`).join("\n");
    addMessage("white", text, "reminder");   // written only: White does not speak unless called
    await loadReminders();
  }
}

async function loadPendingItems() {
  const listing = await api("/api/pending_items");
  const ul = $("pending_items");
  ul.replaceChildren();
  for (const p of listing) {
    const li = element("li", "pending");
    li.append(element("p", "", p.summary), element("small", "", `Asked from ${p.channel} at ${hour(p.ts)}`));
    const actions = element("div", "actions");
    if (mode !== "query") {
      const yes = element("button", "button", "Confirm");
      yes.addEventListener("click", () => resolve(p.id, "confirm"));
      actions.append(yes);
    }
    const no = element("button", "button button-danger", "Cancel");
    no.addEventListener("click", () => resolve(p.id, "cancel"));
    actions.append(no);
    li.append(actions);
    ul.append(li);
  }
  if (!listing.length) ul.append(element("li", "dim", "Nothing pending."));
}

async function resolve(id, action) {
  await safe(async () => {
    const r = await api(`/api/pending_items/${id}/${action}`, { method: "POST" });
    addMessage("white", r.text, action === "confirm" ? "confirmation" : "cancellation");
    voice.say(r.text);
    if (r.data?.verified) await reloadCatalog();
    if (r.data?.tasks) await loadTasks();
    await loadPendingItems();
  });
}

const NAMES = { claude: "Claude", gemini: "Gemini", gpt: "GPT" };

async function loadSpending() {
  const d = await api("/api/spending");
  const ul = $("spending");
  ul.replaceChildren();
  let total = 0, alert_box = false;
  for (const [p, g] of Object.entries(d.summary)) {
    total += g.month_usd;
    const li = element("li");
    const block = element("div");
    block.style.width = "100%";
    const row = element("div");
    row.style.display = "flex";
    row.style.justifyContent = "space-between";
    row.append(element("span", g.active ? "" : "dim", NAMES[p]),
      element("span", "", g.active || g.month_usd ? `${g.month_usd.toFixed(2)} / ${g.limit_monthly_usd.toFixed(2)} $` : "not set up"));
    const bar = element("div", "bar-spending");
    const filler = element("i");
    const pct = g.limit_monthly_usd ? Math.min(100, (g.month_usd / g.limit_monthly_usd) * 100) : 0;
    filler.style.width = `${pct}%`;
    if (pct >= 80) { filler.style.background = "var(--alert)"; alert_box = true; }
    bar.append(filler);
    block.append(row, bar);
    li.append(block);
    ul.append(li);
  }
  const chip = $("chip-spending");
  chip.textContent = `AI: $${total.toFixed(2)} this month`;
  chip.classList.toggle("chip-alert-box", alert_box);
}

async function loadHistory() {
  const rows = await api("/api/history?n=50");
  $("history").replaceChildren();
  for (const f of rows) {
    addMessage(f.role === "user" ? "user" : "white", f.text,
      `${hour(f.ts)}${f.channel !== "panel" ? " · " + f.channel : ""}`);
  }
}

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
function showLast(text) {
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

// ---------- tabs and 3D workshop ----------

let workshop = null;
let catalog = [];

const CATEGORIES = {
  board: "Boards", basic: "Basics", sensor: "Sensors", actuator: "Actuators",
  screen: "Screens", communication: "Communication", module: "Modules", "": "Other",
};

// Search in the browser (without asking the brain): name, aliases and function.
function withoutAccents(t) {
  return t.normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/,/g, ".");
}

function paintPaleta(featured = []) {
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

async function reloadCatalog() {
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
async function simulateAssembly(sim) {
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

async function putPart(kind) {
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

// ---------- 3D model library ----------

const NAME_CAT_3D = { drones: "drones and planes", electronics: "electronics", mechanics: "mechanics", space: "space", electricity: "electricity",
  computers: "computers", robots: "robots", sensors: "sensors", hydraulics: "hydraulics" };

function paintModels3d(listing) {
  const ul = $("models3d");
  ul.replaceChildren();
  $("models3d-status").textContent = listing.length ? `${listing.length} models. Click one to put it in the workshop.` : "Nothing matches those words.";
  for (const m of listing) {
    const b = element("button", "button button-sec model3d", m.name.replace(/_/g, " "));
    b.title = `${m.family || ""} · ${NAME_CAT_3D[m.category] || m.category} · ${m.format.toUpperCase()} · ${Math.round(m.bytes / 1024)} KB\nLicence: ${m.license}`;
    b.addEventListener("click", () => safe(async () => {
      $("models3d-status").textContent = `Loading ${m.name}…`;
      await showView("workshop");
      try {
        await workshop.addModel(m);
      } catch (e) {
        $("models3d-status").textContent = `I could not open ${m.name}: ${e.message || e}`;
        throw e;
      }
      $("models3d-status").textContent = `${m.name} is in the workshop (${m.license}).`;
    }));
    const li = element("li");
    li.append(b, element("span", "dim", ` ${NAME_CAT_3D[m.category] || m.category}`));
    ul.append(li);
  }
}

$("btn-photo3d").addEventListener("click", () => $("photo3d-file").click());
$("photo3d-file").addEventListener("change", () => safe(async () => {
  const f = $("photo3d-file").files[0];
  if (!f) return;
  $("photo3d-status").textContent = "Converting to 3D…";
  try {
    await workshop.addPhoto(f, $("photo3d-mode").value);
    $("photo3d-status").textContent = "Done: rotate it with a finger or the mouse, and zoom with the wheel or two fingers.";
  } catch (e) {
    $("photo3d-status").textContent = `I could not: ${e.message || e}`;
  }
  $("photo3d-file").value = "";
}));

$("form-models3d").addEventListener("submit", (ev) => {
  ev.preventDefault();
  const q = $("search-model3d").value.trim();
  if (!q) return;
  safe(async () => {
    $("models3d-status").textContent = "Searching…";
    paintModels3d((await api(`/api/models3d?q=${encodeURIComponent(q)}&n=30`)).models);
  });
});

async function proposeParts(alternatives) {
  await showView("workshop");
  $("search-part").value = "";
  paintPaleta(alternatives.map((a) => a.kind));
  $("track").textContent = "I have highlighted the parts that fit: click the one you want.";
}

let barWorkshop = null;
async function openWorkshop() {
  if (workshop) return workshop;
  const { Workshop } = await import("./workshop/workshop.js");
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
  const { BarWorkshop } = await import("./workshop/bar.js");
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

// ---------- workshop projects (Obsidian vault) ----------

let projectChosen = null;
const ICONS = { works: "✔", "works with warnings": "⚠", "does not work": "✖" };

async function loadProjects() {
  paintProjects(await api("/api/projects"));
}

function paintProjects(listing) {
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

async function paintCapture(version) {
  const img = $("capture-project");
  try {
    const r = await api(`/api/projects/${encodeURIComponent(projectChosen)}/capture?version=${encodeURIComponent(version)}`);
    img.src = r.image;
    img.hidden = false;
  } catch {
    img.hidden = true; // that version has no capture
  }
}

async function saveProject(name, note = "") {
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

async function openProject(name, version = "") {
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

function paintProblems(r) {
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
async function generateCode() {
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

function lowerCode() {
  const blob = new Blob([$("code").textContent], { type: "text/plain" });
  const a = element("a");
  a.href = URL.createObjectURL(blob);
  a.download = "assembly.ino";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}

function paintPurchase() {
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

async function showView(name) {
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

async function teach(guide) {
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

$("btn-silence").addEventListener("click", () => safe(toggleSilence));

// ---------- full screen ----------

$("btn-screen").addEventListener("click", () => {
  if (document.fullscreenElement) document.exitFullscreen();
  else document.documentElement.requestFullscreen().catch(() => {});
});

// ---------- searchable log ----------

const PROVIDERS = ["claude", "gemini", "gpt"];
let logBefore = null;   // id of the oldest row shown, for "see more"

function hourShort(ts) {
  return `${ts.slice(8, 10)}/${ts.slice(5, 7)} ${ts.slice(11, 16)}`;
}

async function loadLog(more = false) {
  const params = new URLSearchParams({ n: "100" });
  if ($("reg-errors").checked) params.set("errors", "true");
  const q = $("reg-search").value.trim();
  if (q) params.set("q", q);
  if (more && logBefore) params.set("before", String(logBefore));
  const d = await api(`/api/log?${params}`);
  const body = $("reg-rows");
  if (!more) body.replaceChildren();
  for (const a of d.actions) {
    const tr = element("tr", a.ok ? "" : "failure");
    const ai = a.ai && a.ai !== "none" ? `${a.ai}${a.cost ? " " + Number(a.cost).toFixed(4) : ""}` : "";
    const status = a.status && a.status !== "ok" ? `[${a.status}] ` : "";
    const cellUndo = element("td");
    if (a.reversible) {
      const b = element("button", "button button-sec", "Undo");
      b.type = "button";
      b.addEventListener("click", async () => {
        b.disabled = true;
        try {
          const r = await api(`/api/log/${a.id}/undo`, { method: "POST" });
          b.textContent = r.ok ? "Undone" : "Could not";
          b.title = r.text || "";
        } catch (e) { b.textContent = "Error"; }
        loadLog();
      });
      cellUndo.append(b);
    }
    tr.append(element("td", "hour", hourShort(a.ts)), element("td", "", a.who), element("td", "dim", a.channel),
      element("td", "dim", a.command || ""), element("td", "acc", a.action),
      element("td", "res", status + (a.result || "")), element("td", "dim", ai), cellUndo);
    body.append(tr);
  }
  if (!body.children.length) {
    const tr = element("tr");
    const td = element("td", "dim", "Nothing matches that filter.");
    td.colSpan = 8;
    tr.append(td);
    body.append(tr);
  }
  logBefore = d.actions.length ? d.actions[d.actions.length - 1].id : logBefore;
  $("reg-more").hidden = d.actions.length < 100;
  $("reg-errors-today").textContent = d.errors_today
    ? `${d.errors_today} error(s) today. Tick "Errors only" to see them.` : "No errors today.";
  $("reg-errors-today").className = d.errors_today ? "error" : "dim";
  paintSpendingLog(d.spending, d.spending_days);
  paintCallsAI(d.calls_ai || []);
}

function paintCallsAI(calls) {
  const body = $("reg-ai");
  body.replaceChildren();
  for (const l of calls) {
    const tr = element("tr");
    const model = l.model.replace("claude-", "").replace(/-(\d)-(\d)$/, " $1.$2");
    tr.append(element("td", "hour", hourShort(l.ts)), element("td", "", model),
      element("td", "dim", String(l.tokens_in + l.tokens_out)),
      element("td", "", `${(l.cost_usd * 100).toFixed(2)} ¢`), element("td", "res", l.reason || ""));
    body.append(tr);
  }
  if (!calls.length) {
    const tr = element("tr");
    const td = element("td", "dim", "Nothing has gone to the AI yet.");
    td.colSpan = 5;
    tr.append(td);
    body.append(tr);
  }
}

function paintSpendingLog(summary, days) {
  const ul = $("reg-spending");
  ul.replaceChildren();
  for (const p of PROVIDERS) {
    const g = summary[p];
    if (!g) continue;
    const li = element("li", g.active ? "" : "dim",
      `${NAMES[p]}: today $${g.today_usd.toFixed(3)} of ${g.limit_daily_usd} · month $${g.month_usd.toFixed(2)} of ${g.limit_monthly_usd}`
      + (g.active ? "" : " (no key)"));
    ul.append(li);
  }
  // Stacked bar chart per day (30 days), scaled to the day with most spending.
  const byDay = new Map();
  const today = new Date();
  for (let i = 29; i >= 0; i--) {
    const f = new Date(today.getFullYear(), today.getMonth(), today.getDate() - i);
    const key = `${f.getFullYear()}-${String(f.getMonth() + 1).padStart(2, "0")}-${String(f.getDate()).padStart(2, "0")}`;
    byDay.set(key, {});
  }
  for (const d of days) if (byDay.has(d.day)) byDay.get(d.day)[d.provider] = d.cost_usd;
  const maximum = Math.max(0.0001, ...[...byDay.values()].map((v) => Object.values(v).reduce((a, b) => a + b, 0)));
  const chart = $("reg-chart");
  chart.replaceChildren();
  for (const [day, v] of byDay) {
    const col = element("div", "day");
    const total = Object.values(v).reduce((a, b) => a + b, 0);
    col.title = `${day.slice(8)}/${day.slice(5, 7)}: ${total.toFixed(3)} $`;
    for (const p of PROVIDERS) {
      if (!v[p]) continue;
      const tramo = element("div", `segment prov-${p}`);
      tramo.style.height = `${(v[p] / maximum) * 100}%`;
      col.append(tramo);
    }
    chart.append(col);
  }
  const legend = $("reg-legend");
  legend.replaceChildren(...PROVIDERS.map((p) => {
    const s = element("span", "", NAMES[p]);
    s.prepend(element("i", `prov-${p}`));
    return s;
  }), element("span", "", `max. $${maximum.toFixed(3)}/day`));
}

$("filter-log").addEventListener("submit", (e) => {
  e.preventDefault();
  logBefore = null;
  safe(() => loadLog());
});
$("reg-errors").addEventListener("change", () => { logBefore = null; safe(() => loadLog()); });
$("reg-more").addEventListener("click", () => safe(() => loadLog(true)));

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

async function loadSettings() {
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

async function showWelcome(force = false) {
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

// ---------- White watches the screen (agents/screen) ----------

let screenLooking = null;

async function loadScreen() {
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
async function loadStatusWhite() {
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

async function begin() {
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
import("./camera.js").then((m) => m.beginCamera({ $, workshop: () => workshop })).catch((e) => console.warn("Camera:", e));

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
