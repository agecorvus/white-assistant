// AI spending and conversation history.
import { api } from "../api.js";
import { $, element, hour } from "./core.js";
import { addMessage } from "./messages.js";

export const NAMES = { claude: "Claude", gemini: "Gemini", gpt: "GPT" };

export async function loadSpending() {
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

export async function loadHistory() {
  const rows = await api("/api/history?n=50");
  $("history").replaceChildren();
  for (const f of rows) {
    addMessage(f.role === "user" ? "user" : "white", f.text,
      `${hour(f.ts)}${f.channel !== "panel" ? " · " + f.channel : ""}`);
  }
}
