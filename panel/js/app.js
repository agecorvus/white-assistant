// Panel de White: chat, bola, modo voz, equipos, confirmaciones y gasto.

import { api, token, ErrorAccess } from "./api.js";
import { Orb, COLORS, STYLES } from "./orb.js";
import { ModeVoice, COMMAND_HUSH } from "./voice.js";
import { beginHandsFree } from "./microphone.js";
import "./downloads.js";
import { drawHome } from "./workshop/houses.js";

const $ = (id) => document.getElementById(id);
const orb = new Orb($("orb"), $("status-orb"));
// Altavoces conectados: solo el núcleo, sin chat escrito, y White contesta en voz alta.
const voice = new ModeVoice(orb, $);

// ---------- color y estilo de la esfera (se guardan en este navegador) ----------

function prepareSettingsOrb() {
  const selColor = $("orb-color"), selStyle = $("orb-style"), free = $("orb-color-free");
  for (const name of Object.keys(COLORS)) selColor.append(new Option(name, name));
  selColor.append(new Option("personalizado", "personalizado"));
  for (const [key, e] of Object.entries(STYLES)) selStyle.append(new Option(e.title, key));

  const current = orb.configure({}, false);
  const isFree = !(current.color in COLORS);
  selColor.value = isFree ? "personalizado" : current.color;
  free.value = isFree ? current.color : COLORS[current.color];
  selStyle.value = current.style;

  selColor.addEventListener("change", () => {
    const color = selColor.value === "personalizado" ? free.value : selColor.value;
    orb.configure({ color });
    if (selColor.value !== "personalizado") free.value = COLORS[selColor.value];
  });
  free.addEventListener("input", () => {
    selColor.value = "personalizado";
    orb.configure({ color: free.value });
  });
  selStyle.addEventListener("change", () => {
    orb.configure({ style: selStyle.value });
    saveSphere({ style: selStyle.value });
  });
  selColor.addEventListener("change", () => saveSphere({ color: orb.configure({}, false).color }));
  free.addEventListener("change", () => saveSphere({ color: free.value }));
}

// La esfera también se guarda en White (ajustes del panel): así sale igual en todos los navegadores.
function saveSphere(sphere) {
  if (mode === "query") return;
  safe(() => api("/api/config", { method: "PUT", body: { sphere } }));
}

function applySphereSaved(sphere) {
  if (!sphere || (!sphere.color && !sphere.style)) return;
  const current = orb.configure(sphere);
  const selColor = $("orb-color"), free = $("orb-color-free");
  const isFree = !(current.color in COLORS);
  selColor.value = isFree ? "personalizado" : current.color;
  if (isFree) free.value = current.color;
  $("orb-style").value = current.style;
}
prepareSettingsOrb();

// ---------- cerebro holográfico 3D (estilo «cerebro» de la bola) ----------
// Su propio lienzo WebGL encima de la bola; solo se carga (Three.js) cuando se elige ese estilo.
let brain = null;
async function putBrain(active) {
  const canvas = $("brain");
  canvas.hidden = !active;
  if (!active || brain) return;
  try {
    const { Brain } = await import("./brain.js");
    brain = new Brain(canvas);
    brain.status(orb.statusReal || orb.statusCurrent);
    window.brain = brain;     // para los gestos y la consola de pruebas
  } catch (err) {
    console.warn("Cerebro 3D no disponible:", err);
    canvas.hidden = true;
    orb.configure({ style: "white" });
  }
}
orb.toChange = (kind, value) => {
  if (kind === "style") putBrain(value === "brain");
  else if (kind === "status") {
    brain?.status(value);
    // Éxito y error son avisos breves: la bola vuelve sola a reposo.
    if (value === "success" || value === "error") setTimeout(() => { if (orb.statusReal === value) orb.status("idle"); }, value === "error" ? 2600 : 1800);
  }
  else if (kind === "amplitude") brain?.amplitude(value);
};
if (orb.style === "brain") putBrain(true);
// ---------- gestos con la cámara (MediaPipe, local) ----------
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
      puts("g-smoothed", gestures.cfg.smoothed); puts("g-gripper", gestures.cfg.thresholdGripper); puts("g-frames", gestures.cfg.framesConfirm);
      puts("g-mirror", gestures.cfg.mirror); puts("g-slide", gestures.cfg.slideChangesStyle);
      $("g-smoothed").oninput = (e) => gestures.configure({ smoothed: +e.target.value });
      $("g-gripper").oninput = (e) => gestures.configure({ thresholdGripper: +e.target.value });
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

// ---------- visión de objetos (MediaPipe ObjectDetector, local) ----------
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
  } catch (e) { console.warn("Visión:", e); }
}
$("btn-vision").addEventListener("click", toggleVision);
$("btn-vision-stop").addEventListener("click", () => vision?.stop());

let mode = "full";

// ---------- utilidades de dibujo (siempre textContent: nada de HTML inyectado) ----------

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
  const li = element("li", `msg msg-${role}${alert ? " msg-aviso" : ""}`, text);
  if (meta) li.append(element("span", "msg-meta", meta));
  $("history").append(li);
  li.scrollIntoView({ block: "end" });
  if (role === "white" && window.showLast) window.showLast(text);
}

function describeVia(via, tokens, cost, ai) {
  if (via?.startsWith("rule")) return "sin IA · 0 tokens";
  if (via === "claude" || via === "gemini") {
    const who = via === "gemini" ? "Gemini" : ai?.name ? `Claude ${ai.name}` : "Claude";
    const euros = typeof cost === "number" ? ` · ${(cost * 100).toFixed(2)} cént. de $` : "";
    return `${who} · ${tokens} tokens${euros}`;
  }
  return "";
}

// Lo elegido en el selector del chat se recuerda en este navegador.
$("ai-chat").value = localStorage.getItem("white-ai-chat") || "";
$("ai-chat").addEventListener("change", () => localStorage.setItem("white-ai-chat", $("ai-chat").value));

// ---------- acceso ----------

function askToken(error = false) {
  $("error-token").hidden = !error;
  $("field-token").value = "";
  if (!$("dialogo-token").open) $("dialogo-token").showModal();
}

$("form-token").addEventListener("submit", (ev) => {
  ev.preventDefault();
  token.save($("field-token").value);
  $("dialogo-token").close();
  begin();
});

$("btn-salir").addEventListener("click", () => {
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

// ---------- semáforos (punto 14) ----------
// Una tarjeta por equipo: color + icono + texto (nunca solo color). Al pulsar, el detalle.

// Informe del día (punto 15): máximo 10 líneas, calculado en el cerebro.
async function loadReport() {
  const d = await api("/api/report");
  $("report").replaceChildren(...(d.lines || []).map((l) => element("li", "", l)));
  $("report-hour").textContent = d.hour_configured ? `· diario a las ${d.hour_configured}` : "";
}

let lightOpened = null;

async function loadLights() {
  const d = await api("/api/lights");
  const box = $("lights");
  box.replaceChildren();
  for (const eq of d.machines || []) {
    const t = element("div", `semaforo ${eq.status}`);
    t.setAttribute("role", "button");
    t.tabIndex = 0;
    const cab = element("div", "light-cab");
    cab.append(element("span", "light-icon", eq.icon), element("b", "", eq.name),
      element("span", "light-text", eq.text));
    t.append(cab);
    t.append(element("small", "dim", eq.reasons.length ? eq.reasons[0] : "Sin avisos"));
    const det = element("div", "light-detail");
    det.hidden = lightOpened !== eq.name;
    const m = eq.metrics || {};
    const figures = [["CPU", m.cpu_pct, "%"], ["RAM", m.ram_pct, "%"], ["Temp.", m.temp_c, " °C"],
      ["Disk", m.disk_max_pct, "%"]].filter(([, v]) => v != null)
      .map(([n, v, u]) => `${n} ${Math.round(v)}${u}`);
    if (figures.length) det.append(element("div", "", figures.join(" · ")));
    for (const mo of eq.reasons) det.append(element("div", "", `${eq.icon} ${mo}`));
    if (eq.ip) det.append(element("small", "dim", `${eq.ip} · ${eq.online ? "on" : "sin respuesta"}`));
    det.append(element("b", "", "Últimas acciones de White"));
    if (!(eq.actions || []).length) det.append(element("small", "dim", "Ninguna todavía"));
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
  if (!box.children.length) box.append(element("span", "dim", "Sin equipos configurados."));
}

// ---------- tarjetas ----------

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
    li.title = eq.online ? "OnState" : "Apagado o sin respuesta";
    // Con agente (fase 2): CPU, RAM, temperatura y el disco más lleno.
    if (eq.agent) {
      const a = eq.agent, figures = [];
      if (a.cpu_pct != null) figures.push(`CPU ${Math.round(a.cpu_pct)} %`);
      if (a.ram_pct != null) figures.push(`RAM ${Math.round(a.ram_pct)} %`);
      if (a.temp_c != null) figures.push(`${Math.round(a.temp_c)} °C`);
      if (a.disk_max_pct != null) figures.push(`disco ${Math.round(a.disk_max_pct)} %`);
      li.append(element("small", eq.up_to_date ? "metrics" : "metricas tenue", figures.join(" · ")));
    }
    ul.append(li);
  }
  if (!ul.children.length) ul.append(element("li", "dim", "No hay equipos configurados."));
}

// Avisos de los agentes y de la flota, agrupados por prioridad. Van aparte de
// los equipos para no esperar a los pings.
async function loadAlerts() {
  paintAlerts(await api("/api/alerts/summary"));
}

// ---------- red y agentes (fase 2 bis) ----------

async function loadNetwork() {
  paintNetwork(await api("/api/network/mapping"));
  paintDevices(await api("/api/network/devices"));
}

// Dispositivos vistos en la tabla ARP de los agentes: los desconocidos arriba.
const STATES_DEVICE = { unknown: "alert", "sin revisar": "", known: "ok" };

function paintDevices(r) {
  const ul = $("devices");
  const box = $("devices-known");
  const ulKnown = box.querySelector("ul");
  ul.replaceChildren();
  ulKnown.replaceChildren();
  const listing = r.devices || [];
  const n = (e) => listing.filter((d) => d.status === e).length;
  $("devices-summary").textContent = listing.length
    ? `· ${listing.length} (${n("unknown")} desconocidos)${r.training ? " · aprendiendo" : ""}` : "";
  for (const d of listing) {
    const li = element("li", STATES_DEVICE[d.status]);
    const title = d.name || (d.random ? "MAC aleatoria (¿móvil?)" : d.status);
    li.append(element("div", "", `${d.ip} · ${title}`), element("small", "dim", `${d.mac} · visto por ${d.seen_by}`));
    if (d.status !== "known" && mode !== "query") {
      const b = element("button", "boton boton-mini", "Lo conozco");
      b.addEventListener("click", () => knowDevice(d));
      li.append(b);
    }
    (d.status === "known" ? ulKnown : ul).append(li);
  }
  if (!ul.children.length) {
    ul.append(element("li", "dim", listing.length ? "Ningún desconocido." : "Ninguno visto todavía (agente con ARP=1)."));
  }
  box.hidden = !ulKnown.children.length;
}

async function knowDevice(d) {
  const name = prompt(`¿Qué es ${d.ip} (${d.mac})? Por ejemplo: «móvil de Ana».`, d.name || "");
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
    if (!n.agent) marks.push(["sin agente", "dim"]);
    else marks.push(n.token_own ? ["token propio", "ok"] : ["token común (sin tareas)", "dim"]);
    if (n.fresh) marks.push(["fresh", "alert"]);
    if (n.vanished) marks.push(["sin noticias", "bad"]);
    if (n.terminal) marks.push(["terminal autorizada", "alert"]);
    const labels = element("div", "marks");
    for (const [t, c] of marks) labels.append(element("span", `marca ${c}`, t));
    li.append(labels);
    if (n.system || n.capacities?.length) {
      li.append(element("small", "dim", [n.system, n.capacities.join(", ")].filter(Boolean).join(" · ")));
    }
    if (mode !== "query") {
      const actions = element("div", "actions");
      const bt = element("button", "boton boton-mini", n.token_own ? "Nuevo token" : "Dar token propio");
      bt.addEventListener("click", () => tokenAgent(n.name, n.token_own));
      const term = element("button", `boton boton-mini${n.terminal ? " boton-peligro" : ""}`,
        n.terminal ? "Quitar terminal" : "Autorizar terminal");
      term.addEventListener("click", () => terminalAgent(n.name, !n.terminal));
      // «Autorizar terminal» solo si el agente de ese equipo la ofrece (o ya está autorizada, para poder quitarla).
      if (n.agent) actions.append(bt, ...(n.terminal || n.capacities?.includes("terminal") ? [term] : []));
      else actions.append(bt);   // sin agente: solo el token, para poder instalarlo (el nombre del equipo es el EQUIPO del agente)
      li.append(actions);
    }
    ul.append(li);
  }
  if (!nodes.length) ul.append(element("li", "dim", "No conozco ningún equipo todavía."));
}

async function tokenAgent(machine, yaHas) {
  // Sin confirm(): en la app de escritorio los cuadros del navegador pueden no salir y el botón «no hacía nada».
  await safe(async () => {
    const r = await api(`/api/agents/${encodeURIComponent(machine)}/token`, { method: "POST" });
    $("token-machine").textContent = r.machine;
    $("token-value").value = r.token;
    $("token-fresh").hidden = false;
    $("token-value").select();
    await loadNetwork();
  });
}

async function terminalAgent(machine, allow) {
  const text = allow
    ? `¿Autorizar la terminal remota de ${machine}? Además, su agente debe llevar TERMINAL=1 y cada orden pedirá confirmación.`
    : `¿Quitar la terminal remota de ${machine}?`;
  if (!confirm(text)) return;
  await safe(async () => {
    await api(`/api/agents/${encodeURIComponent(machine)}/terminal`, { method: "POST", body: { allow } });
    await loadNetwork();
  });
}

$("btn-token-hide").addEventListener("click", () => {
  $("token-value").value = "";
  $("token-fresh").hidden = true;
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
    li.append(element("span", "", `${t.machine} · ${what}${t.trial ? " (prueba)" : ""} — ${t.status}`));
    if (t.output) {
      const pre = element("pre", "output-task", t.output);
      li.append(pre);
    }
    ul.append(li);
  }
  if (!tasks.length) ul.append(element("li", "dim", "Ninguna."));
}

// Prioridad → clase de color de la lista (urgente en rojo, importante en ámbar).
const CLS_PRIORITY = { urgent: "error", important: "alert", info: "dim-info" };
let silenceActive = false;

function paintAlerts(r) {
  const ul = $("alerts");
  ul.replaceChildren();
  for (const g of r.groups || []) {
    const li = element("li", CLS_PRIORITY[g.priority] || "alert");
    li.append(element("span", `prioridad ${g.priority}`, g.priority),
      element("span", "", ` ${g.machines.join(", ")}: ${g.message}`));
    ul.append(li);
  }
  if (!(r.groups || []).length) ul.append(element("li", "dim", "Sin avisos."));
  paintSilence(r.silence || {});
}

function paintSilence(s) {
  silenceActive = !!s.active;
  const until = s.until ? s.until.slice(11, 16) : "";
  $("silence").textContent = s.active
    ? `En silencio hasta las ${until}${s.reason === "band" ? " (horario)" : ""}: solo urgentes.`
    : (s.band ? `Silencio de ${s.band.replace("-", " a ")}.` : "");
  $("btn-silence").textContent = s.active && s.reason === "manual" ? "Quitar silencio" : "Silenciar 1 h";
  $("btn-silence").dataset.manual = s.active && s.reason === "manual" ? "1" : "";
}

async function toggleSilence() {
  const minutes = $("btn-silence").dataset.manual ? 0 : 60;
  paintSilence(await api("/api/alerts/silence", { method: "POST", body: { minutes } }));
}

// Avisos emergentes: cada aviso sale una vez (el cerebro respeta el silencio).
async function checkNewItems() {
  for (const a of await api("/api/alerts/new_items")) popup(a);
}

function popup(a) {
  const box = element("div", `emergente ${a.priority}`);
  if (a.machine?.startsWith("recordatorio ")) {
    // Los recordatorios salen con su propio título y se quedan hasta que los cierras.
    box.append(element("strong", "", "Reminder"), element("span", "", ` ${a.message.replace(/^Recordatorio: /, "")}`));
    safe(loadReminders);
  } else {
    box.append(element("strong", "", a.priority === "urgent" ? "⚠ Urgente" : "Alert"),
      element("span", "", ` ${a.machine}: ${a.message}`));
  }
  box.addEventListener("click", () => box.remove());
  $("emergentes").append(box);
  if (a.priority !== "urgent") setTimeout(() => box.remove(), 15000);
}

// ---------- recordatorios (fase 3) ----------

function whenReminder(r) {
  if (r.status === "notified") return `saltó a las ${hour(r.triggered)}${r.reason && r.reason !== "hour" ? ` (${r.reason})` : ""}`;
  if (r.kind === "hour") return `${r.at.slice(8, 10)}/${r.at.slice(5, 7)} a las ${r.at.slice(11, 16)}`;
  if (r.kind === "machine") return `cuando se encienda ${r.machine}`;
  return `cuando ${r.context}`;
}

async function loadReminders() {
  const listing = await api("/api/reminders");
  const ul = $("reminders");
  ul.replaceChildren();
  for (const r of listing) {
    const li = element("li", r.status === "notified" ? "alert" : "");
    li.append(element("div", "", `${r.id}. ${r.text}`), element("small", "dim", whenReminder(r)));
    if (mode !== "query") {
      const b = element("button", "boton boton-mini", r.status === "notified" ? "Fact" : "Remove");
      b.addEventListener("click", () => safe(async () => {
        await api(`/api/reminders/${r.id}/remove`, { method: "POST" });
        await loadReminders();
        await safe(loadAlerts);
      }));
      li.append(b);
    }
    ul.append(li);
  }
  if (!listing.length) ul.append(element("li", "dim", "Ninguno. Prueba: «recuérdame comprar resistencias cuando abra el proyecto de Arduino»."));
}

// Lo que hace el usuario en el panel también es contexto para los recordatorios.
async function context(event) {
  const r = await api("/api/context", { method: "POST", body: { event } });
  if (r.reminders?.length) {
    const text = r.reminders.map((x) => `Recordatorio: ${x.text}`).join("\n");
    addMessage("white", text, "reminder");   // solo escrito: White no habla si no se le llama
    await loadReminders();
  }
}

async function loadPendingItems() {
  const listing = await api("/api/pending_items");
  const ul = $("pending_items");
  ul.replaceChildren();
  for (const p of listing) {
    const li = element("li", "pending");
    li.append(element("p", "", p.summary), element("small", "", `Pedido por ${p.channel} a las ${hour(p.ts)}`));
    const actions = element("div", "actions");
    if (mode !== "query") {
      const yes = element("button", "button", "Confirm");
      yes.addEventListener("click", () => resolve(p.id, "confirm"));
      actions.append(yes);
    }
    const no = element("button", "boton boton-peligro", "Cancel");
    no.addEventListener("click", () => resolve(p.id, "cancel"));
    actions.append(no);
    li.append(actions);
    ul.append(li);
  }
  if (!listing.length) ul.append(element("li", "dim", "Nada pendiente."));
}

async function resolve(id, action) {
  await safe(async () => {
    const r = await api(`/api/pending_items/${id}/${action}`, { method: "POST" });
    addMessage("white", r.text, action === "confirm" ? "confirmación" : "cancelación");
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
      element("span", "", g.active || g.month_usd ? `${g.month_usd.toFixed(2)} / ${g.limit_monthly_usd.toFixed(2)} $` : "sin configurar"));
    const bar = element("div", "bar-spending");
    const filler = element("i");
    const pct = g.limit_monthly_usd ? Math.min(100, (g.month_usd / g.limit_monthly_usd) * 100) : 0;
    filler.style.width = `${pct}%`;
    if (pct >= 80) { filler.style.background = "var(--aviso)"; alert_box = true; }
    bar.append(filler);
    block.append(row, bar);
    li.append(block);
    ul.append(li);
  }
  const chip = $("chip-spending");
  chip.textContent = `IA: ${total.toFixed(2)} $ este mes`;
  chip.classList.toggle("chip-alert_box", alert_box);
}

async function loadHistory() {
  const rows = await api("/api/history?n=50");
  $("history").replaceChildren();
  for (const f of rows) {
    addMessage(f.role === "user" ? "user" : "white", f.text,
      `${hour(f.ts)}${f.channel !== "panel" ? " · " + f.channel : ""}`);
  }
}

// ---------- conversación ----------

$("text").addEventListener("input", () => {
  if (orb.statusCurrent === "idle" || orb.statusCurrent === "listening") {
    orb.status($("text").value ? "listening" : "idle");
  }
});

// La bola reacciona al oírte, con suavidad (sin saltos al cambiar de estado).
function toHear(status, amp) {
  if (["thinking", "speaking"].includes(orb.statusCurrent) && status === "idle") return;
  orb.status(status);
  if (amp !== undefined) orb.amplitude(amp);
}
// Manos libres: sin botón ni toque. Si hablas mientras White habla, se calla y te escucha.
// En los ordenadores el panel NO escucha: el micrófono de White es el conectado al TrueNAS.
// (Para escuchar también desde un navegador concreto: localStorage «white.micro» = «si».)
if (/Android|iPhone|iPad|iPod|Mobile/i.test(navigator.userAgent) || localStorage.getItem("white.micro") === "yes") {
beginHandsFree({
  field: $("text"), form: $("form"), notify: (t) => showLast(t),
  toUnlock: () => { if (voice.active) voice.unlock(); },   // punto 16: sin altavoces activados no suena nada alEstado: alOir,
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
  $("menu-paneles").setAttribute("aria-pressed", String(document.body.classList.contains("paneles")));
}
// En el ordenador se ve todo por defecto; en el móvil, solo la bola. El menú ☰ cambia ambas cosas.
const desktop = matchMedia("(pointer: fine) and (min-width: 900px)").matches;
for (const c of ["typing", "paneles"]) {
  let v = null;
  try { v = localStorage.getItem("white_" + c); } catch {}
  if (v === "1" || (v === null && desktop)) document.body.classList.add(c);
}
$("btn-menu").addEventListener("click", (e) => {
  e.stopPropagation();
  const opened = $("menu-rayas").hidden;
  $("menu-rayas").hidden = !opened;
  $("btn-menu").setAttribute("aria-expanded", String(opened));
});
document.addEventListener("click", () => { $("menu-rayas").hidden = true; });
$("menu-write").addEventListener("click", () => {
  putCls("typing", !document.body.classList.contains("typing"));
  if (document.body.classList.contains("typing")) $("text").focus();
});
for (const [menu, button] of [["menu-speakers", "btn-speakers"], ["menu-screen", "btn-screen"], ["menu-salir", "btn-salir"]]) {
  $(menu).addEventListener("click", () => $(button).click());
}
$("voice-salir").addEventListener("click", () => voice.activate(false));
$("menu-orb").addEventListener("click", () => document.body.classList.toggle("orb-aj"));
$("menu-data").addEventListener("click", () => voice.data());
$("menu-paneles").addEventListener("click", () => putCls("paneles", !document.body.classList.contains("paneles")));
putCls("typing", document.body.classList.contains("typing"));
putCls("paneles", document.body.classList.contains("paneles"));
$("form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const field = $("text");
  const text = field.value.trim();
  if (!text) return;
  field.value = "";
  if (COMMAND_HUSH.test(text)) { voice.hush(); orb.status("idle"); showLast("Vale, me callo."); return; }
  const asksData = /\b(muestra|ense[ñn]a|saca|ver)\b.*\b(datos|estad[ií]sticas|hud)\b/i.test(text);
  const hidesData = /\b(oculta|quita|esconde)\b.*\b(datos|estad[ií]sticas|hud)\b/i.test(text);
  if (asksData || hidesData) { voice.data(asksData); showLast(asksData ? "Datos a la vista." : "Datos ocultos."); return; }
  addMessage("user", text, hour());
  // Preguntas sobre lo que ve la cámara: se contestan aquí, sin enviar nada al cerebro.
  if (vision?.active && vision.reply) {
    const local = vision.reply(text, vision.objects || [], false);
    if (local) { addMessage("white", local, hour()); voice.say(local); return; }
  }
  voice.kick_off();
  orb.status("thinking");
  await safe(async () => {
    const body = { text, channel: "panel" };
    if ($("ai-chat").value) body.ai = $("ai-chat").value;
    // Si la respuesta tarda, White dice algo enseguida para no dejar silencio (solo en modo voz).
    const FILLER = ["Mmm, déjame ver.", "Un momento, Sam.", "Vale, lo miro.", "Ahora mismo, dame un segundo."];
    const filler = setTimeout(() => {
      if (voice.active || voice.byVoice) voice.say(FILLER[Math.floor(Math.random() * FILLER.length)]);
    }, 1500);
    let r;
    try { r = await api("/api/message", { method: "POST", body }); } finally { clearTimeout(filler); }
    if (r.data?.home) {                   // casa del punto 25: se dibuja en el taller (su «simulacion» no es un montaje)
      await showView("workshop");
      r.text += drawHome(workshop, r.data);
    } else if (r.data?.simulation) {             // montaje paso a paso con explicación
      r.text = await simulateAssembly(r.data.simulation);
    } else if (r.data?.exploded) {               // lo hace el taller; el texto dice lo que de verdad ha hecho
      await showView("workshop");
      r.text = await workshop.commandExploded(r.data.exploded);
    }
    if (r.data?.several) {                 // varias órdenes del taller en una frase, en orden
      await showView("workshop");
      const spoken = [];
      for (const d of r.data.several) {
        if (d.exploded) spoken.push(await workshop.commandExploded(d.exploded));
        else if (d.part) { putPart(d.part); spoken.push(d.name ? `He puesto ${d.name}.` : "He puesto la pieza."); }
      }
      r.text = [...new Set(spoken)].join(" ");
    }
    addMessage("white", r.text, describeVia(r.via, r.tokens, r.cost_usd, r.data?.ai));
    if (r.alert) addMessage("white", r.alert, "aviso de gasto", true);
    if (/^regla:/.test(r.via || "") && !/charla|ayuda|hora|saludo/.test(r.via)) orb.status("success");   // el cerebro 3D se pone verde un momento
    voice.say(r.text);
    if (r.pending_items?.length) await loadPendingItems();
    if (r.via === "rule:machines") await loadMachines();
    if (r.tokens) await loadSpending();
    if (r.via === "rule:erase_history" || r.via === "rule:yes") await loadHistory();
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

// ---------- pestañas y taller 3D ----------

let workshop = null;
let catalog = [];

const CATEGORIES = {
  board: "Boards", basic: "Básicos", sensor: "Sensors", actuator: "Actuadores",
  screen: "Screens", communication: "Comunicación", module: "Módulos", "": "Other",
};

// Búsqueda en el navegador (sin pedir nada al cerebro): nombre, alias y función.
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
  const box = $("paleta");
  box.replaceChildren();
  for (const [cat, title] of Object.entries(CATEGORIES)) {
    if (!groups[cat]) continue;
    const sec = element("div");
    sec.append(element("h3", "", title));
    const row = element("div", "paleta");
    for (const m of groups[cat]) {
      const b = element("button", "button" + (m.verified === false ? " sin-verificar" : "") +
        (featured.includes(m.kind) ? " destacada" : ""),
        m.price != null ? `${m.name} · ${m.price.toFixed(2)} €` : m.name);
      b.title = [m.fn || m.description, m.voltage?.length ? `Tensión: ${m.voltage.join(" o ")} V` : "",
        m.price != null ? `Precio orientativo: ${m.price.toFixed(2)} €` : "",
        m.verified === false ? "Sin verificar: revisa su ficha." : ""].filter(Boolean).join("\n");
      b.addEventListener("click", () => putPart(m.kind));
      row.append(b);
      if (m.verified === false) {
        // Botón aparte para darla por buena: es la confirmación del usuario.
        const v = element("button", "boton verificar", "✔");
        v.title = `Ya he revisado los pines de ${m.name}: darla por buena`;
        v.addEventListener("click", () => verifyPart(m));
        row.append(v);
      }
    }
    sec.append(row);
    box.append(sec);
  }
  if (!box.children.length) box.append(element("p", "dim", "Ninguna pieza encaja. Pídesela a White por el chat."));
}

async function reloadCatalog() {
  catalog = await workshop.begin();
  paintPaleta();
}

async function verifyPart(m) {
  if (!confirm(`¿Has comprobado los pines de ${m.name} con su hoja de datos?\nFuente: ${m.source || "?"}`)) return;
  await safe(async () => {
    await api(`/api/circuits/parts/${encodeURIComponent(m.kind)}/verify`, { method: "POST" });
    addMessage("white", `${m.name} queda verificada.`, "workshop");
    await reloadCatalog();
  });
}

// Pone una pieza y avisa si su tensión no cuadra con las placas del montaje.
// Simulación del montaje: una pieza cada vez, con White explicando qué hace. «Para» o tocar la bola la corta.
let simulating = false;
async function simulateAssembly(sim) {
  await showView("workshop");
  if (simulating) return "Ya estoy montando; di «para» para cortar.";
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
      const text = `Paso ${i + 1} de ${sim.steps.length}: ${step.text}`;
      showLast(text);
      // Sin voz durante el montaje: White solo habla si se le pregunta (y así no se pisa con Sam).
      await sleep(600); // ritmo ágil: el montaje entero en 3-4 segundos
    }
  } finally {
    window.removeEventListener("white-hush", short);
    simulating = false;
  }
  return cut_off ? `Simulación cortada tras ${placed} ${placed === 1 ? "part" : "parts"}.`
    : `Montaje de «${sim.title}» terminado: ${placed} piezas.`;
}

async function putPart(kind) {
  await showView("workshop");
  await safe(async () => {
    // Pieza recién dada de alta por White (p. ej. un Flipper): se recarga el catálogo antes de ponerla.
    if (!workshop.catalog[kind]) await workshop.begin();
    const g = workshop.addPart(kind);
    if (!g) { $("track").textContent = `No he podido poner «${kind}» en el taller.`; return; }
    paintPurchase();
    const boards = [...workshop.parts.values()].map((p) => p.userData.model)
      .filter((m) => m.category === "board").map((m) => m.kind);
    const model = g.userData.model;
    // Pieza nueva frente a las placas; si lo nuevo es una placa, las piezas que ya había frente a ella.
    const review = model.category === "board"
      ? [...new Set([...workshop.parts.values()].map((p) => p.userData.model)
        .filter((m) => m.category !== "board").map((m) => m.kind))].map((t) => ({ kind: t, boards: [kind] }))
      : [{ kind, boards }];
    const alerts = [];
    for (const body of review) {
      alerts.push(...(await api("/api/circuits/compatibility", { method: "POST", body })).alerts);
    }
    $("track").textContent = alerts.length ? "⚠ " + alerts.join(" ") : `${g.userData.model.name} añadida.`;
  });
}

// ---------- biblioteca de modelos 3D ----------

const NAME_CAT_3D = { drones: "drones y aviones", electronics: "electrónica", mechanics: "mecánica", space: "space", electricity: "electricity",
  computers: "computers", robots: "robots", sensors: "sensors", hydraulics: "hidráulica" };

function paintModels3d(listing) {
  const ul = $("models3d");
  ul.replaceChildren();
  $("models3d-status").textContent = listing.length ? `${listing.length} modelos. Haz clic para ponerlo en el taller.` : "Nada con esas palabras.";
  for (const m of listing) {
    const b = element("button", "boton boton-sec modelo3d", m.name.replace(/_/g, " "));
    b.title = `${m.family || ""} · ${NAME_CAT_3D[m.category] || m.category} · ${m.format.toUpperCase()} · ${Math.round(m.bytes / 1024)} KB\nLicencia: ${m.license}`;
    b.addEventListener("click", () => safe(async () => {
      $("models3d-status").textContent = `Cargando ${m.name}…`;
      await showView("workshop");
      try {
        await workshop.addModel(m);
      } catch (e) {
        $("models3d-status").textContent = `No he podido abrir ${m.name}: ${e.message || e}`;
        throw e;
      }
      $("models3d-status").textContent = `${m.name} en el taller (${m.license}).`;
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
  $("photo3d-status").textContent = "Convirtiendo a 3D…";
  try {
    await workshop.addPhoto(f, $("photo3d-mode").value);
    $("photo3d-status").textContent = "Listo: gíralo con el dedo o el ratón, y estíralo con la rueda o dos dedos.";
  } catch (e) {
    $("photo3d-status").textContent = `No he podido: ${e.message || e}`;
  }
  $("photo3d-file").value = "";
}));

$("form-models3d").addEventListener("submit", (ev) => {
  ev.preventDefault();
  const q = $("search-model3d").value.trim();
  if (!q) return;
  safe(async () => {
    $("models3d-status").textContent = "Buscando…";
    paintModels3d((await api(`/api/models3d?q=${encodeURIComponent(q)}&n=30`)).models);
  });
});

async function proposeParts(alternatives) {
  await showView("workshop");
  $("search-part").value = "";
  paintPaleta(alternatives.map((a) => a.kind));
  $("track").textContent = "Te he marcado las piezas que encajan: pulsa la que quieras.";
}

let barWorkshop = null;
async function openWorkshop() {
  if (workshop) return workshop;
  const { Workshop } = await import("./workshop/workshop.js");
  workshop = new Workshop($("canvas-workshop"), api, {
    toMessage: (t) => {
      $("subtitulo").textContent = t.split("\n")[0];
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
  $("btn-drain").addEventListener("click", () => { workshop.drain(); paintPurchase(); $("subtitulo").textContent = ""; });
  $("form-project").addEventListener("submit", (ev) => {
    ev.preventDefault();
    saveProject($("project-name").value.trim(), $("project-note").value.trim());
  });
  $("btn-launch-project").addEventListener("click", () =>
    openProject(projectChosen, $("versions-project").value));
  $("versions-project").addEventListener("change", () => safe(() => paintCapture($("versions-project").value)));
  $("form-project").hidden = mode === "query";
  await safe(loadProjects);
  return workshop;
}

// ---------- proyectos del taller (bóveda de Obsidian) ----------

let projectChosen = null;
const ICONS = { works: "✔", "funciona con avisos": "⚠", "no funciona": "✖" };

async function loadProjects() {
  paintProjects(await api("/api/projects"));
}

function paintProjects(listing) {
  const ul = $("projects");
  ul.replaceChildren();
  for (const p of listing) {
    const li = element("li", p.name === projectChosen ? "chosen" : "");
    const b = element("button", "link-project", `${ICONS[p.status] || "•"} ${p.name}`);
    b.title = `${p.versions} versión(es) · ${p.updated.replace("T", " ")}`;
    b.addEventListener("click", () => safe(() => chooseProject(p.name)));
    li.append(b, element("span", "dim", ` ${p.versions} v.`));
    ul.append(li);
  }
  if (!listing.length) ul.append(element("li", "dim", "Sin proyectos guardados."));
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
    img.hidden = true; // esa versión no tiene captura
  }
}

async function saveProject(name, note = "") {
  await showView("workshop");
  await safe(async () => {
    if (!name) throw new Error("Ponle nombre al proyecto.");
    if (!workshop.parts.size) throw new Error("El taller está vacío: añade piezas antes de guardar.");
    const r = await api("/api/projects", {
      method: "POST",
      body: { name, note, assembly: workshop.status(), capture: workshop.capture() },
    });
    $("project-note").value = "";
    addMessage("white", `Guardado «${r.name}» en Obsidian (versión ${r.version}, ${r.status}).`, "workshop");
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
    $("subtitulo").textContent = `${p.name} · ${p.date.replace("T", " ").slice(0, 16)}`;
    $("track").textContent = missed.length
      ? `⚠ Ya no tengo estas piezas en el catálogo: ${missed.join(", ")}.`
      : `Proyecto «${p.name}» abierto.`;
  });
}

function paintProblems(r) {
  const ul = $("problems"), see = $("verdict"), corr = $("currents");
  ul.replaceChildren();
  corr.replaceChildren();
  see.hidden = !r;
  if (!r) return ul.append(element("li", "dim", "Sin cables todavía."));
  const cls = { "works": "works", "funciona con avisos": "alerts", "no funciona": "no-works" }[r.status] || "alerts";
  see.className = `veredicto ${cls}`;
  see.textContent = { works: "✔ Funciona", alerts: "⚠ Funciona con avisos", "no-works": "✖ No funciona" }[cls]
    + (r.verified === false ? " · hay piezas sin verificar" : "");
  if (!r.problems.length) ul.append(element("li", "ok", "No veo ningún problema."));
  // Primero errores, luego avisos y al final la información.
  const command = { error: 0, alert: 1, info: 2 };
  for (const p of [...r.problems].sort((a, b) => command[a.level] - command[b.level])) ul.append(element("li", p.level, p.message));
  for (const c of r.currents || []) {
    const cls = c.limit && c.ma > c.limit ? "excesiva" : c.limit && c.ma > c.limit * 0.5 ? "high" : "";
    const li = element("li", cls);
    li.append(element("span", "", c.pin),
      element("span", "", `${Math.round(c.ma)} mA` + (c.pico_ma > c.ma ? ` (pico ${Math.round(c.pico_ma)})` : "")
        + (c.limit ? ` / ${c.limit}` : "")));
    corr.append(li);
  }
  paintPurchase();
}

// Código .ino: lo genera el cerebro (plantillas, 0 tokens) con los pines del montaje.
async function generateCode() {
  const notes = $("notes-code");
  notes.replaceChildren();
  let r;
  try {
    r = await api("/api/circuits/code", { method: "POST", body: workshop.assembly() });
  } catch (err) {
    if (err instanceof ErrorAccess) throw err;
    notes.append(element("li", "error", err.message || "No se pudo generar el código."));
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
  if (!listing.length) return ul.append(element("li", "dim", "Añade piezas al taller."));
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
  // «camara»: solo la cámara, grande, sin el resto del panel (la abre «enciende la cámara»).
  document.body.classList.toggle("only-camera", name === "camera");
  if (name === "camera") {
    for (const id of ["view-asistente", "view-workshop", "view-log", "view-settings"]) $(id).hidden = true;
    return;
  }
  for (const b of document.querySelectorAll(".tab")) b.classList.toggle("enabled", b.dataset.view === name);
  $("view-asistente").hidden = name !== "asistente";
  $("view-workshop").hidden = name !== "workshop";
  $("view-log").hidden = name !== "log";
  $("view-settings").hidden = name !== "settings";
  if (name === "settings") await safe(() => loadSettings());
  if (name === "log") await safe(() => loadLog());
  if (name === "workshop") {
    await safe(openWorkshop);
    safe(() => context("abrir taller 3d"));
  }
}

async function teach(guide) {
  await showView("workshop");
  await safe(async () => { await workshop.teach(guide); paintPurchase(); });
}

for (const b of document.querySelectorAll(".tab")) {
  b.addEventListener("click", () => showView(b.dataset.view));
}

// Abrir el panel directamente en una vista: http://…:8700/#taller (lo usan los agentes del PC).
const VIEWS_PANEL = ["asistente", "workshop", "log", "settings", "camera"];
function viewOfHash() {
  const v = location.hash.replace("#", "").toLowerCase();
  return VIEWS_PANEL.includes(v) ? v : "";
}
window.addEventListener("hashchange", () => { const v = viewOfHash(); if (v) showView(v); });
if (viewOfHash()) setTimeout(() => showView(viewOfHash()), 0);

$("btn-silence").addEventListener("click", () => safe(toggleSilence));

// ---------- pantalla completa ----------

$("btn-screen").addEventListener("click", () => {
  if (document.fullscreenElement) document.exitFullscreen();
  else document.documentElement.requestFullscreen().catch(() => {});
});

// ---------- registro consultable (9 bis) ----------

const PROVIDERS = ["claude", "gemini", "gpt"];
let logBefore = null;   // id de la fila más antigua mostrada, para «ver más»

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
      const b = element("button", "boton boton-sec", "Undo");
      b.type = "button";
      b.addEventListener("click", async () => {
        b.disabled = true;
        try {
          const r = await api(`/api/log/${a.id}/undo`, { method: "POST" });
          b.textContent = r.ok ? "Undone" : "No se pudo";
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
    const td = element("td", "dim", "No hay nada con ese filtro.");
    td.colSpan = 8;
    tr.append(td);
    body.append(tr);
  }
  logBefore = d.actions.length ? d.actions[d.actions.length - 1].id : logBefore;
  $("reg-more").hidden = d.actions.length < 100;
  $("reg-errors-today").textContent = d.errors_today
    ? `${d.errors_today} error(es) hoy. Marca «Solo errores» para verlos.` : "Sin errores hoy.";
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
      element("td", "", `${(l.cost_usd * 100).toFixed(2)} cént.`), element("td", "res", l.reason || ""));
    body.append(tr);
  }
  if (!calls.length) {
    const tr = element("tr");
    const td = element("td", "dim", "Aún no ha ido nada a la IA.");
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
      `${NAMES[p]}: hoy ${g.today_usd.toFixed(3)} $ de ${g.limit_daily_usd} · mes ${g.month_usd.toFixed(2)} $ de ${g.limit_monthly_usd}`
      + (g.active ? "" : " (sin clave)"));
    ul.append(li);
  }
  // Gráfica de barras apiladas por día (30 días), escala al día de más gasto.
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
      const tramo = element("div", `tramo prov-${p}`);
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
  }), element("span", "", `máx. ${maximum.toFixed(3)} $/día`));
}

$("filter-log").addEventListener("submit", (e) => {
  e.preventDefault();
  logBefore = null;
  safe(() => loadLog());
});
$("reg-errors").addEventListener("change", () => { logBefore = null; safe(() => loadLog()); });
$("reg-more").addEventListener("click", () => safe(() => loadLog(true)));

// ---------- configuración desde el panel (9 bis) ----------

let settings = null;

function paintSettings(d) {
  settings = d;
  const v = d.values;
  $("aj-name").value = v.name;
  $("aj-treatment").value = v.treatment;
  for (const [id, options, value] of [["aj-tone", d.options.tones, v.tone], ["aj-voice", d.options.voices, v.voice]]) {
    const sel = $(id);
    sel.replaceChildren(...options.map((o) => new Option(o, o)));
    sel.value = value;
  }
  $("aj-silence").value = v.silence;
  $("aj-ai").value = v.ai || "auto";
  const lim = $("aj-limits");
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
  const body = $("aj-permissions");
  body.replaceChildren();
  for (const h of d.tools) {
    const tr = element("tr");
    const name = element("td", "", h.name);
    name.title = h.description;
    tr.append(name);
    // Cada casilla solo endurece: lo que viene de serie no se puede aflojar.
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
        $("aj-status").textContent = `Guardado: ${h.name}.`;
      }));
      td.append(c);
      tr.append(td);
    }
    body.append(tr);
  }
  $("aj-cambiados").textContent = d.changed_in_panel.length
    ? `Cambiado en el panel: ${d.changed_in_panel.join(", ")}.` : "Todo como en el .env.";
}

async function loadSettings() {
  paintSettings(await api("/api/config"));
}

// Pone el nombre del asistente (p. ej. «White») en los textos fijos del panel.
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
  for (const inp of $("aj-limits").querySelectorAll("input")) {
    limits[inp.dataset.prov] = { ...(limits[inp.dataset.prov] || {}), [inp.dataset.field]: Number(inp.value) };
  }
  const body = { name: $("aj-name").value, treatment: $("aj-treatment").value, tone: $("aj-tone").value,
    voice: $("aj-voice").value, silence: $("aj-silence").value, ai: $("aj-ai").value, limits };
  (async () => {
    try {
      paintSettings(await api("/api/config", { method: "PUT", body }));
      $("aj-status").textContent = "Guardado. Ya se está usando.";
      $("aj-status").className = "dim";
      await safe(loadSpending);
    } catch (err) {
      if (err instanceof ErrorAccess) return askToken(true);
      $("aj-status").textContent = `No guardado: ${err.message}`;
      $("aj-status").className = "error";
    }
  })();
});

$("aj-reset").addEventListener("click", () => safe(async () => {
  paintSettings(await api("/api/config/reset", { method: "POST" }));
  $("aj-status").textContent = "Vuelto a lo del .env.";
}));

// ---------- modo de bienvenida (9 bis) ----------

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
    ? `Siguiente paso: ${d.following.following || d.following.detail}` : "Todo conectado.";
  $("dialogo-welcome").showModal();
}

$("dialogo-welcome").addEventListener("close", () => safe(() => api("/api/welcome/view", { method: "POST" })));
$("aj-welcome").addEventListener("click", () => safe(() => showWelcome(true)));

// ---------- White mira la pantalla (agents/pantalla) ----------

let screenLooking = null;

async function loadScreen() {
  let e;
  try {
    e = await api("/api/screen");
  } catch (err) {
    if (err instanceof ErrorAccess) throw err;
    $("chip-screen").hidden = true; $("card-screen").hidden = true;   // cerebro de consulta
    return;
  }
  screenLooking = e.looking;
  const chip = $("chip-screen");
  chip.hidden = false;
  chip.classList.toggle("looking", e.looking && e.connected && !e.pause);
  chip.classList.toggle("pause", e.looking && !!e.pause);
  chip.textContent = !e.looking ? "👁 no mira" : !e.connected ? "👁 sin vigía" : e.pause ? "👁 privado" : "👁 mirando";
  $("card-screen").hidden = false;
  $("screen-status").textContent = !e.looking ? "No estoy mirando tu pantalla."
    : !e.connected ? "Miraría, pero el vigía del PC no está conectado."
    : e.pause ? "En pausa: ventana privada o pantalla bloqueada."
    : `Mirando ${e.app || "la ventana activa"} en ${e.machine}.`;
  $("btn-screen-look").textContent = e.looking ? "Dejar de mirar" : "Mirar mi pantalla";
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
// ---- Estados de White: encendido, reposo y apagado (punto 17) ----
async function loadStatusWhite() {
  const box = $("status-white");
  let e;
  try { e = await api("/api/white/status"); } catch (err) {
    if (err instanceof ErrorAccess) throw err;
    box.hidden = true; return;   // cerebro de consulta: no tiene estados
  }
  box.hidden = false;
  for (const b of box.querySelectorAll("button")) {
    b.classList.toggle("active", b.dataset.status === e.status);
    b.disabled = mode === "query";
  }
}

async function changeStatusWhite(target) {
  if (mode === "query") return;
  if (target === "off" && !confirm("¿Apagar a White? Solo volverá con «White, enciéndete» o arrancándolo a mano.")) return;
  const r = await api("/api/white/status", { method: "POST", body: { status: target } });
  addMessage("white", r.text);
  await loadStatusWhite();
  if (target === "off") await loadPendingItems();
}
for (const b of document.querySelectorAll("#estado-white button")) {
  b.addEventListener("click", () => safe(() => changeStatusWhite(b.dataset.status)));
}

$("btn-screen-look").addEventListener("click", () => safe(changeScreen));

// ---------- arranque ----------

let timers = [];

// Si el agente del PC abrió la ventana con ?ticket=…, se cambia (una vez) por el token y se limpia la URL.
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
  } catch { /* sin red: se pedirá el token como siempre */ }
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
    if ($("dialogo-token").open) $("dialogo-token").close();
    safe(() => showWelcome());   // por su cuenta: si falla una tarjeta, la guía sale igual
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

// Para la app de escritorio (dos talleres que se pasan piezas): abrir el taller desde fuera.
window.whitePanel = {
  workshop: async () => { await showView("workshop"); return workshop; },
  // Órdenes del taller que llegan desde la mini de la app (pieza, despiece, varias, alternativas).
  commandWorkshop: async (d) => {
    await showView("workshop");
    if (d.simulation) return await simulateAssembly(d.simulation);
    if (d.exploded) return await workshop.commandExploded(d.exploded);
    if (d.several) {
      const spoken = [];
      for (const v of d.several) {
        if (v.exploded) spoken.push(await workshop.commandExploded(v.exploded));
        else if (v.part) { await putPart(v.part); spoken.push(v.name ? `He puesto ${v.name}.` : "He puesto la pieza."); }
      }
      return [...new Set(spoken)].join(" ");
    }
    if (d.part) { await putPart(d.part); return ""; }
    if (d.alternatives?.length) { await proposeParts(d.alternatives); return ""; }
    return "";
  },
};

begin();

// ---------- cámara del servidor (camara.js) ----------
import("./camera.js").then((m) => m.beginCamera({ $, workshop: () => workshop })).catch((e) => console.warn("Cámara:", e));

// ---------- recuperación de la pantalla negra ----------
// Si el navegador pierde el contexto WebGL (suspensión, GPU reiniciada, monitor que se apaga), el cerebro 3D
// se quedaba negro para siempre. Se espera 3 s a que vuelva solo y, si no, se recarga el panel.
let _reloadWebgl = null;
document.addEventListener("webglcontextlost", (e) => {
  e.preventDefault();
  clearTimeout(_reloadWebgl);
  _reloadWebgl = setTimeout(() => location.reload(), 3000);
}, true);
document.addEventListener("webglcontextrestored", () => {
  clearTimeout(_reloadWebgl);
  location.reload();   // lo más fiable: reconstruir escena y buffers desde cero
}, true);
