// Network devices, agents and their tasks.
import { api } from "../api.js";
import { $, element } from "./core.js";
import { mode } from "./start.js";
import { safe } from "./access.js";
import { loadAlerts } from "./overview.js";

// ---------- network and agents ----------

export async function loadNetwork() {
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

export function paintNetwork(nodes) {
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

export async function loadTasks() {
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
