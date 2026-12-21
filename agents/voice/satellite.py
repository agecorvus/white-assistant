"""Satélite de voz en el propio TrueNAS: micrófono → White → altavoz.

Conversa como una persona (dúplex): el micrófono NUNCA se cierra.
- Un hilo lee el micro sin parar y corta frases (`Cortador`).
- Otro hilo atiende: transcribe (`/api/oir`), filtra lo que nombra a «White», lo manda a
  `/api/mensaje` (canal `voz`) y reproduce `/api/voz`.
- Si Sam habla mientras White habla, se calla en el acto (el eco de su propia voz se mide y se descuenta).
- Si Sam habla mientras White piensa, la respuesta pendiente se descarta y atiende lo nuevo.
- «Cállate», «para», «silencio»: corta la voz y se queda callada, sin pasar por el cerebro.

El audio no se guarda. Solo se escribe en el registro lo que va dirigido a White.
Arranca en **simulación** (no ejecuta órdenes) salvo con VOZ_SIMULAR=0.

Uso: `python3 satelite.py` (escuchar) o `python3 satelite.py --nivel` (calibrar el micrófono).
"""

from __future__ import annotations

import http.client
import io
import json
import math
import re
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
import wave
import queue
import threading
from collections import deque
from array import array

from ear import BLOCK, FREQ, Cutter
from commands import filter_ear, normalize

BYTES_BLOCK = int(FREQ * BLOCK) * 2   # 16 bits, mono
CONVERSATION_S = int(os.environ.get("VOICE_CONVERSATION", "8"))   # segundos tras contestar en que no hace falta decir «White» (0 = siempre)
WAIT_COMMAND_S = 8                      # tras decir solo «White» (contesta «¿Sí?»), se espera la orden
QUEUE_S = 0.6                            # para no oír la cola (reverberación) de su propia voz
SILENCE_PHRASE = float(os.environ.get("VOICE_SILENCE", "0.9"))   # pausa que cierra una frase
FACTOR_ECO = float(os.environ.get("VOICE_ECO", "1.6"))            # cuánto más fuerte que su eco hay que hablar para cortarla
WAIT_SPEAKS_S = 3.0                    # si Sam está hablando, la respuesta espera como máximo esto
_COMMAND_HUSH = (r"callate|calla|cayate|silencio|para|parar|basta|stop|chiton|shh+|"
                 r"vale ya|vale ya esta|ya vale|ya esta|ya basta|no hables|deja de hablar|cierra la boca|espera|"
                 r"callate ya|calla ya|para ya|callate un momento|para un momento|espera un momento")
# Admite el nombre antes o después («White, cállate»), «por favor» y la orden repetida («para, para»).
_HUSH = re.compile(
    rf"^(white )?(({_COMMAND_HUSH})( ({_COMMAND_HUSH}))? ?)( por favor)?( white)?$")


def is_silent(text: str) -> bool:
    """«Cállate», «para», «silencio»…: se obedece sin preguntar al cerebro."""
    return bool(_HUSH.match(normalize(text)))


_URL = re.compile(r"https?://\S+|\b(?:\d{1,3}\.){3}\d{1,3}(?::\d+)?(?:/\S*)?|\bwww\.\S+", re.I)


def for_voice(text: str) -> str:
    """Lo que se dice en voz alta: sin URLs ni IPs (se ven en pantalla, no se leen)."""
    text = _URL.sub("", text or "")
    return re.sub(r"\s{2,}", " ", re.sub(r"\s+([,.;:])", r"\1", text)).strip(" ,;:")


def power(block: bytes) -> float:
    """Volumen de un bloque de 16 bits, de 0 a 1."""
    samples = array("h", block[: len(block) - len(block) % 2])
    if not samples:
        return 0.0
    return math.sqrt(sum(m * m for m in samples) / len(samples)) / 32768


def a_wav(blocks: list[bytes]) -> bytes:
    output = io.BytesIO()
    with wave.open(output, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(FREQ)
        w.writeframes(b"".join(blocks))
    return output.getvalue()


def words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-záéíóúñü0-9]+", text.lower()) if len(w) > 2]


def is_echo(ear: str, said: list[str]) -> bool:
    """Casi todo lo oído son palabras que White acaba de decir: es su propio altavoz."""
    ws, spoken = words(ear), set(words(" ".join(said)))
    return len(ws) >= 2 and sum(w in spoken for w in ws) >= 0.7 * len(ws)


class Brain:
    def __init__(self, url: str, token: str):
        self.url = url.rstrip("/")
        self.token = token

    def ask(self, path: str, body: bytes, kind: str, wait: float = 90) -> bytes:
        request = urllib.request.Request(self.url + path, data=body, headers={
            "Authorization": "Bearer " + self.token, "Content-Type": kind})
        with urllib.request.urlopen(request, timeout=wait) as r:
            return r.read()

    def hear(self, audio: bytes) -> str:
        return json.loads(self.ask("/api/hear", audio, "audio/wav"))["text"]

    def message(self, text: str) -> dict:
        body = json.dumps({"text": text, "channel": "voice"}).encode()
        # Un reintento si el cerebro cortó la conexión sin contestar (p. ej. al reiniciarse).
        # Las órdenes por voz se repiten sin riesgo: las destructivas piden «sí» igualmente.
        try:
            return json.loads(self.ask("/api/message", body, "application/json", 180))
        except (ConnectionError, http.client.RemoteDisconnected):
            time.sleep(2)
            return json.loads(self.ask("/api/message", body, "application/json", 180))

    def voice(self, text: str) -> bytes:
        return self.ask("/api/voice", json.dumps({"text": text}).encode(), "application/json")


class Satellite:
    """La conversación, sin micrófono ni altavoz (para probarla)."""

    def __init__(self, brain, play, simulate: bool = True, clock=time.monotonic,
                 stop=None, discard=None):
        self.brain = brain
        self.play = play              # función(wav): reproduce y vuelve al acabar
        self.simulate = simulate
        self.clock = clock
        self.stop = stop or (lambda: None)             # corta la voz que esté sonando
        self.discard = discard or (lambda: False)    # True si hay algo nuevo y la respuesta sobra
        self.opened_until = 0.0
        self.gen = 0               # sube cada vez que se la corta: lo que estaba en cola se descarta
        self.said: list[tuple[float, str]] = []   # (momento, frase) de lo que ha dicho hace poco

    def say(self, text: str) -> None:
        text = for_voice(text)
        gen = self.gen
        if not text or self.discard():
            return
        self.said = [(t, x) for t, x in self.said if self.clock() - t < 20] + [(self.clock(), text)]
        wav = self.brain.voice(text[:700])
        if gen == self.gen and not self.discard():    # durante la síntesis puede haberle hablado otra vez
            self.play(wav)

    def cut(self) -> None:
        """Calla a White ya y descarta lo que tuviera pendiente de decir."""
        self.gen += 1
        self.stop()

    def understand(self, audio: bytes, started: float | None = None, opened: bool = False) -> str | None:
        """Transcribe y filtra: la orden dirigida a White, o None."""
        started = self.clock() if started is None else started
        ear = self.brain.hear(audio)
        if is_echo(ear, [x for t, x in self.said if self.clock() - t < 20]):
            return None
        return filter_ear(ear, opened or started < self.opened_until)

    def run(self, command: str) -> str:
        print(f"Para White: {command}", flush=True)
        if is_silent(command):
            self.cut()
            self.opened_until = 0.0
            return command
        pending_items = []
        if command == "white":
            pass   # solo el nombre: se queda escuchando, sin decir nada
        elif self.simulate:
            self.say(f"Simulación. He entendido: {command}")
        else:
            # La conversación sigue abierta mientras piensa: «cállate» no necesita el nombre.
            self.opened_until = self.clock() + 60
            r = self.brain.message(command)
            pending_items = r.get("pending_items") or []
            self.say(r.get("text", ""))
        wait = WAIT_COMMAND_S if command == "white" else CONVERSATION_S
        # Con algo por confirmar, el «sí» tiene que nombrar a White: así no lo da la tele.
        self.opened_until = 0.0 if pending_items else self.clock() + wait
        return command

    def attend(self, audio: bytes, started: float | None = None, opened: bool = False) -> str | None:
        """Una frase oída. Devuelve la orden atendida o None si no iba con White."""
        command = self.understand(audio, started, opened)
        return None if command is None else self.run(command)


class Speaker:
    """`aplay` que se puede cortar en seco."""

    def __init__(self, device: str):
        self.device = device
        self.proc: subprocess.Popen | None = None

    def playing(self) -> bool:
        p = self.proc
        return p is not None and p.poll() is None

    def play(self, wav: bytes) -> None:
        p = subprocess.Popen(["aplay", "-q", "-D", self.device, "-"], stdin=subprocess.PIPE)
        self.proc = p
        threading.Thread(target=_dump, args=(p, wav), daemon=True).start()
        try:
            p.wait(timeout=120)
        except subprocess.TimeoutExpired:
            p.kill()
        finally:
            self.proc = None

    def stop(self) -> None:
        p = self.proc
        if p is not None and p.poll() is None:
            p.kill()     # corte seco, sin dejar que aplay vacíe su búfer


class Listener:
    """Hilo que atiende las frases mientras el micrófono sigue abierto."""

    def __init__(self, satellite: Satellite):
        self.sat = satellite
        self.queue: queue.Queue = queue.Queue()
        self.listings: deque = deque()    # órdenes ya entendidas mientras se esperaba la respuesta
        self.active = False
        self.speaking = False           # el micro oye hablar a Sam ahora mismo
        satellite.discard = self.has_fresh

    def occupied(self) -> bool:
        return self.active or not self.queue.empty() or bool(self.listings)

    def put(self, audio: bytes, started: float, opened: bool) -> None:
        self.queue.put((audio, started, opened))

    def has_fresh(self) -> bool:
        """¿Ha dicho Sam algo nuevo para White mientras ella pensaba? Entonces la respuesta vieja sobra."""
        limit = time.monotonic() + WAIT_SPEAKS_S
        while self.speaking and time.monotonic() < limit:
            time.sleep(0.05)
        while True:
            try:
                audio, started, opened = self.queue.get_nowait()
            except queue.Empty:
                break
            try:
                command = self.sat.understand(audio, started, True)
            except (OSError, ValueError, subprocess.SubprocessError):
                continue
            if command is not None:
                self.listings.append(command)
        return bool(self.listings)

    def loop(self) -> None:
        while True:
            try:
                if self.listings:
                    command = self.listings.popleft()
                else:
                    audio, started, opened = self.queue.get()
                    self.active = True
                    command = self.sat.understand(audio, started, opened)
                self.active = True
                if command is not None:
                    self.sat.run(command)
            except urllib.error.HTTPError as e:
                print(f"El cerebro contesta {e.code}", flush=True)   # 503: en reposo o sin Whisper/voz
            except (OSError, ValueError, subprocess.SubprocessError) as e:
                print(f"Fallo al atender: {type(e).__name__}: {e}", flush=True)
            finally:
                self.active = False


def record(device: str) -> subprocess.Popen:
    return subprocess.Popen(
        ["arecord", "-q", "-D", device, "-f", "S16_LE", "-r", str(FREQ), "-c", "1", "-t", "raw"],
        stdout=subprocess.PIPE)


def _dump(process: subprocess.Popen, wav: bytes) -> None:
    try:
        process.stdin.write(wav)
        process.stdin.close()
    except OSError:
        pass


def stop(process: subprocess.Popen) -> None:
    process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()


class Listen:
    """Decide, bloque a bloque, si es una frase para atender o Sam hablando encima de White."""

    def __init__(self, threshold: float, speaker, listener: Listener, clock=time.monotonic):
        self.threshold, self.speaker, self.listener, self.clock = threshold, speaker, listener, clock
        self.cutter = Cutter(threshold, silence_s=SILENCE_PHRASE)
        self.recents: deque = deque(maxlen=14)
        self.eco: list[float] = []
        self.consecutive = 0
        self.was_playing = False
        self.until = 0.0           # no se atiende nada antes de este instante (cola de su propia voz)
        self.broke_in = False      # esta frase empezó encima de White
        self.start = 0.0
        self.needed_items = max(2, int(0.25 / BLOCK))
        self.measurement = int(0.4 / BLOCK)

    def block(self, data: bytes) -> None:
        level = power(data)
        if self.speaker.playing():
            self._meanwhile_speaks(level, data)
            return
        if self.was_playing:            # acaba de callar: reinicio y pausa corta para no oír su cola
            self.was_playing = False
            self.cutter = Cutter(self.threshold, silence_s=SILENCE_PHRASE)
            self.until = self.clock() + QUEUE_S
        if self.clock() < self.until:
            return
        before = self.cutter.speaking()
        phrase = self.cutter.meter(level, data)
        self.listener.speaking = self.cutter.speaking()
        if not before and self.cutter.speaking():
            self.start = self.clock()
        if phrase is not None:
            opened = self.broke_in or self.listener.occupied()
            self.broke_in = False
            self.listener.put(a_wav(phrase), self.start, opened)

    def _meanwhile_speaks(self, level: float, data: bytes) -> None:
        if not self.was_playing:
            self.was_playing, self.eco, self.consecutive = True, [], 0
            self.cutter = Cutter(self.threshold, silence_s=SILENCE_PHRASE)
        self.recents.append((level, data))
        if len(self.eco) < self.measurement:       # primeros 0,4 s: se mide el eco de su propia voz
            self.eco.append(level)
            return
        limit = max(self.threshold * 2.5, FACTOR_ECO * max(self.eco))
        if level <= limit:                   # el eco sube y baja con su voz: la referencia lo sigue
            self.eco = (self.eco + [level])[-int(1.5 / BLOCK):]
        self.consecutive = self.consecutive + 1 if level > limit else 0
        if self.consecutive >= self.needed_items:
            print("Interrumpida: le han hablado encima", flush=True)
            self.speaker.stop()
            self.listener.sat.gen += 1     # lo que estuviera en cola ya no se dirá
            self.was_playing, self.broke_in, self.consecutive = False, True, 0
            self.cutter = Cutter(self.threshold, silence_s=SILENCE_PHRASE)
            for n, b in list(self.recents)[-(self.needed_items + 4):]:
                self.cutter.meter(n, b)
            self.start = self.clock()
            self.until = 0.0


def listen_to(micro: str, listen: Listen) -> None:
    """Lee el micro sin parar y para siempre: nunca se cierra mientras White piensa o habla."""
    process = record(micro)
    try:
        while True:
            data = process.stdout.read(BYTES_BLOCK)
            if not data:
                raise RuntimeError("El micrófono ha dejado de dar audio")
            listen.block(data)
    finally:
        stop(process)


def measure(micro: str, seconds: int = 10) -> None:
    process = record(micro)
    try:
        for _ in range(seconds):
            levels = [power(process.stdout.read(BYTES_BLOCK)) for _ in range(int(1 / BLOCK))]
            print(f"media {sum(levels) / len(levels):.4f}  máximo {max(levels):.4f}", flush=True)
    finally:
        stop(process)


def main() -> int:
    micro = os.environ.get("VOICE_MICRO", "plughw:CARD=Webcam,DEV=0")
    speaker_disp = os.environ.get("VOICE_SPEAKER", "plughw:CARD=N32,DEV=0")
    threshold = float(os.environ.get("VOICE_THRESHOLD", "0.012"))
    if "--level" in sys.argv:
        measure(micro)
        return 0
    token = os.environ.get("WHITE_TOKEN", "")
    if not token:
        print("Falta WHITE_TOKEN", file=sys.stderr)
        return 2
    simulate = os.environ.get("VOICE_SIMULATE", "1") != "0"
    speaker = Speaker(speaker_disp)
    satellite = Satellite(Brain(os.environ.get("WHITE_URL", "http://brain:8700"), token),
                        speaker.play, simulate, stop=speaker.stop)
    listener = Listener(satellite)
    threading.Thread(target=listener.loop, daemon=True).start()
    print(f"Escuchando ({'SIMULACIÓN' if simulate else 'real'}); micro {micro}, altavoz {speaker_disp}", flush=True)
    listen_to(micro, Listen(threshold, speaker, listener))
    return 0


if __name__ == "__main__":
    sys.exit(main())
