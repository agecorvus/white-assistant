"""The desktop app's ear: microphone -> phrases -> text, all on this PC (nothing leaves it).

- Microphone through `sounddevice` at 16 kHz mono.
- Cuts by energy: a phrase starts when the voice goes over the threshold (keeping 300 ms from
  before, so the first syllable isn't lost) and ends after 0.8 s of silence. 0.4 to 15 s long.
- Speech to text with local faster-whisper (`small` model, int8, "White" as a hint).
- While White is speaking it only watches for you cutting in (otherwise it would hear itself).

It is optional: without `sounddevice` or `faster-whisper` you type in the small window.
`Cutter` is pure (no microphone) so that it can be tested anywhere.
"""

from __future__ import annotations

import threading
import time
from collections import deque

FREQ = 16000
BLOCK = 0.03                 # 30 ms per block
PREVIOUS = int(0.3 / BLOCK)    # blocks kept from before the start
SILENCE_END = int(0.8 / BLOCK)
MIN_PHRASE = int(0.4 / BLOCK)
MAX_PHRASE = int(15 / BLOCK)
# Barge-in: a loud and sustained voice while White is speaking.
THRESHOLD_INTERRUPTION = 0.05
BLOCKS_INTERRUPTION = 10  # ~0.3 s


class Cutter:
    """Takes the energy of each block (and the block) and returns a whole phrase when it ends."""

    def __init__(self, threshold: float = 0.012, silence_s: float = 0.8):
        self.silence_end = int(silence_s / BLOCK)  # silence that ends the phrase
        self.threshold = threshold
        self.noise = threshold / 2       # adapts to the noise of the room
        self.previous: deque = deque(maxlen=PREVIOUS)
        self.phrase: list = []
        self.silent = 0

    def speaking(self) -> bool:
        return bool(self.phrase)

    def meter(self, power: float, block) -> list | None:
        threshold = max(self.threshold, self.noise * 3)
        voice = power > threshold
        if not self.phrase:
            if voice:
                self.phrase = list(self.previous) + [block]
                self.silent = 0
            else:
                self.noise = 0.98 * self.noise + 0.02 * power
                self.previous.append(block)
            return None
        self.phrase.append(block)
        self.silent = 0 if voice else self.silent + 1
        if self.silent >= self.silence_end or len(self.phrase) >= MAX_PHRASE:
            phrase, self.phrase = self.phrase, []
            self.previous.clear()
            util = len(phrase) - self.silent
            self.silent = 0
            return phrase if util >= MIN_PHRASE else None
        return None


class Ear:
    """Listens on a thread. `to_hear(text, s)` gets each phrase; `to_kick_off()` fires when a voice starts."""

    def __init__(self, to_hear, to_kick_off=None, model: str = "small", device=None, to_interrupt=None,
                 language: str = "en"):
        import numpy as np  # noqa: F401  (checks that it is there)
        import sounddevice  # noqa: F401
        from faster_whisper import WhisperModel
        self.to_hear = to_hear
        self.language = language or "en"
        # Words Whisper should expect; only in English, so it doesn't drag other languages.
        self.hint = ("White, the home assistant. Hey White, open the 3D workshop."
                     if self.language == "en" else "White.")
        self.to_kick_off = to_kick_off or (lambda: None)
        self.device = device
        self.to_interrupt = to_interrupt
        self.mute = False  # microphone muted by the user: never interrupts
        self.whisper = WhisperModel(model, device="cpu", compute_type="int8")
        self.paused = threading.Event()
        self.stopped = threading.Event()
        self.cutter = Cutter()

    def pause(self, yes: bool) -> None:
        if yes:
            self.paused.set()
        else:
            # A breather, so it doesn't catch the end of its own voice.
            threading.Timer(0.35, self.paused.clear).start()

    def start_up(self) -> None:
        threading.Thread(target=self._loop, name="ear", daemon=True).start()

    def stop(self) -> None:
        self.stopped.set()

    def _loop(self) -> None:
        import numpy as np
        import sounddevice as sd
        n = int(FREQ * BLOCK)
        with sd.InputStream(samplerate=FREQ, channels=1, dtype="float32", blocksize=n, device=self.device) as ent:
            notified = False
            loud = 0
            while not self.stopped.is_set():
                block, _ = ent.read(n)
                mono = block[:, 0].copy()
                power = float(np.sqrt(np.mean(mono * mono)))
                if self.paused.is_set():
                    # White is speaking: its own voice isn't transcribed, but we watch for
                    # the user talking over it (high and sustained energy).
                    loud = loud + 1 if power > THRESHOLD_INTERRUPTION else 0
                    if loud >= BLOCKS_INTERRUPTION and not self.mute:
                        loud = 0
                        self.paused.clear()
                        self.cutter = Cutter(self.cutter.threshold)
                        if self.to_interrupt:
                            self.to_interrupt()
                    else:
                        self.cutter = Cutter(self.cutter.threshold)
                        notified = False
                        continue
                else:
                    loud = 0
                phrase = self.cutter.meter(power, mono)
                if self.cutter.speaking() and not notified:
                    notified = True
                    self.to_kick_off()
                if phrase is not None:
                    notified = False
                    threading.Thread(target=self._transcribe, args=(np.concatenate(phrase),), daemon=True).start()

    def _transcribe(self, audio) -> None:
        start = time.time()
        segments, _ = self.whisper.transcribe(
            audio, language=self.language, beam_size=1, vad_filter=False, condition_on_previous_text=False,
            initial_prompt=self.hint)
        text = " ".join(s.text.strip() for s in segments).strip()
        if text:
            self.to_hear(text, round(time.time() - start, 2))
