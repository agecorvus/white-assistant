"""Voice satellite on the server itself: microphone -> White -> speaker.

It talks like a person (full duplex): the microphone is NEVER closed.
- One thread reads the microphone non-stop and cuts phrases (`Cutter`).
- Another one attends: transcribes (`/api/hear`), keeps what mentions "White", sends it to
  `/api/message` (channel `voice`) and plays `/api/voice`.
- If you speak while White speaks, it shuts up at once (the echo of its voice is measured and
  discounted).
- If you speak while White thinks, the pending answer is dropped and the new thing is attended.
- "Shut up", "stop", "be quiet": cuts the voice and stays quiet, without asking the brain.

The audio is not saved. Only what is addressed to White is written to the log.
It starts in **simulation** (runs no orders) unless VOICE_SIMULATE=0.

Usage: `python3 satellite.py` (listen) or `python3 satellite.py --level` (calibrate the microphone).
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
CONVERSATION_S = int(os.environ.get("VOICE_CONVERSATION", "8"))   # seconds after answering in which "White" is not needed
WAIT_COMMAND_S = 8                      # after saying only "White", wait this long for the order
QUEUE_S = 0.6                            # not to hear the tail (reverb) of its own voice
SILENCE_PHRASE = float(os.environ.get("VOICE_SILENCE", "0.9"))   # pause that closes a phrase
FACTOR_ECO = float(os.environ.get("VOICE_ECO", "1.6"))            # how much louder than its echo you must speak to cut it off
WAIT_SPEAKS_S = 3.0                    # if you are speaking, the answer waits at most this long
_COMMAND_HUSH = (r"shut up|shut it|be quiet|quiet|silence|hush|shh+|zip it|stop|stop it|stop talking|"
                 r"stop speaking|enough|that s enough|thats enough|that will do|wait|wait a moment|"
                 r"wait a second|hold on|not now")
# Accepts the name before or after ("White, shut up"), "please" and a repeated order ("stop, stop").
_HUSH = re.compile(
    rf"^((hey )?white )?(({_COMMAND_HUSH})( ({_COMMAND_HUSH}))? ?)( please)?( white)?$")


def is_silent(text: str) -> bool:
    """"Shut up", "stop", "hush"...: obeyed without asking the brain."""
    return bool(_HUSH.match(normalize(text)))


_URL = re.compile(r"https?://\S+|\b(?:\d{1,3}\.){3}\d{1,3}(?::\d+)?(?:/\S*)?|\bwww\.\S+", re.I)


def for_voice(text: str) -> str:
    """What is said aloud: no URLs or IPs (they are shown on screen, not read)."""
    text = _URL.sub("", text or "")
    return re.sub(r"\s{2,}", " ", re.sub(r"\s+([,.;:])", r"\1", text)).strip(" ,;:")


def power(block: bytes) -> float:
    """Loudness of a 16-bit block, from 0 to 1."""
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
    return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 2]


def is_echo(ear: str, said: list[str]) -> bool:
    """Almost everything heard are words White has just said: it is its own speaker."""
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
        # One retry if the brain dropped the connection without answering (e.g. while restarting).
        # Repeating a spoken order is harmless: destructive ones ask for a "yes" anyway.
        try:
            return json.loads(self.ask("/api/message", body, "application/json", 180))
        except (ConnectionError, http.client.RemoteDisconnected):
            time.sleep(2)
            return json.loads(self.ask("/api/message", body, "application/json", 180))

    def voice(self, text: str) -> bytes:
        return self.ask("/api/voice", json.dumps({"text": text}).encode(), "application/json")


class Satellite:
    """The conversation, without microphone or speaker (so that it can be tested)."""

    def __init__(self, brain, play, simulate: bool = True, clock=time.monotonic,
                 stop=None, discard=None):
        self.brain = brain
        self.play = play              # function(wav): plays it and returns when done
        self.simulate = simulate
        self.clock = clock
        self.stop = stop or (lambda: None)             # cuts the voice that is playing
        self.discard = discard or (lambda: False)    # True if there is something new and the answer is stale
        self.opened_until = 0.0
        self.gen = 0               # goes up every time it is cut off: what was queued is dropped
        self.said: list[tuple[float, str]] = []   # (moment, phrase) of what it said lately

    def say(self, text: str) -> None:
        text = for_voice(text)
        gen = self.gen
        if not text or self.discard():
            return
        self.said = [(t, x) for t, x in self.said if self.clock() - t < 20] + [(self.clock(), text)]
        wav = self.brain.voice(text[:700])
        if gen == self.gen and not self.discard():    # you may have spoken again during the synthesis
            self.play(wav)

    def cut(self) -> None:
        """Shuts White up now and drops what it still had to say."""
        self.gen += 1
        self.stop()

    def understand(self, audio: bytes, started: float | None = None, opened: bool = False) -> str | None:
        """Transcribes and filters: the order addressed to White, or None."""
        started = self.clock() if started is None else started
        ear = self.brain.hear(audio)
        if is_echo(ear, [x for t, x in self.said if self.clock() - t < 20]):
            return None
        return filter_ear(ear, opened or started < self.opened_until)

    def run(self, command: str) -> str:
        print(f"For White: {command}", flush=True)
        if is_silent(command):
            self.cut()
            self.opened_until = 0.0
            return command
        pending_items = []
        if command == "white":
            pass   # only the name: it keeps listening and says nothing
        elif self.simulate:
            self.say(f"Simulation. I understood: {command}")
        else:
            # The conversation stays open while it thinks: "shut up" needs no name.
            self.opened_until = self.clock() + 60
            r = self.brain.message(command)
            pending_items = r.get("pending_items") or []
            self.say(r.get("text", ""))
        wait = WAIT_COMMAND_S if command == "white" else CONVERSATION_S
        # With something to confirm, the "yes" must name White: the TV can't give it.
        self.opened_until = 0.0 if pending_items else self.clock() + wait
        return command

    def attend(self, audio: bytes, started: float | None = None, opened: bool = False) -> str | None:
        """A phrase heard. Returns the order attended, or None if it was not for White."""
        command = self.understand(audio, started, opened)
        return None if command is None else self.run(command)


class Speaker:
    """`aplay` that can be cut off dead."""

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
            p.kill()     # hard cut, without letting aplay drain its buffer


class Listener:
    """Thread that attends the phrases while the microphone stays open."""

    def __init__(self, satellite: Satellite):
        self.sat = satellite
        self.queue: queue.Queue = queue.Queue()
        self.listings: deque = deque()    # orders understood while waiting for the answer
        self.active = False
        self.speaking = False           # the microphone hears you speaking right now
        satellite.discard = self.has_fresh

    def occupied(self) -> bool:
        return self.active or not self.queue.empty() or bool(self.listings)

    def put(self, audio: bytes, started: float, opened: bool) -> None:
        self.queue.put((audio, started, opened))

    def has_fresh(self) -> bool:
        """Did you say something new to White while it was thinking? Then the old answer is stale."""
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
                print(f"The brain answers {e.code}", flush=True)   # 503: asleep, or without Whisper/voice
            except (OSError, ValueError, subprocess.SubprocessError) as e:
                print(f"Failed to attend: {type(e).__name__}: {e}", flush=True)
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
    """Decides, block by block, whether it is a phrase to attend or you talking over White."""

    def __init__(self, threshold: float, speaker, listener: Listener, clock=time.monotonic):
        self.threshold, self.speaker, self.listener, self.clock = threshold, speaker, listener, clock
        self.cutter = Cutter(threshold, silence_s=SILENCE_PHRASE)
        self.recents: deque = deque(maxlen=14)
        self.eco: list[float] = []
        self.consecutive = 0
        self.was_playing = False
        self.until = 0.0           # nothing is attended before this instant (tail of its own voice)
        self.broke_in = False      # this phrase started on top of White
        self.start = 0.0
        self.needed_items = max(2, int(0.25 / BLOCK))
        self.measurement = int(0.4 / BLOCK)

    def block(self, data: bytes) -> None:
        level = power(data)
        if self.speaker.playing():
            self._meanwhile_speaks(level, data)
            return
        if self.was_playing:            # it has just stopped: reset, and a short pause not to hear its tail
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
        if len(self.eco) < self.measurement:       # first 0.4 s: measure the echo of its own voice
            self.eco.append(level)
            return
        limit = max(self.threshold * 2.5, FACTOR_ECO * max(self.eco))
        if level <= limit:                   # the echo rises and falls with its voice: the reference follows it
            self.eco = (self.eco + [level])[-int(1.5 / BLOCK):]
        self.consecutive = self.consecutive + 1 if level > limit else 0
        if self.consecutive >= self.needed_items:
            print("Interrupted: spoken over", flush=True)
            self.speaker.stop()
            self.listener.sat.gen += 1     # whatever was queued will not be said
            self.was_playing, self.broke_in, self.consecutive = False, True, 0
            self.cutter = Cutter(self.threshold, silence_s=SILENCE_PHRASE)
            for n, b in list(self.recents)[-(self.needed_items + 4):]:
                self.cutter.meter(n, b)
            self.start = self.clock()
            self.until = 0.0


def listen_to(micro: str, listen: Listen) -> None:
    """Reads the microphone non-stop: it is never closed while White thinks or speaks."""
    process = record(micro)
    try:
        while True:
            data = process.stdout.read(BYTES_BLOCK)
            if not data:
                raise RuntimeError("The microphone stopped giving audio")
            listen.block(data)
    finally:
        stop(process)


def measure(micro: str, seconds: int = 10) -> None:
    process = record(micro)
    try:
        for _ in range(seconds):
            levels = [power(process.stdout.read(BYTES_BLOCK)) for _ in range(int(1 / BLOCK))]
            print(f"average {sum(levels) / len(levels):.4f}  maximum {max(levels):.4f}", flush=True)
    finally:
        stop(process)


def main() -> int:
    micro = os.environ.get("VOICE_MICRO", "default")
    speaker_disp = os.environ.get("VOICE_SPEAKER", "default")
    threshold = float(os.environ.get("VOICE_THRESHOLD", "0.012"))
    if "--level" in sys.argv:
        measure(micro)
        return 0
    token = os.environ.get("WHITE_TOKEN", "")
    if not token:
        print("WHITE_TOKEN is missing", file=sys.stderr)
        return 2
    simulate = os.environ.get("VOICE_SIMULATE", "1") != "0"
    speaker = Speaker(speaker_disp)
    satellite = Satellite(Brain(os.environ.get("WHITE_URL", "http://brain:8700"), token),
                        speaker.play, simulate, stop=speaker.stop)
    listener = Listener(satellite)
    threading.Thread(target=listener.loop, daemon=True).start()
    print(f"Listening ({'SIMULATION' if simulate else 'live'}); mic {micro}, speaker {speaker_disp}", flush=True)
    listen_to(micro, Listen(threshold, speaker, listener))
    return 0


if __name__ == "__main__":
    sys.exit(main())
