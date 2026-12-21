#!/usr/bin/env python3
"""Programa mínimo de White apagado: solo reconoce la frase de encendido.

Con White apagado no queda voz, vigilancia ni IA: solo este programa, que oye
el micrófono y espera una cosa, la palabra de activación: «White» (respaldo
mientras no haya modelo: «enciéndete» / «White, enciéndete»). Al oírla pide al cerebro `POST /api/white/estado
{"estado": "encendido"}` con el token y vuelve a dormir.

Detector (el que haya, de más a menos real):
  - openWakeWord (si está instalado y hay modelo en ESCUCHA_MODELO): audio real.
  - SIMULACIÓN (por defecto): lee líneas de texto (stdin o --texto) y busca la
    frase. Es el modo en el que arranca todo comportamiento autónomo nuevo.
  - --ya: pulsador; enciende una vez y sale (por si aún no hay modelo entrenado).

Solo biblioteca estándar (openWakeWord es opcional). Nunca guarda audio.
Configuración en un .env propio (--config), nunca en el repositorio.
"""

import argparse
import json
import os
import re
import sys
import time
import unicodedata
import urllib.request

# Palabra de activación principal: «White» (en audio la detecta openWakeWord con
# el modelo «white»; en modo texto, la palabra suelta). Lo demás son respaldos
# mientras no exista ese modelo entrenado.
WORD = ("white", "oye white", "hey white", "hola white")
FALLBACK = ("enciendete", "white enciendete", "white enciendete", "despierta white")
PHRASES = WORD + FALLBACK


def normalize(t: str) -> str:
    t = unicodedata.normalize("NFD", t.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9 ]+", " ", t).strip()


def is_wake_phrase(text: str) -> bool:
    """True solo si el texto ES la frase de encendido (nada más, sin ruido)."""
    t = " ".join(normalize(text).split())
    return t in PHRASES


def read_config(path: str | None) -> dict:
    cfg = {"URL": "http://192.168.1.10:8700", "TOKEN": "", "MODEL": ""}
    if path and os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.strip().split("=", 1)
                cfg[k.replace("LISTEN_", "")] = v.strip().strip("'\"")
    return cfg


def turn_on(cfg: dict, simulation: bool = True) -> bool:
    """Pide el encendido. En simulación solo lo dice; no toca el cerebro."""
    if simulation:
        print("[simulación] encendería a White (POST /api/white/estado encendido)")
        return True
    req = urllib.request.Request(
        cfg["URL"].rstrip("/") + "/api/white/status",
        data=json.dumps({"status": "on"}).encode(),
        headers={"Authorization": f"Bearer {cfg['TOKEN']}", "Content-Type": "application/json"},
        method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status == 200
    except OSError as e:
        print(f"no pude encender a White: {e}", file=sys.stderr)
        return False


def listen_to_text(lines, cfg, simulation=True) -> int:
    """Modo texto: cuenta las veces que enciende. Cualquier otra cosa se ignora."""
    times = 0
    for line in lines:
        if is_wake_phrase(line) and turn_on(cfg, simulation):
            times += 1
    return times


def listen_to_audio(cfg, simulation=True):  # pragma: no cover  (necesita micrófono)
    try:
        import numpy as np
        import pyaudio
        from openwakeword.model import Model
    except ImportError:
        sys.exit("Falta openWakeWord/pyaudio; usa --texto o --ya mientras tanto.")
    if not cfg["MODEL"]:
        sys.exit("Falta ESCUCHA_MODELO (modelo openWakeWord de «White»); usa --texto o --ya.")
    model = Model(wakeword_models=[cfg["MODEL"]])
    p = pyaudio.PyAudio()
    flow = p.open(rate=16000, channels=1, format=pyaudio.paInt16, input=True, frames_per_buffer=1280)
    while True:
        chunk = np.frombuffer(flow.read(1280, exception_on_overflow=False), dtype=np.int16)
        if any(v > 0.6 for v in model.predict(chunk).values()):
            if turn_on(cfg, simulation):
                time.sleep(5)      # no repetir al instante


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--config")
    ap.add_argument("--real", action="store_true", help="enciende de verdad (por defecto, simulación)")
    ap.add_argument("--text", action="store_true", help="lee la frase de stdin en vez del micrófono")
    ap.add_argument("--ya", action="store_true", help="pulsador: enciende una vez y sale")
    a = ap.parse_args()
    cfg, sim = read_config(a.config), not a.real
    if a.ya:
        sys.exit(0 if turn_on(cfg, sim) else 1)
    if a.text:
        listen_to_text(sys.stdin, cfg, sim)
    else:
        listen_to_audio(cfg, sim)


if __name__ == "__main__":
    main()
