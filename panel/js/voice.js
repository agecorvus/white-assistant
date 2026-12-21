// Modo voz («altavoces conectados»): solo el núcleo a pantalla completa, sin chat
// escrito. White contesta en voz alta y la esfera se mueve con lo que dice.
//
// La voz es siempre la del servidor (ElevenLabs, voz femenina fija; Kokoro/Piper de reserva). En la fase 6
// llegará la de Piper desde el servicio de voz; solo habrá que cambiar decir().
// Se enciende y apaga con el botón 🔊 (o la tecla V fuera del campo de texto) y
// se recuerda en este navegador.

import { token } from "./api.js";

const KEY = "white.speakers";
const CAPTION = { idle: "En espera", listening: "Listening", thinking: "Thinking", speaking: "Speaking" };

// Lo que no se lee en voz alta: marcas de formato, enlaces, rutas largas y emojis.
export function forReading(text) {
  return String(text || "")
    .replace(/```[\s\S]*?```/g, " ")
    .replace(/https?:\/\/\S+/g, "el enlace")
    .replace(/[*_`#>|]/g, "")
    .replace(/\[([^\]]+)\]\([^)]*\)/g, "$1")
    .replace(/[\u{1F300}-\u{1FAFF}☀-➿]/gu, "")
    .replace(/\s+/g, " ")
    .trim();
}

// Envolvente del WAV (PCM de 16 bits): un valor de 0 a 1 cada 25 ms, para que la bola siga la voz real.
// «Para», «cállate», «silencio»…: se corta la voz al momento, sin preguntarle nada al cerebro.
export const COMMAND_HUSH = /^\s*(?:oye\s+)?(?:(?:white|white)[\s,]+)?(?:para|parar|calla|callate|c[aá]llate|c[aá]lla|silencio|basta|stop|detente|det[eé]n|ya vale|ya est[aá]|c[aá]llate ya|para ya|para ya white|shh+)(?:\s+(?:ya|white|un momento|ahora|por favor|de hablar))*[\s.!¡¿?]*$/i;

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
    this._gen = 0;   // sube cada vez que se calla: lo que estaba por sonar deja de sonar
    this.start = Date.now();
    this.exchanges = 0;
    this.latency = null;
    this.synthesis = "speechSynthesis" in window ? window.speechSynthesis : null;
    this.chosenVoice = null;
    if (this.synthesis) {
      const choose = () => {
        const voices = this.synthesis.getVoices();
        this.chosenVoice = voices.find((v) => v.lang === "es-ES") || voices.find((v) => v.lang?.startsWith("es")) || null;
      };
      choose();
      this.synthesis.addEventListener?.("voiceschanged", choose);
    }
    for (const id of ["btn-speakers", "hud-salir"]) {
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
        $("text").focus();   // en modo voz, escribir en cualquier sitio va a la orden
      }
    });
    setInterval(() => this._hud(), 500);
    // Vigilante: «hablando» sin audio real durante más de 3 s es un estado atascado; se vuelve a reposo.
    let withoutAudio = 0;
    setInterval(() => {
      const sounds = (this.audio && !this.audio.paused && !this.audio.ended) || this.source || window.speechSynthesis?.speaking;
      if (this.orb.statusCurrent === "speaking" && !sounds) {
        withoutAudio += 1;
        if (withoutAudio >= 3) { withoutAudio = 0; this.hush(); }
      } else withoutAudio = 0;
    }, 1000);
    // Punto 16: el panel arranca siempre sin audio; solo lo activa un botón explícito.
    try { localStorage.removeItem(KEY); } catch { /* da igual */ }
    this.activate(false, false);
  }

  // Hablaste por el micrófono: White contesta en voz alta aunque no esté el modo altavoces.
  // El enunciado mudo desbloquea la síntesis en iOS (solo se permite tras un toque).
  unlock() {
    this.byVoice = true;
    if (this.audio) this.audio.volume = 1;   // volumen siempre al máximo
    if (!this.audio) {   // un solo <audio> desbloqueado con el toque: iOS deja reutilizarlo después
      this.audio = new Audio();
      this.audio.src = "data:audio/wav;base64,UklGRiQAAABXQVZFZm10IBAAAAABAAEARKwAAIhYAQACABAAZGF0YQAAAAA=";
      this.audio.play().catch(() => {});
    }
    try {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      if (Ctx) { this.ctx = this.ctx || new Ctx(); this.ctx.resume?.(); }
    } catch { /* da igual */ }
    if (!this.synthesis || this._unlocked) return;
    this._unlocked = true;
    const u = new SpeechSynthesisUtterance(".");
    u.volume = 0.01;
    this.synthesis.speak(u);
  }

  // Datos de las esquinas (sesión, latencia…): ocultos salvo que el usuario los pida.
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
      b.title = this.active ? "Altavoces: White habla y no se ve el chat (V)" : "Conectar altavoces: modo voz (V)";
    }
    if (!this.active) this.hush();
    this._hud();
  }

  // Antes de mandar una orden: para medir lo que tarda la respuesta.
  kick_off() {
    this.hush();
    this._t0 = performance.now();
  }

  // White contesta: con altavoces se oye; sin ellos, solo se mueve la esfera.
  say(text) {
    if (this._t0) {
      this.latency = Math.round(performance.now() - this._t0);
      this._t0 = null;
      this.exchanges += 1;
    }
    const clean = forReading(text);
    // Siempre con la voz del servidor (una sola voz, de mujer): también lo que se escribe en el chat.
    if (!clean || !this.audio) {
      this.orb.speakText(text);
      return;
    }
    // iOS pierde el enunciado si se habla justo tras cancel(), y tras el micrófono tarda en devolver el altavoz.
    this.synthesis?.cancel();   // por si quedara algo de una voz del navegador
    const gen = this._gen;
    if (gen === this._gen) this._speak(clean);
  }

  // Parte el texto en frases (la primera suena enseguida y las demás se piden mientras tanto).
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
    const t = setTimeout(() => ctl.abort(), 15000);   // sin respuesta en 15 s: se descarta, no se queda colgado
    return fetch("/api/voice", {
      method: "POST", signal: ctl.signal,
      headers: { Authorization: `Bearer ${token.read()}`, "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    }).then((r) => { if (!r.ok) throw new Error(String(r.status)); return r.arrayBuffer(); }).finally(() => clearTimeout(t));
  }

  // Voz de Piper desde el servidor (suena en el iPhone); si falla, la del navegador.
  async _speakServer(clean) {
    const gen = this._gen;
    const phrases = this._phrases(clean);
    const orders = phrases.map((f) => { const p = this._askVoice(f); p.catch(() => {}); return p; });
    for (let i = 0; i < phrases.length; i++) {
      const data = await orders[i];
      if (gen !== this._gen) return;   // mientras llegaba el audio, le dijeron que se callara
      await this._touch(data, phrases[i], gen, i === phrases.length - 1);
      if (gen !== this._gen) return;
    }
  }

  // Toca un WAV y devuelve la promesa cuando termina.
  _touch(data, text, gen, last) {
    return new Promise(async (ready, bad) => {
      let closed = false, guard = null;
      const end = () => {
        if (closed) return;
        closed = true; clearTimeout(guard); this._closeTouch = null;
        if (last && gen === this._gen) { this.orb.hush?.(); this.orb.status("idle"); }
        ready();
      };
      this._closeTouch = end;   // callar() la cierra: así nunca queda una promesa colgada
      // Si el audio no termina (móvil que lo suspende, evento perdido), se da por acabado: duración + margen.
      guard = setTimeout(end, Math.max(6000, (envelope(data).length * 0.025 + 4) * 1000));
      try {   // 1.º un <audio> normal (desbloqueado con el toque)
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
      } catch (e1) {   // 2.º Web Audio: decodifica el WAV y lo toca sin pasar por <audio>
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
          g.gain.value = 1.6;   // un poco de ganancia fija: nunca más bajo
          source.connect(g); g.connect(this.ctx.destination);
          source.onended = end;
          this.orb.speakText(text);
          source.start();
        } catch (e2) { bad(e2); }
      }
    });
  }

  // Una sola voz: la del servidor. Si falla, no se mezcla otra (la del navegador): se avisa y se mueve la esfera.
  _speak(clean) {
    this._speakServer(clean).catch((e) => {
      window.showLast?.(`La voz de White no suena (${e.name || e.message}).`);
      this.orb.speakText(clean);
    });
  }

  hush() {
    this._gen += 1;
    window.dispatchEvent(new Event("white-hush"));   // también corta una simulación en marcha
    this.synthesis?.cancel();
    try { this.source?.stop(); } catch { /* ya parada */ }
    this.source = null;
    if (this.audio) { this.audio.onended = this.audio.onerror = null; try { this.audio.pause(); } catch { /* da igual */ } }
    this._closeTouch?.();
    this.orb.hush?.();   // ?.: una bola.js vieja en caché no rompe el panel
    if (this.orb.statusCurrent === "speaking") this.orb.status("idle");
  }

  _hud() {
    if (!this.active) return;
    const put = (id, v) => { const e = this.$(id); if (e && e.textContent !== v) e.textContent = v; };
    const s = Math.floor((Date.now() - this.start) / 1000);
    put("hud-status", CAPTION[this.orb.statusCurrent] || "");
    put("hud-session", `${String(Math.floor(s / 3600)).padStart(2, "0")}:${String(Math.floor(s / 60) % 60).padStart(2, "0")}`);
    put("hud-exchanges", String(this.exchanges).padStart(2, "0"));
    put("hud-latency", this.latency === null ? "—" : `${this.latency} ms`);
    put("hud-hour", new Date().toLocaleTimeString("es-ES", { hour: "2-digit", minute: "2-digit" }));
    put("hud-voice", "White");
  }
}
