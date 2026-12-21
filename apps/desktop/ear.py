"""Oído de la app de escritorio: micrófono → frases → texto, todo en el PC (nada sale fuera).

- Micrófono con `sounddevice` a 16 kHz mono.
- Cortes por energía: empieza cuando la voz supera el umbral (con 300 ms de antes, para no
  comerse la primera sílaba) y acaba tras 0,8 s de silencio. Frases de 0,4 a 15 s.
- Texto con faster-whisper local (modelo `small`, int8, español, con «White» como pista).
- Mientras White habla solo vigila si Sam lo interrumpe (si no, se oiría a sí mismo).

Es opcional: sin `sounddevice` o `faster-whisper`, la app funciona escribiendo en la mini.
`Cortador` es puro (sin micrófono) para probarlo en el TrueNAS.
"""

from __future__ import annotations

import threading
import time
from collections import deque

FREQ = 16000
BLOCK = 0.03                 # 30 ms por bloque
PREVIOUS = int(0.3 / BLOCK)    # bloques que se guardan antes de empezar
SILENCE_END = int(0.8 / BLOCK)
MIN_PHRASE = int(0.4 / BLOCK)
MAX_PHRASE = int(15 / BLOCK)
# Interrupción (barge-in): voz fuerte y sostenida mientras White habla.
THRESHOLD_INTERRUPTION = 0.05
BLOCKS_INTERRUPTION = 10  # ~0,3 s


class Cutter:
    """Recibe la energía de cada bloque (y el bloque) y devuelve una frase entera cuando acaba."""

    def __init__(self, threshold: float = 0.012, silence_s: float = 0.8):
        self.silence_end = int(silence_s / BLOCK)  # silencio que da la frase por acabada
        self.threshold = threshold
        self.noise = threshold / 2       # se adapta al ruido de la habitación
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
    """Escucha en un hilo. `al_oir(texto)` se llama con cada frase; `al_empezar()` al detectar voz."""

    def __init__(self, to_hear, to_kick_off=None, model: str = "small", device=None, to_interrupt=None):
        import numpy as np  # noqa: F401  (se comprueba que está)
        import sounddevice  # noqa: F401
        from faster_whisper import WhisperModel
        self.to_hear = to_hear
        self.to_kick_off = to_kick_off or (lambda: None)
        self.device = device
        self.to_interrupt = to_interrupt
        self.mute = False  # micro silenciado por Sam: nunca interrumpe
        self.whisper = WhisperModel(model, device="cpu", compute_type="int8")
        self.paused = threading.Event()
        self.stopped = threading.Event()
        self.cutter = Cutter()

    def pause(self, yes: bool) -> None:
        if yes:
            self.paused.set()
        else:
            # Un respiro: que no pille el final de su propia voz.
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
                    # White habla: no se transcribe su propia voz, pero se vigila si
                    # Sam habla encima (energía alta y sostenida).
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
            audio, language="es", beam_size=1, vad_filter=False, condition_on_previous_text=False,
            initial_prompt="White, el asistente de casa. Oye White, abre el taller 3D.")
        text = " ".join(s.text.strip() for s in segments).strip()
        if text:
            self.to_hear(text, round(time.time() - start, 2))
