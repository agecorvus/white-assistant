// Se inyecta en el panel cuando se abre dentro de la app de escritorio (proxy.py).
// Script clásico (no módulo): corre antes que app.js.
//
// - Pone un token de relleno: el de verdad lo añade el proxy y nunca llega aquí.
// - Apaga el modo voz del panel: en el escritorio habla la ventana mini.
// - Con ?vista=taller&seccion=tareas cambia de pestaña y baja a la sección.
// - Si una respuesta del chat trae datos.ventana («abre el taller»), se lo pasa a la app.
(function () {
  "use strict";
  try {
    localStorage.setItem("white_token", "app-de-desktop");
    localStorage.setItem("white.speakers", "0");
  } catch (e) { /* almacenamiento bloqueado: el panel pedirá token y el proxy lo ignora */ }

  document.documentElement.classList.add("app-desktop");

  // Respuestas del chat con una ventana que abrir → la app la abre en el monitor libre.
  const fetchOriginal = window.fetch.bind(window);
  window.fetch = async function (resource, options) {
    const r = await fetchOriginal(resource, options);
    try {
      const url = typeof resource === "string" ? resource : resource.url;
      if (url && url.indexOf("/api/message") !== -1 && r.ok) {
        r.clone().json().then(function (d) {
          if (d && d.data && d.data.window) {
            fetchOriginal("/_app/launch", {
              method: "POST", headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ window: d.data.window }),
            });
          }
        }).catch(function () {});
      }
    } catch (e) { /* nunca romper el panel por esto */ }
    return r;
  };

  const q = new URLSearchParams(location.search);

  // ---- Dos talleres (?ventana=taller-izq / taller-der): se pasan piezas por el proxy ----
  const yo = q.get("window");
  if (yo) {
    const other = yo === "workshop-left" ? "workshop-der" : "workshop-left";
    const send = function (url, body) {
      return fetchOriginal(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    };
    const alert = function (text) {
      const p = document.getElementById("track");
      if (p) p.textContent = text;
    };
    // Las órdenes de voz («pásala al otro taller») van a la ventana que se usó la última.
    const spotlight = function () { send("/_app/spotlight", { window: yo }).catch(function () {}); };
    window.addEventListener("focus", spotlight);
    document.addEventListener("pointerdown", spotlight, true);

    const pass_on = async function (target, everything) {
      const t = await window.whitePanel.workshop();
      const parts = everything ? [...t.parts.values()] : (t.selection ? [t.selection] : []);
      if (!parts.length) return alert(everything ? "Este taller está vacío." : "Elige antes una pieza (haz clic en ella).");
      const r = await send("/_app/pass_on", { a: target, de: yo, parts: t.export(parts) });
      if (!r.ok) return alert("No he podido pasarla al otro taller.");
      for (const g of parts) t.removePart(g.name);
      alert(parts.length === 1 ? "Pieza enviada al otro taller." : parts.length + " piezas enviadas al otro taller.");
    };
    const receive = async function (ev) {
      if (ev.kind === "send") return pass_on(ev.a || other, !!ev.everything);
      if (ev.kind === "command_workshop") {   // pieza o despiece pedidos desde la mini
        await window.whitePanel.commandWorkshop(ev.data || {});
        return;
      }
      if (ev.kind === "parts") {
        const t = await window.whitePanel.workshop();
        const n = await t.import_data(ev.parts);
        alert(n === 1 ? "Ha llegado una pieza del otro taller." : "Han llegado " + n + " piezas del otro taller.");
      }
    };
    const listen_to = async function () {
      for (;;) {
        try {
          const r = await fetchOriginal("/_app/mailbox?window=" + encodeURIComponent(yo) + "&wait=25");
          const d = await r.json();
          for (const ev of d.events || []) await receive(ev).catch(function () {});
        } catch (e) {
          await new Promise(function (ok) { setTimeout(ok, 2000); });
        }
      }
    };
    const buttons = function () {
      const bar = document.createElement("div");
      bar.className = "two-workshops";
      bar.style.cssText = "position:fixed;bottom:14px;left:50%;transform:translateX(-50%);z-index:50;display:flex;gap:8px";
      const side = yo === "workshop-left" ? "→" : "←";
      for (const [text, everything, title] of [[side + " Pasar pieza", false, "Pasa la pieza elegida al otro taller (tecla P)"],
                                           [side + " Pasar todo", true, "Pasa todas las piezas al otro taller"]]) {
        const b = document.createElement("button");
        b.className = "button";
        b.textContent = text;
        b.title = title;
        b.addEventListener("click", function () { pass_on(other, everything); });
        bar.append(b);
      }
      document.body.append(bar);
      document.addEventListener("keydown", function (ev) {
        if (ev.key === "p" && !ev.ctrlKey && !ev.metaKey && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement?.tagName || "")) pass_on(other, false);
      });
      document.title = "White · Taller " + (yo === "workshop-left" ? "izquierdo" : "derecho");
    };
    const kick_off = function () {
      if (yo !== "workshop") buttons();   // el taller suelto solo escucha las órdenes de la mini
      listen_to();
    };
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", kick_off);
    else kick_off();
  }

  // Vista y sección pedidas en la URL.
  const view = q.get("view");
  const section = q.get("section");
  if (!view && !section) return;
  let attempts = 0;
  const ir = function () {
    const button = view && document.querySelector('.pestana[data-vista="' + CSS.escape(view) + '"]');
    if (view && !button) {
      if (attempts++ < 50) setTimeout(ir, 100);
      return;
    }
    if (button) button.click();
    if (section) {
      const el = document.getElementById(section);
      if (el) {
        const card = el.closest("section, .tarjeta") || el;
        card.scrollIntoView({ behavior: "smooth", block: "start" });
        card.classList.add("resaltada-app");
        setTimeout(function () { card.classList.remove("resaltada-app"); }, 2500);
      }
    }
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", function () { setTimeout(ir, 300); });
  else setTimeout(ir, 300);
})();
