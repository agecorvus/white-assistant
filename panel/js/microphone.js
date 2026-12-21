// Hands-free: White is always listening, no buttons, no taps.
// - You talk and, after ~1 s of silence, the command is sent by itself.
// - If you talk while White is talking, it stops (toInterrupt) and listens; then it answers.
// Uses the browser's speech recognition (en-US). The browser requires HTTPS for the microphone
// (docs/mobile.md) and, on iOS/Safari, any first gesture (a tap anywhere, a
// key): the first one that happens is used, you do not need to touch anything in particular.

export function beginHandsFree({ field, form, notify, toUnlock, toStatus, speaking, toInterrupt }) {
  const Reco = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!Reco) { notify?.("This browser has no speech recognition: use Chrome, Edge or Safari."); return { active: false }; }
  if (!window.isSecureContext) {
    notify?.("The microphone needs HTTPS: open White at the secure address (see docs/mobile.md).");
    return { active: false };
  }
  let reco = null, stopped = false, sent = false, tEnd = null, failures = 0, notified = false;
  let listening = false, paused = false, notifiedPermission = false;
  let tBoot = 0, tSent = 0, tStopped = 0;   // for the watchdog: when it started, sent or stopped
  // On a phone an open microphone lowers the speaker volume (call mode) and the echo cuts White off:
  // there the microphone is turned off while White talks and reopened afterwards. On desktop you can barge in.
  const mobile = /Android|iPhone|iPad|iPod|Mobile/i.test(navigator.userAgent) || (navigator.maxTouchPoints > 1 && /Mac/.test(navigator.platform));

  const words = (t) => t.trim().split(/\s+/).filter(Boolean).length;

  const send = () => {
    clearTimeout(tEnd);
    if (sent || !field.value.trim()) return;
    sent = true; tSent = Date.now();
    try { reco?.stop(); } catch { /* already stopped */ }   // onend starts it again after sending
    form.requestSubmit();
  };

  const start_up = () => {
    if (stopped || reco) return;
    sent = false; tBoot = Date.now();
    reco = new Reco();
    reco.lang = "en-US";
    reco.continuous = true;
    reco.interimResults = true;
    reco.maxAlternatives = 1;
    reco.onstart = () => { listening = true; failures = 0; };
    reco.onresult = (ev) => {
      const t = [...ev.results].map((r) => r[0].transcript).join(" ").trim();
      if (!t || sent) return;
      if (speaking?.()) {
        // White is talking: only go quiet if it is clearly a voice (so echo or noise does not cut it off).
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
      if (["no-speech", "aborted"].includes(ev.error)) return;   // normal: silence or restart
      const fatal = {
        "not-allowed": "I have no permission for the microphone: enable it in the browser and reload.",
        "service-not-allowed": "Dictation is off (iPhone: Settings → General → Keyboard → Enable Dictation).",
        "audio-capture": "I cannot find a microphone. Check that no other app is using it.",
      }[ev.error];
      if (fatal) {
        stopped = true; tStopped = Date.now();
        if (ev.error !== "audio-capture") notifiedPermission = true;
        if (!notified) { notified = true; notify?.(fatal); }
      } else failures += 1;   // network or other: retried after a wait
    };
    reco.onend = () => {
      reco = null; listening = false; clearTimeout(tEnd);
      if (paused) return;   // White is talking: reopened when it finishes
      if (!sent && field.value.trim() && !form.dataset.sending) send();
      if (!stopped) setTimeout(start_up, Math.min(300 + failures * 700, 5000));
    };
    try { reco.start(); } catch { reco = null; if (!stopped) setTimeout(start_up, 1000); }
  };

  // Any first gesture: unlocks audio (iOS) and makes sure the microphone is running.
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
        try { reco?.abort(); } catch { /* already stopped */ }
      } else if (!speaks && paused) {
        paused = false;
        setTimeout(() => { if (!reco && !stopped) { field.value = ""; start_up(); } }, 700);
      }
    }, 150);
  }
  // Watchdog: if something gets stuck (recognition that does not come back, a send that does not move, an endless pause,
  // microphone busy for a moment), it recovers by itself. It is what stops it "getting stuck" after a while.
  const replenish = () => {
    const now = Date.now();
    if (sent && now - tSent > 8000) sent = false;                       // send that did not move
    if (paused && !speaking?.()) {                        // paused without real speech
      paused = false;
    }
    if (reco && !listening && now - tBoot > 8000) {                         // it never started
      try { reco.abort(); } catch { /* already stopped */ }
      reco = null;
    }
    // After a microphone failure (not a permission one) it retries every 15 s.
    if (stopped && !notifiedPermission && now - tStopped > 15000) { stopped = false; failures = 0; }
    if (!stopped && !reco && !paused && !document.hidden) start_up();
  };
  setInterval(replenish, 2000);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) replenish(); });
  window.addEventListener("online", replenish);
  start_up();   // on desktop with permission already given, it listens without any gesture
  return { active: true, stop: () => { stopped = true; try { reco?.stop(); } catch { /* does not matter */ } } };
}
