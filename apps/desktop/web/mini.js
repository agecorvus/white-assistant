// The desktop app's small window: the orb, the voice and the conversation.
//
// What is heard arrives from Python (ear.py -> proxy) by long-polling /_app/ear, already filtered
// and answered. What is typed here goes to /_app/command. White speaks with the server's voice or
// the system's (speechSynthesis); if there is none for the language, Python speaks (/_app/say).
// The microphone pauses while White is speaking.
import { Orb } from "/js/orb.js";
import { forReading } from "/js/voice.js";

const $ = (id) => document.getElementById(id);
const orb = new Orb($("orb"), null);
const CAPTION = { idle: "Standby", listening: "Listening", thinking: "Thinking", speaking: "Speaking" };
let audioLocal = false; // set by the app's status (audio_local)
let language = "en-US";  // set by the app's status (desktop.ini)
const synthesis = "speechSynthesis" in window ? window.speechSynthesis : null;
let voice = null;
let muted = false;

function putStatus(e) {
  orb.status(e);
  $("status").textContent = muted && e === "idle" ? "Mic muted" : CAPTION[e] || e;
}

// Voice: female and calm if there is one (a digital butler, imitating nobody).
const PREFERRED = [/sonia/i, /libby/i, /aria/i, /jenny/i, /hazel/i, /zira/i, /samantha/i];
function chooseVoice() {
  if (!synthesis) return;
  const base = language.slice(0, 2).toLowerCase();
  const voices = synthesis.getVoices().filter((v) => v.lang && v.lang.toLowerCase().startsWith(base));
  const local = voices.filter((v) => v.lang.replace("_", "-") === language);
  voice = null;
  for (const pattern of PREFERRED) {
    voice = local.find((v) => pattern.test(v.name)) || voices.find((v) => pattern.test(v.name));
    if (voice) break;
  }
  voice = voice || local[0] || voices[0] || null;
}
if (synthesis) synthesis.addEventListener?.("voiceschanged", chooseVoice);

const notify = (path, data) => fetch(path, {
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data || {}),
}).then((r) => r.json()).catch(() => ({}));

function show(you, white) {
  const b = $("bubble");
  b.innerHTML = "";
  if (you) { const s = document.createElement("span"); s.className = "you"; s.textContent = "You: " + you; b.append(s); }
  if (white) b.append(document.createTextNode(white));
  b.hidden = !you && !white;
  clearTimeout(show.t);
  show.t = setTimeout(() => { b.hidden = true; }, 25000);
}

let audioCurrent = null;

// Cuts off what White is saying (the user is talking over it).
function hushNow() {
  try { audioCurrent?.pause(); } catch {}
  audioCurrent = null;
  synthesis?.cancel();
  orb.hush?.();
  putStatus("listening");
  notify("/_app/speaking", { yes: false });
}

// Speaks with the server's voice. Returns true if it played (and will call end when done).
async function voiceServer(text, end) {
  try {
    const r = await fetch("/api/voice", { method: "POST", headers: { "Content-Type": "application/json" },
                                          body: JSON.stringify({ text }) });
    if (!r.ok) return false;
    const url = URL.createObjectURL(await r.blob());
    const a = new Audio(url);
    audioCurrent = a;
    const done = () => { URL.revokeObjectURL(url); if (audioCurrent === a) audioCurrent = null; end(); };
    a.onended = a.onerror = done;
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
  // With audio_local = no, the PC plays nothing: the text is only shown.
  if (!audioLocal) { orb.speakText?.(clean); end(); return; }
  // First the server's voice (the same one as the panel); if there is none, the system's.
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

// ---------- what was heard (Python) ----------
async function listen() {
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

// ---------- typing ----------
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
$("btn-panel").onclick = () => notify("/_app/launch", { window: { view: "assistant", title: "the panel", monitor: "free" } });
$("btn-silence").onclick = async () => {
  muted = !muted;
  $("btn-silence").classList.toggle("off", muted);
  $("btn-silence").title = muted ? "Microphone muted: press to listen" : "Microphone: press to mute";
  await notify("/_app/window", { action: muted ? "mute" : "listen_to" });
  putStatus(orb.statusCurrent);
};

// ---------- start: greeting ----------
(async () => {
  putStatus("idle");
  const e = await fetch("/_app/status").then((x) => x.json()).catch(() => ({}));
  audioLocal = !!e.audio_local;
  language = e.language || language;
  chooseVoice();
  if (!e.ear) $("btn-silence").hidden = true;
  if (e.alert) show("", e.alert);
  if (e.greeting) setTimeout(() => { show("", e.greeting); say(e.greeting); }, 700);
  listen();
})();
