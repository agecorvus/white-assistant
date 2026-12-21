// Manos libres: White escucha siempre, sin botones ni toques.
// - Hablas y, tras ~1 s de silencio, la orden se envía sola.
// - Si hablas mientras White habla, se calla (alInterrumpir) y te escucha; luego contesta.
// Usa el reconocimiento de voz del navegador (es-ES). El navegador exige HTTPS para el micrófono
// (docs/movil.md) y, en iOS/Safari, un primer gesto cualquiera (un toque en cualquier sitio, una
// tecla): se aprovecha el primero que ocurra, no hace falta tocar nada en concreto.

export function beginHandsFree({ field, form, notify, toUnlock, toStatus, speaking, toInterrupt }) {
  const Reco = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!Reco) { notify?.("Este navegador no tiene reconocimiento de voz: usa Chrome, Edge o Safari."); return { active: false }; }
  if (!window.isSecureContext) {
    notify?.("El micrófono necesita HTTPS: abre White por la dirección segura (ver docs/movil.md).");
    return { active: false };
  }
  let reco = null, stopped = false, sent = false, tEnd = null, failures = 0, notified = false;
  let listening = false, paused = false, notifiedPermission = false;
  let tBoot = 0, tSent = 0, tStopped = 0;   // para el vigilante: cuándo arrancó, envió o se paró
  // En el móvil el micrófono abierto baja el volumen del altavoz (modo llamada) y el eco corta a White:
  // allí se apaga el micrófono mientras White habla y se reabre al terminar. En escritorio hay barge-in.
  const mobile = /Android|iPhone|iPad|iPod|Mobile/i.test(navigator.userAgent) || (navigator.maxTouchPoints > 1 && /Mac/.test(navigator.platform));

  const words = (t) => t.trim().split(/\s+/).filter(Boolean).length;

  const send = () => {
    clearTimeout(tEnd);
    if (sent || !field.value.trim()) return;
    sent = true; tSent = Date.now();
    try { reco?.stop(); } catch { /* ya parado */ }   // onend lo vuelve a arrancar tras enviar
    form.requestSubmit();
  };

  const start_up = () => {
    if (stopped || reco) return;
    sent = false; tBoot = Date.now();
    reco = new Reco();
    reco.lang = "es-ES";
    reco.continuous = true;
    reco.interimResults = true;
    reco.maxAlternatives = 1;
    reco.onstart = () => { listening = true; failures = 0; };
    reco.onresult = (ev) => {
      const t = [...ev.results].map((r) => r[0].transcript).join(" ").trim();
      if (!t || sent) return;
      if (speaking?.()) {
        // White está hablando: solo me callo si es voz clara (evita cortarme por el eco o el ruido).
        if (words(t) < 3) return;
        toInterrupt?.();
      }
      field.value = t;
      toStatus?.("listening");
      clearTimeout(tEnd);
      if (ev.results[ev.results.length - 1].isFinal) send();
      else tEnd = setTimeout(send, 1000);
    };
    reco.onerror = (ev) => {
      if (["no-speech", "aborted"].includes(ev.error)) return;   // normal: silencio o reinicio
      const fatal = {
        "not-allowed": "No tengo permiso para el micrófono: actívalo en el navegador y recarga.",
        "service-not-allowed": "El dictado está apagado (iPhone: Ajustes → General → Teclado → Activar dictado).",
        "audio-capture": "No encuentro micrófono. Comprueba que no lo use otra app.",
      }[ev.error];
      if (fatal) {
        stopped = true; tStopped = Date.now();
        if (ev.error !== "audio-capture") notifiedPermission = true;
        if (!notified) { notified = true; notify?.(fatal); }
      } else failures += 1;   // red u otros: se reintenta con espera
    };
    reco.onend = () => {
      reco = null; listening = false; clearTimeout(tEnd);
      if (paused) return;   // White habla: se reabre al terminar
      if (!sent && field.value.trim() && !form.dataset.sending) send();
      if (!stopped) setTimeout(start_up, Math.min(300 + failures * 700, 5000));
    };
    try { reco.start(); } catch { reco = null; if (!stopped) setTimeout(start_up, 1000); }
  };

  // Primer gesto cualquiera: desbloquea el audio (iOS) y asegura que el micrófono esté en marcha.
  const gesture = () => {
    toUnlock?.();
    if (!listening && !reco) start_up();
  };
  for (const ev of ["pointerdown", "keydown", "touchstart"]) {
    window.addEventListener(ev, gesture, { once: true, passive: true });
  }
  if (mobile) {
    setInterval(() => {
      const speaks = Boolean(speaking?.());
      if (speaks && !paused) {
        paused = true; clearTimeout(tEnd);
        try { reco?.abort(); } catch { /* ya parado */ }
      } else if (!speaks && paused) {
        paused = false;
        setTimeout(() => { if (!reco && !stopped) { field.value = ""; start_up(); } }, 700);
      }
    }, 150);
  }
  // Vigilante: si algo se atasca (reconocimiento que no vuelve, envío que no avanza, pausa eterna,
  // micrófono ocupado un momento), se repone solo. Es lo que evita que «se bugee» tras un rato.
  const replenish = () => {
    const now = Date.now();
    if (sent && now - tSent > 8000) sent = false;                       // envío que no avanzó
    if (paused && !speaking?.()) {                        // pausa sin voz real
      paused = false;
    }
    if (reco && !listening && now - tBoot > 8000) {                         // nunca llegó a arrancar
      try { reco.abort(); } catch { /* ya parado */ }
      reco = null;
    }
    // Tras un fallo de micrófono (no de permiso) se reintenta cada 15 s.
    if (stopped && !notifiedPermission && now - tStopped > 15000) { stopped = false; failures = 0; }
    if (!stopped && !reco && !paused && !document.hidden) start_up();
  };
  setInterval(replenish, 2000);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) replenish(); });
  window.addEventListener("online", replenish);
  start_up();   // en escritorio con permiso ya dado, escucha sin ningún gesto
  return { active: true, stop: () => { stopped = true; try { reco?.stop(); } catch { /* da igual */ } } };
}
