// Alerts, quiet mode, reminders and pending confirmations.
import { api } from "../api.js";
import { $, voice, element, hour } from "./core.js";
import { mode } from "./start.js";
import { addMessage } from "./messages.js";
import { safe } from "./access.js";
import { loadAlerts } from "./overview.js";
import { loadTasks } from "./network.js";
import { reloadCatalog } from "./parts.js";

// Priority → colour class of the list (urgent in red, important in amber).
const CLS_PRIORITY = { urgent: "error", important: "alert", info: "dim-info" };
let silenceActive = false;

export function paintAlerts(r) {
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
export async function checkNewItems() {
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

export async function loadReminders() {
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
export async function context(event) {
  const r = await api("/api/context", { method: "POST", body: { event } });
  if (r.reminders?.length) {
    const text = r.reminders.map((x) => `Reminder: ${x.text}`).join("\n");
    addMessage("white", text, "reminder");   // written only: White does not speak unless called
    await loadReminders();
  }
}

export async function loadPendingItems() {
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

$("btn-silence").addEventListener("click", () => safe(toggleSilence));
