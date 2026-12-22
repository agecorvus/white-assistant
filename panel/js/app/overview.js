// Daily report, traffic lights and the machine and alert cards.
import { api } from "../api.js";
import { $, element } from "./core.js";
import { paintAlerts } from "./alerts.js";

// ---------- traffic lights ----------
// One card per machine: colour + icon + text (never colour alone). Click for the detail.

// Daily report: 10 lines at most, built by the brain.
export async function loadReport() {
  const d = await api("/api/report");
  $("report").replaceChildren(...(d.lines || []).map((l) => element("li", "", l)));
  $("report-hour").textContent = d.hour_configured ? `· daily at ${d.hour_configured}` : "";
}

let lightOpened = null;

export async function loadLights() {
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

export async function loadMachines() {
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
export async function loadAlerts() {
  paintAlerts(await api("/api/alerts/summary"));
}
