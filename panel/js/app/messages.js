// Chat messages and the label that says which AI answered.
import { $, element } from "./core.js";

export function addMessage(role, text, meta = "", alert = false) {
  const li = element("li", `msg msg-${role}${alert ? " msg-alert" : ""}`, text);
  if (meta) li.append(element("span", "msg-meta", meta));
  $("history").append(li);
  li.scrollIntoView({ block: "end" });
  if (role === "white" && window.showLast) window.showLast(text);
}

export function describeVia(via, tokens, cost, ai) {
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
