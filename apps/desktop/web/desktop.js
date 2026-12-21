// Injected into the panel when it is opened inside the desktop app (proxy.py).
// A classic script (not a module): it runs before app.js.
//
// - Sets a placeholder token: the real one is added by the proxy and never gets here.
// - Turns the panel's voice mode off: on the desktop the small window does the talking.
// - With ?view=workshop&section=tasks it switches tab and scrolls to the section.
// - If a chat answer carries data.window ("open the workshop"), it passes it to the app.
(function () {
  "use strict";
  try {
    localStorage.setItem("white_token", "desktop-app");
    localStorage.setItem("white.speakers", "0");
  } catch (e) { /* storage blocked: the panel will ask for a token and the proxy ignores it */ }

  document.documentElement.classList.add("app-desktop");

  // Chat answers with a window to open: the app opens it on the free monitor.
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
    } catch (e) { /* never break the panel over this */ }
    return r;
  };

  const q = new URLSearchParams(location.search);

  // ---- Two workshops (?window=workshop-left / workshop-right): parts travel through the proxy ----
  const me = q.get("window");
  if (me) {
    const other = me === "workshop-left" ? "workshop-right" : "workshop-left";
    const send = function (url, body) {
      return fetchOriginal(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    };
    const notice = function (text) {
      const p = document.getElementById("track");
      if (p) p.textContent = text;
    };
    // Voice orders ("pass it to the other workshop") go to the window used last.
    const spotlight = function () { send("/_app/spotlight", { window: me }).catch(function () {}); };
    window.addEventListener("focus", spotlight);
    document.addEventListener("pointerdown", spotlight, true);

    const passOn = async function (target, everything) {
      const t = await window.whitePanel.workshop();
      const parts = everything ? [...t.parts.values()] : (t.selection ? [t.selection] : []);
      if (!parts.length) return notice(everything ? "This workshop is empty." : "Pick a part first (click on it).");
      const r = await send("/_app/pass_on", { to: target, from: me, parts: t.export(parts) });
      if (!r.ok) return notice("I couldn't pass it to the other workshop.");
      for (const g of parts) t.removePart(g.name);
      notice(parts.length === 1 ? "Part sent to the other workshop." : parts.length + " parts sent to the other workshop.");
    };
    const receive = async function (ev) {
      if (ev.kind === "send") return passOn(ev.to || other, !!ev.everything);
      if (ev.kind === "command_workshop") {   // a part or an exploded view asked for from the small window
        await window.whitePanel.commandWorkshop(ev.data || {});
        return;
      }
      if (ev.kind === "parts") {
        const t = await window.whitePanel.workshop();
        const n = await t.import_data(ev.parts);
        notice(n === 1 ? "A part has arrived from the other workshop." : n + " parts have arrived from the other workshop.");
      }
    };
    const listen = async function () {
      for (;;) {
        try {
          const r = await fetchOriginal("/_app/mailbox?window=" + encodeURIComponent(me) + "&wait=25");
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
      const arrow = me === "workshop-left" ? "→" : "←";
      for (const [text, everything, title] of [[arrow + " Pass part", false, "Pass the selected part to the other workshop (P key)"],
                                               [arrow + " Pass all", true, "Pass every part to the other workshop"]]) {
        const b = document.createElement("button");
        b.className = "button";
        b.textContent = text;
        b.title = title;
        b.addEventListener("click", function () { passOn(other, everything); });
        bar.append(b);
      }
      document.body.append(bar);
      document.addEventListener("keydown", function (ev) {
        if (ev.key === "p" && !ev.ctrlKey && !ev.metaKey && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement?.tagName || "")) passOn(other, false);
      });
      document.title = "White · " + (me === "workshop-left" ? "Left" : "Right") + " workshop";
    };
    const start = function () {
      if (me !== "workshop") buttons();   // a single workshop only listens to the small window
      listen();
    };
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
    else start();
  }

  // View and section asked for in the URL.
  const view = q.get("view");
  const section = q.get("section");
  if (!view && !section) return;
  let attempts = 0;
  const go = function () {
    const button = view && document.querySelector('.tab[data-view="' + CSS.escape(view) + '"]');
    if (view && !button) {
      if (attempts++ < 50) setTimeout(go, 100);
      return;
    }
    if (button) button.click();
    if (section) {
      const el = document.getElementById("card-" + section) || document.getElementById(section);
      if (el) {
        const card = el.closest("section, .card") || el;
        card.scrollIntoView({ behavior: "smooth", block: "start" });
        card.style.outline = "2px solid #00e5ff";
        setTimeout(function () { card.style.outline = ""; }, 2500);
      }
    }
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", function () { setTimeout(go, 300); });
  else setTimeout(go, 300);
})();
