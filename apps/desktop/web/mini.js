// Ventana mini de la app de escritorio: la bola, la voz y la conversación.
//
// Lo oído llega de Python (oido.py → proxy) por long-poll en /_app/oido, ya filtrado y
// contestado. Lo escrito aquí va a /_app/orden. White habla con la voz del sistema
// (speechSynthesis: en Windows, las voces españolas de Microsoft); si no hay ninguna en
// español, habla Python (/_app/decir). Mientras habla, el micrófono se pausa.
import { Orb } from "/js/orb.js";
import { forReading } from "/js/voice.js";

const $ = (id) => document.getElementById(id);
const orb = new Orb($("orb"), null);
const CAPTION = { idle: "En espera", listening: "Listening", thinking: "Thinking", speaking: "Speaking" };
let audioLocal = false; // lo fija el estado de la app (audio_local)
const synthesis = "speechSynthesis" in window ? window.speechSynthesis : null;
let voice = null;
let muted = false;

function putStatus(e) {
  orb.status(e);
  $("status").textContent = muted && e === "idle" ? "Micro silenciado" : CAPTION[e] || e;
}

// Voz: femenina, española, pausada y con un punto grave (mayordomo digital, sin imitar a nadie).
const PREFERRED = [/elvira/i, /helena/i, /laura/i, /paola/i, /sabina/i, /monica/i, /lucia/i];
function chooseVoice() {
  if (!synthesis) return;
  const voices = synthesis.getVoices().filter((v) => v.lang && v.lang.toLowerCase().startsWith("es"));
  const es = voices.filter((v) => v.lang === "es-ES");
  voice = null;
  for (const pattern of PREFERRED) {
    voice = es.find((v) => pattern.test(v.name)) || voices.find((v) => pattern.test(v.name));
    if (voice) break;
  }
  voice = voice || es[0] || voices[0] || null;
}
if (synthesis) { chooseVoice(); synthesis.addEventListener?.("voiceschanged", chooseVoice); }

const notify = (path, data) => fetch(path, {
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data || {}),
}).then((r) => r.json()).catch(() => ({}));

function show(tu, white) {
  const b = $("burbuja");
  b.innerHTML = "";
  if (tu) { const s = document.createElement("span"); s.className = "tu"; s.textContent = "Tú: " + tu; b.append(s); }
  if (white) b.append(document.createTextNode(white));
  b.hidden = !tu && !white;
  clearTimeout(show.t);
  show.t = setTimeout(() => { b.hidden = true; }, 25000);
}

let audioCurrent = null;

// Corta lo que White está diciendo (Sam le habla encima).
function hushNow() {
  try { audioCurrent?.pause(); } catch {}
  audioCurrent = null;
  synthesis?.cancel();
  orb.hush?.();
  putStatus("listening");
  notify("/_app/speaking", { yes: false });
}

// Habla con la voz del servidor. Devuelve true si ha sonado (y llamará a fin al acabar).
async function voiceServer(text, end) {
  try {
    const r = await fetch("/api/voice", { method: "POST", headers: { "Content-Type": "application/json" },
                                        body: JSON.stringify({ text }) });
    if (!r.ok) return false;
    const url = URL.createObjectURL(await r.blob());
    const a = new Audio(url);
    audioCurrent = a;
    const wrap_up = () => { URL.revokeObjectURL(url); if (audioCurrent === a) audioCurrent = null; end(); };
    a.onended = a.onerror = wrap_up;
    a.onplay = () => orb.speakText?.(text);
    await a.play();
    return true;
  } catch { return false; }
}

async function say(text) {
  const clean = forReading(text);
  if (!clean) { putStatus("idle"); return; }
  putStatus("speaking");
  await notify("/_app/speaking", { yes: true });
  const end = () => { orb.hush?.(); putStatus("idle"); notify("/_app/speaking", { yes: false }); };
  // Primero la voz del servidor (Piper, la misma del panel); si no hay, la del sistema.
  // Con audio_local = no, el PC no reproduce nada: solo se muestra el texto.
  if (!audioLocal) { orb.speakText?.(clean); end(); return; }
  if (await voiceServer(clean, end)) return;
  if (synthesis && voice) {
    const u = new SpeechSynthesisUtterance(clean);
    u.voice = voice; u.lang = voice.lang; u.rate = 0.98; u.pitch = 1;
    u.onstart = () => orb.speakText(clean);
    u.onboundary = () => orb.amplitude(0.6 + Math.random() * 0.4);
    u.onend = u.onerror = end;
    synthesis.cancel();
    synthesis.speak(u);
  } else {
    orb.speakText(clean);
    await notify("/_app/say", { text: clean });
    end();
  }
}

// ---------- lo oído (Python) ----------
async function listen_to() {
  for (;;) {
    let r;
    try { r = await fetch("/_app/ear?wait=25").then((x) => x.json()); }
    catch { await new Promise((ok) => setTimeout(ok, 2000)); continue; }
    for (const ev of r.events || []) {
      if (ev.kind === "listening" && orb.statusCurrent === "idle") putStatus("listening");
      else if (ev.kind === "ear") { show(ev.text, ""); putStatus("thinking"); }
      else if (ev.kind === "nothing" && orb.statusCurrent !== "speaking") putStatus("idle");
      else if (ev.kind === "answer") { show(ev.ear, ev.text); if (ev.text) say(ev.text); else putStatus("idle"); }
      else if (ev.kind === "interrupt") hushNow();
      else if (ev.kind === "say") { show("", ev.text); say(ev.text); }
    }
  }
}

// ---------- escribir ----------
async function send(text) {
  text = text.trim();
  if (!text) return;
  show(text, "");
  putStatus("thinking");
  const r = await notify("/_app/command", { text, voice: false });
  show(text, r.text || "");
  if (r.text) say(r.text); else putStatus("idle");
}

function openKeyboard() {
  const f = $("write");
  f.hidden = false;
  $("text").focus();
}
$("write").addEventListener("submit", (e) => {
  e.preventDefault();
  const t = $("text").value;
  $("text").value = "";
  $("write").hidden = true;
  send(t);
});
$("text").addEventListener("keydown", (e) => { if (e.key === "Escape") $("write").hidden = true; });
document.addEventListener("keydown", (e) => {
  if ($("write").hidden && e.key.length === 1 && !e.ctrlKey && !e.metaKey) openKeyboard();
});
$("btn-keyboard").onclick = openKeyboard;
$("btn-panel").onclick = () => notify("/_app/launch", { window: { view: "asistente", title: "el panel", monitor: "free" } });
$("btn-silence").onclick = async () => {
  muted = !muted;
  $("btn-silence").classList.toggle("off", muted);
  $("btn-silence").title = muted ? "Micrófono silenciado: pulsa para escuchar" : "Micrófono: pulsa para silenciar";
  await notify("/_app/window", { action: muted ? "mute" : "listen_to" });
  putStatus(orb.statusCurrent);
};

// ---------- arranque: saludo ----------
(async () => {
  putStatus("idle");
  const e = await fetch("/_app/status").then((x) => x.json()).catch(() => ({}));
  audioLocal = !!e.audio_local;
  if (!e.ear) $("btn-silence").hidden = true;
  if (e.alert) show("", e.alert);
  if (e.greeting) setTimeout(() => { show("", e.greeting); say(e.greeting); }, 700);
  listen_to();
})();
