// Voice mode ("speakers connected"): only the core, full screen, without the written
// chat. White answers out loud and the sphere moves with what it says.
//
// The voice always comes from the server (/api/voice); to change the engine only say()
// and the server would need to change.
// Turn it on and off with the 🔊 button (or the V key outside the text field);
// it always starts off.

import { token } from "./api.js";

const KEY = "white.speakers";
const CAPTION = { idle: "En espera", listening: "Listening", thinking: "Thinking", speaking: "Speaking" };

// What is not read out loud: formatting marks, links, long paths and emojis.
export function forReading(text) {
  return String(text || "")
    .replace(/```[\s\S]*?```/g, " ")
    .replace(/https?:\/\/\S+/g, "the link")
    .replace(/[*_`#>|]/g, "")
    .replace(/\[([^\]]+)\]\([^)]*\)/g, "$1")
    .replace(/[\u{1F300}-\u{1FAFF}☀-➿]/gu, "")
    .replace(/\s+/g, " ")
    .trim();
}

// Envelope of the WAV (16-bit PCM): one value from 0 to 1 every 25 ms, so the orb follows the real voice.
// "Stop", "be quiet", "silence"…: the voice is cut at once, without asking the brain anything.
export const COMMAND_HUSH = /^\s*(?:hey\s+)?(?:white[\s,]+)?(?:stop|stop it|stop talking|quiet|be quiet|hush|silence|shut up|enough|that'?s enough|shh+)(?:\s+(?:now|white|please|talking|for a moment))*[\s.!?]*$/i;

export function envelope(buf) {
  try {
    const v = new DataView(buf);
    let pos = 12, rate = 22050, ini = 44, end = buf.byteLength;
    while (pos + 8 <= buf.byteLength) {
      const id = String.fromCharCode(v.getUint8(pos), v.getUint8(pos + 1), v.getUint8(pos + 2), v.getUint8(pos + 3));
      const n = v.getUint32(pos + 4, true);
      if (id === "fmt ") rate = v.getUint32(pos + 12, true);
      if (id === "data") { ini = pos + 8; end = Math.min(buf.byteLength, ini + n); break; }
      pos += 8 + n + (n & 1);
    }
    const step = Math.max(1, Math.round(rate * 0.025));
    const env = [];
    for (let i = ini; i + 2 <= end; i += step * 2) {
      let sum = 0, c = 0;
      for (let j = i; j + 2 <= Math.min(end, i + step * 2); j += 2) { const m = v.getInt16(j, true) / 32768; sum += m * m; c++; }
      env.push(c ? Math.sqrt(sum / c) : 0);
    }
    const command = [...env].sort((a, b) => a - b);
    const cap = command[Math.floor(command.length * 0.95)] || 0.1;
    return env.map((x) => Math.min(1, x / cap));
  } catch { return []; }
}

export class ModeVoice {
  constructor(orb, $) {
    this.orb = orb;
    this.$ = $;
    this.active = false;
    this._gen = 0;   // goes up on every hush: whatever was about to sound no longer does
    this.start = Date.now();
    this.exchanges = 0;
    this.latency = null;
    this.synthesis = "speechSynthesis" in window ? window.speechSynthesis : null;
    this.chosenVoice = null;
    if (this.synthesis) {
      const choose = () => {
        const voices = this.synthesis.getVoices();
        this.chosenVoice = voices.find((v) => v.lang === "en-US") || voices.find((v) => v.lang?.startsWith("en")) || null;
      };
      choose();
      this.synthesis.addEventListener?.("voiceschanged", choose);
    }
    for (const id of ["btn-speakers", "hud-exit"]) {
      $(id)?.addEventListener("click", () => this.activate(!this.active));
    }
    document.addEventListener("keydown", (ev) => {
      const typing = ["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName);
      if (!typing && (ev.key === "v" || ev.key === "V") && !ev.ctrlKey && !ev.metaKey && !ev.altKey) {
        ev.preventDefault();
        this.activate(!this.active);
      } else if (this.active && !typing && (ev.key === "d" || ev.key === "D") && !ev.ctrlKey && !ev.metaKey && !ev.altKey) {
        ev.preventDefault();
        this.data();
      } else if (this.active && !typing && ev.key.length === 1 && !ev.ctrlKey && !ev.metaKey) {
        $("text").focus();   // in voice mode, typing anywhere goes to the command box
      }
    });
    setInterval(() => this._hud(), 500);
    // Watchdog: "speaking" without real audio for more than 3 s is a stuck state; back to idle.
    let withoutAudio = 0;
    setInterval(() => {
      const sounds = (this.audio && !this.audio.paused && !this.audio.ended) || this.source || window.speechSynthesis?.speaking;
      if (this.orb.statusCurrent === "speaking" && !sounds) {
        withoutAudio += 1;
        if (withoutAudio >= 3) { withoutAudio = 0; this.hush(); }
      } else withoutAudio = 0;
    }, 1000);
    // The panel always starts without audio; only an explicit button turns it on.
    try { localStorage.removeItem(KEY); } catch { /* does not matter */ }
    this.activate(false, false);
  }

  // You spoke through the microphone: White answers out loud even without speaker mode.
  // The silent utterance unlocks speech synthesis on iOS (only allowed after a touch).
  unlock() {
    this.byVoice = true;
    if (this.audio) this.audio.volume = 1;   // volume always at maximum
    if (!this.audio) {   // a single <audio> unlocked by the touch: iOS lets it be reused later
      this.audio = new Audio();
      this.audio.src = "data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEARKwAAIhYAQACABAAZGF0YQAAAAA=";
      this.audio.play().catch(() => {});
    }
    try {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      if (Ctx) { this.ctx = this.ctx || new Ctx(); this.ctx.resume?.(); }
    } catch { /* does not matter */ }
    if (!this.synthesis || this._unlocked) return;
    } catch { /* does not matter */ }
    const u = new SpeechSynthesisUtterance(".");
    u.volume = 0.01;
    this.synthesis.speak(u);
  }

  // Corner data (session, latency…): hidden unless the user asks for it.
  data(yes) {
    document.body.classList.toggle("data", yes === undefined ? !document.body.classList.contains("data") : Boolean(yes));
  }

  activate(yes, save = true) {
    this.active = Boolean(yes);
    document.body.classList.toggle("mode-voice", this.active);
    this.orb.corona = this.active;
    const b = this.$("btn-speakers");
    if (b) {
      b.classList.toggle("active", this.active);
      b.setAttribute("aria-pressed", String(this.active));
      b.title = this.active ? "Speakers: White talks and the chat is hidden (V)" : "Connect speakers: voice mode (V)";
    }
    if (!this.active) this.hush();
    this._hud();
  }

  // Before sending a command: to measure how long the answer takes.
  kick_off() {
    this.hush();
    this._t0 = performance.now();
  }

  // White answers: with speakers you hear it; without them, only the sphere moves.
  say(text) {
    if (this._t0) {
      this.latency = Math.round(performance.now() - this._t0);
      this._t0 = null;
      this.exchanges += 1;
    }
    const clean = forReading(text);
    // Always with the server voice (a single voice), also for what is typed in the chat.
    if (!clean || !this.audio) {
      this.orb.speakText(text);
      return;
    }
    // iOS drops the utterance if you speak right after cancel(), and after the microphone it is slow to give the speaker back.
    this.synthesis?.cancel();   // in case something from a browser voice is left
    const gen = this._gen;
    if (gen === this._gen) this._speak(clean);
  }

  // Splits the text into sentences (the first plays at once and the rest are requested meanwhile).
  _phrases(text) {
    const f = text.match(/[^.!?;:\n]+[.!?;:]*\s*/g) || [text];
    const res = [];
    for (const x of f) {
      const t = x.trim();
      if (!t) continue;
      if (res.length && (res[res.length - 1].length < 25 || t.length < 12)) res[res.length - 1] += " " + t;
      else res.push(t);
    }
    return res.slice(0, 8).length < res.length ? [...res.slice(0, 7), res.slice(7).join(" ")] : res;
  }

  _askVoice(text) {
    const ctl = new AbortController();
    const t = setTimeout(() => ctl.abort(), 15000);   // no answer in 15 s: dropped, so it does not hang
    return fetch("/api/voice", {
      method: "POST", signal: ctl.signal,
      headers: { Authorization: `Bearer ${token.read()}`, "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    }).then((r) => { if (!r.ok) throw new Error(String(r.status)); return r.arrayBuffer(); }).finally(() => clearTimeout(t));
  }

  // Voice from the server (also plays on iPhone).
  async _speakServer(clean) {
    const gen = this._gen;
    const phrases = this._phrases(clean);
    const orders = phrases.map((f) => { const p = this._askVoice(f); p.catch(() => {}); return p; });
    for (let i = 0; i < phrases.length; i++) {
      const data = await orders[i];
      if (gen !== this._gen) return;   // it was told to be quiet while the audio was arriving
      await this._touch(data, phrases[i], gen, i === phrases.length - 1);
      if (gen !== this._gen) return;
    }
  }

  // Plays a WAV and returns a promise that resolves when it ends.
  _touch(data, text, gen, last) {
    return new Promise(async (ready, bad) => {
      let closed = false, guard = null;
      const end = () => {
        if (closed) return;
        closed = true; clearTimeout(guard); this._closeTouch = null;
        if (last && gen === this._gen) { this.orb.hush?.(); this.orb.status("idle"); }
        ready();
      };
      this._closeTouch = end;   // hush() closes it: that way no promise is ever left hanging
      // If the audio never ends (phone suspends it, lost event), it is considered done: duration + margin.
      guard = setTimeout(end, Math.max(6000, (envelope(data).length * 0.025 + 4) * 1000));
      try {   // 1st: a normal <audio> (unlocked by the touch)
        const url = URL.createObjectURL(new Blob([data], { type: "audio/wav" }));
        const a = this.audio;
        const env = envelope(data);
        const follow = () => {
          if (a.paused || a.ended) return;
          const x = env[Math.floor(a.currentTime / 0.025)];
          this.orb.amplitude(x === undefined ? 0 : 0.12 + x * 0.78);
          requestAnimationFrame(follow);
        };
        a.onplay = () => {
          if (env.length) { this.orb.hush?.(); this.orb.status("speaking"); follow(); }
          else this.orb.speakText(text);
        };
        a.onended = a.onerror = () => { URL.revokeObjectURL(url); end(); };
        a.src = url;
        a.muted = false; a.volume = 1;
        await a.play();
      } catch (e1) {   // 2nd: Web Audio, decodes the WAV and plays it without <audio>
        try {
          const Ctx = window.AudioContext || window.webkitAudioContext;
          if (!Ctx) throw e1;
          this.ctx = this.ctx || new Ctx();
          if (this.ctx.state === "suspended") await this.ctx.resume();
          const buf = await new Promise((ok, no) => this.ctx.decodeAudioData(data.slice(0), ok, no));
          if (gen !== this._gen) return ready();
          const source = this.source = this.ctx.createBufferSource();
          source.buffer = buf;
          const g = this.ctx.createGain();
          g.gain.value = 1.6;   // a bit of fixed gain: never quieter
          source.connect(g); g.connect(this.ctx.destination);
          source.onended = end;
          this.orb.speakText(text);
          source.start();
        } catch (e2) { bad(e2); }
      }
    });
  }

  // A single voice: the server's. If it fails, no other is mixed in: it says so and the sphere moves.
  _speak(clean) {
    this._speakServer(clean).catch((e) => {
      window.showLast?.(`White's voice is not playing (${e.name || e.message}).`);
      this.orb.speakText(clean);
    });
  }

  hush() {
    this._gen += 1;
    window.dispatchEvent(new Event("white-hush"));   // also cuts a running simulation
    this.synthesis?.cancel();
    try { this.source?.stop(); } catch { /* already stopped */ }
    this.source = null;
    try { this.source?.stop(); } catch { /* already stopped */ }
    this._closeTouch?.();
    if (this.audio) { this.audio.onended = this.audio.onerror = null; try { this.audio.pause(); } catch { /* does not matter */ } }
    if (this.orb.statusCurrent === "speaking") this.orb.status("idle");
  this.orb.hush?.();   // ?.: an old orb.js in the cache does not break the panel

  _hud() {
    if (!this.active) return;
    const put = (id, v) => { const e = this.$(id); if (e && e.textContent !== v) e.textContent = v; };
    const s = Math.floor((Date.now() - this.start) / 1000);
    put("hud-status", CAPTION[this.orb.statusCurrent] || "");
    put("hud-session", `${String(Math.floor(s / 3600)).padStart(2, "0")}:${String(Math.floor(s / 60) % 60).padStart(2, "0")}`);
    put("hud-exchanges", String(this.exchanges).padStart(2, "0"));
    put("hud-latency", this.latency === null ? "—" : `${this.latency} ms`);
    put("hud-hour", new Date().toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" }));
    put("hud-voice", "White");
  }
}
