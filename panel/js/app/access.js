// Access token (ask for it, sign out) and the wrapper that reports errors.
import { token, ErrorAccess } from "../api.js";
import { $, orb } from "./core.js";
import { begin } from "./start.js";

// ---------- access ----------

export function askToken(error = false) {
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

export async function safe(fn) {
  try {
    return await fn();
  } catch (e) {
    if (e instanceof ErrorAccess) askToken(true);
    else { console.warn(e); orb.status("error"); setTimeout(() => { if (orb.statusReal === "error") orb.status("idle"); }, 2600); }
  }
}
