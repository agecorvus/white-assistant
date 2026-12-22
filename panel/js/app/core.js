// Shared helpers: element lookup, the orb, the voice and small drawing functions.
import { Orb } from "../orb.js";
import { ModeVoice } from "../voice.js";

export const $ = (id) => document.getElementById(id);
export const orb = new Orb($("orb"), $("status-orb"));
// Speakers connected: just the core, no written chat, and White answers out loud.
export const voice = new ModeVoice(orb, $);

// ---------- drawing helpers (always textContent: no injected HTML) ----------

export function element(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

export function hour(iso) {
  return iso ? iso.slice(11, 16) : new Date().toTimeString().slice(0, 5);
}
