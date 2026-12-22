// Searchable log and spending by AI.
import { api } from "../api.js";
import { $, element } from "./core.js";
import { safe } from "./access.js";
import { NAMES } from "./history.js";

// ---------- searchable log ----------

export const PROVIDERS = ["claude", "gemini", "gpt"];
let logBefore = null;   // id of the oldest row shown, for "see more"

function hourShort(ts) {
  return `${ts.slice(8, 10)}/${ts.slice(5, 7)} ${ts.slice(11, 16)}`;
}

export async function loadLog(more = false) {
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
