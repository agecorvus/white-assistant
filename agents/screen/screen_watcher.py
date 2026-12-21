#!/usr/bin/env python3
"""Vigía de pantalla de White (Laboratorio §11): White mira la ventana activa del PC.

- Captura SOLO la ventana activa, cada INTERVALO segundos y solo si ha cambiado, y la manda
  al cerebro por la LAN (con el token propio del equipo). Nada se guarda en el PC.
- Indicador SIEMPRE visible arriba a la derecha mientras mira (clic = dejar de mirar).
- Ctrl+Alt+P (Windows) deja de mirar al momento. Por voz: «deja de mirar mi pantalla».
- Se pausa solo con gestores de contraseñas, banca, inicios de sesión y pantalla bloqueada:
  ni siquiera captura. Si no puede saber qué ventana es (algunos Wayland), no captura.
- Volver a mirar solo desde White («mira mi pantalla» o el panel): el PC puede parar, no encender.

Windows: Python 3 de python.org, sin nada más (ctypes + tkinter).
Fedora: python3-tkinter y una de estas: spectacle (KDE), gnome-screenshot, grim, o import
(ImageMagick, X11); para saber la ventana, xdotool (X11) o kdotool (KDE Wayland).

Uso: python vigia_pantalla.py --config vigia.env      (ver vigia.env.example)
     python vigia_pantalla.py --config vigia.env --probar   (una captura, sin enviar, dice qué haría)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import queue
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import zlib

WINDOWS = platform.system() == "Windows"

# La misma lista que brain/white/pantalla.py (PRIVADAS): si el título o el proceso lo lleva, no se captura.
PRIVATE = (
    "bitwarden", "vaultwarden", "keepass", "keepassxc", "1password", "lastpass", "dashlane", "proton pass",
    "nordpass", "enpass", "roboform", "keeper", "gestor de contrasenas", "password manager", "credential manager",
    "administrador de credenciales",
    "password", "password", "passwd", "iniciar sesion", "inicio de sesion", "sign in", "log in", "login",
    "autenticacion", "2fa", "codigo de verificacion", "pin de", "seguridad de windows", "windows security",
    "user account control", "control de cuentas",
    "banco", "bank", "banking", "santander", "bbva", "caixabank", "sabadell", "bankinter", "unicaja", "kutxabank",
    "abanca", "ibercaja", "openbank", "ing direct", "evo banco", "revolut", "n26", "paypal", "bizum", "wise.com",
    "card", "pago seguro", "checkout", "stripe", "coinbase", "binance", "kraken", "metamask", "ledger",
    "agencia tributaria", "cl@ve", "hacienda",
)


def flat(text: str) -> str:
    t = (text or "").lower()
    for a, b in (("á", "a"), ("é", "e"), ("í", "i"), ("ó", "o"), ("ú", "u"), ("ü", "u"), ("ñ", "n")):
        t = t.replace(a, b)
    return t


def is_private(title: str, process: str = "") -> bool:
    t = flat(f"{title} {process}")
    return any(p in t for p in PRIVATE)


def read_config(path: str) -> dict:
    cfg = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, _, value = line.partition("=")
                cfg[key.strip()] = value.strip().strip('"').strip("'")
    return cfg


# ---------- PNG sin dependencias ----------

def png(width: int, height: int, rgb: bytes) -> bytes:
    """RGB (3 bytes por píxel, filas de arriba abajo) → PNG."""
    row = width * 3
    raw = b"".join(b"\x00" + rgb[y * row:(y + 1) * row] for y in range(height))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 3)) + chunk(b"IEND", b""))


def bgra_a_rgb(bgra: bytes) -> bytes:
    rgb = bytearray(len(bgra) // 4 * 3)
    rgb[0::3], rgb[1::3], rgb[2::3] = bgra[2::4], bgra[1::4], bgra[0::4]
    return bytes(rgb)


# ---------- ventana activa y captura ----------

class Window:
    """Qué hay delante: título, proceso y (en Windows) el rectángulo."""

    def __init__(self, title=None, process="", rect=None, locked=False):
        self.title, self.process, self.rect, self.locked = title, process, rect, locked


if WINDOWS:
    import ctypes
    from ctypes import wintypes

    user32, gdi32, kernel32 = ctypes.windll.user32, ctypes.windll.gdi32, ctypes.windll.kernel32
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)   # coordenadas reales con escalado
    except Exception:
        user32.SetProcessDPIAware()

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                    ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                    ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                    ("biAndPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
                    ("biClrImportant", wintypes.DWORD)]

    def window_enabled() -> Window:
        # Escritorio bloqueado (Win+L o UAC): no hay escritorio de entrada al que mirar.
        desktop = user32.OpenInputDesktop(0, False, 0x0100)
        if not desktop:
            return Window(locked=True)
        user32.CloseDesktop(desktop)
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return Window(locked=True)
        n = user32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(hwnd, buf, n + 1)
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        process = ""
        h = kernel32.OpenProcess(0x1000, False, pid.value)      # PROCESS_QUERY_LIMITED_INFORMATION
        if h:
            path = ctypes.create_unicode_buffer(520)
            tam = wintypes.DWORD(520)
            if kernel32.QueryFullProcessImageNameW(h, 0, path, ctypes.byref(tam)):
                process = os.path.basename(path.value)
            kernel32.CloseHandle(h)
        r = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        return Window(buf.value, process, (r.left, r.top, r.right, r.bottom))

    def grab(v: Window) -> tuple[int, int, bytes] | None:
        x0, y0 = user32.GetSystemMetrics(76), user32.GetSystemMetrics(77)        # pantalla virtual (2 monitores)
        x1, y1 = x0 + user32.GetSystemMetrics(78), y0 + user32.GetSystemMetrics(79)
        l, t, r, b = v.rect
        l, t, r, b = max(l, x0), max(t, y0), min(r, x1), min(b, y1)
        w, h = r - l, b - t
        if w < 50 or h < 50:
            return None
        dc = user32.GetDC(0)
        mem = gdi32.CreateCompatibleDC(dc)
        bmp = gdi32.CreateCompatibleBitmap(dc, w, h)
        old = gdi32.SelectObject(mem, bmp)
        try:
            gdi32.BitBlt(mem, 0, 0, w, h, dc, l, t, 0x00CC0020)               # SRCCOPY
            cab = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
            buf = ctypes.create_string_buffer(w * h * 4)
            gdi32.GetDIBits(mem, bmp, 0, h, buf, ctypes.byref(cab), 0)
            return w, h, bgra_a_rgb(buf.raw)
        finally:
            gdi32.SelectObject(mem, old)
            gdi32.DeleteObject(bmp)
            gdi32.DeleteDC(mem)
            user32.ReleaseDC(0, dc)

    def listen_to_shortcut(alpulsar) -> None:
        """Ctrl+Alt+P global (RegisterHotKey va ligado al hilo que lo registra)."""
        def loop():
            if not user32.RegisterHotKey(None, 1, 0x0002 | 0x0001 | 0x4000, ord("P")):   # CTRL|ALT|NOREPEAT
                print("aviso: Ctrl+Alt+P ya lo usa otro programa; queda el clic en el indicador", file=sys.stderr)
                return
            msg = wintypes.MSG()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
                if msg.message == 0x0312:      # WM_HOTKEY
                    alpulsar()
        threading.Thread(target=loop, daemon=True).start()

else:
    def _command(*args) -> str:
        try:
            return subprocess.run(args, capture_output=True, text=True, timeout=3, check=False).stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            return ""

    def window_enabled() -> Window:
        if shutil.which("xdotool") and os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
            title = _command("xdotool", "getactivewindow", "getwindowname")
            pid = _command("xdotool", "getactivewindow", "getwindowpid")
        elif shutil.which("kdotool"):
            title = _command("kdotool", "getactivewindow", "getwindowname")
            pid = _command("kdotool", "getactivewindow", "getwindowpid")
        else:
            return Window(title=None)          # no se sabe qué hay delante: no se mira
        process = ""
        if pid.isdigit():
            try:
                with open(f"/proc/{pid}/comm") as f:
                    process = f.read().strip()
            except OSError:
                pass
        return Window(title, process)

    def grab(v: Window) -> tuple[int, int, bytes] | None:
        """En Linux se devuelve el PNG ya hecho por la herramienta del escritorio (ancho y alto 0)."""
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "c.png")
            for command in (["spectacle", "-b", "-n", "-a", "-o", path], ["gnome-screenshot", "-w", "-f", path],
                          ["grim", path], ["import", "-window", _command("xdotool", "getactivewindow") or "root", path]):
                if shutil.which(command[0]):
                    subprocess.run(command, capture_output=True, timeout=10, check=False)
                    if os.path.exists(path):
                        with open(path, "rb") as f:
                            return 0, 0, f.read()      # el fichero temporal se borra al salir
        return None

    def listen_to_shortcut(alpulsar) -> None:
        pass  # En Linux: atajo del escritorio que ejecute «vigia_pantalla.py --config … --parar»


def fingerprint(rgb: bytes) -> bytes:
    """Muestra barata de la imagen para saber si ha cambiado (1 de cada 97 bytes)."""
    return hashlib.blake2b(rgb[::97], digest_size=16).digest()


# ---------- cerebro ----------

class Brain:
    def __init__(self, url: str, token: str):
        self.url, self.token = url.rstrip("/"), token

    def _ask(self, path: str, data: bytes | None = None, kind="application/json", extra=None) -> dict:
        cab = {"Authorization": f"Bearer {self.token}", "Content-Type": kind, **(extra or {})}
        req = urllib.request.Request(self.url + path, data=data if data is not None else b"{}", headers=cab,
                                     method="POST")
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read() or b"{}")

    def heartbeat(self, pause="") -> dict:
        return self._ask("/api/screen/heartbeat", json.dumps({"pause": pause}).encode())

    def capture(self, image: bytes, app: str) -> dict:
        return self._ask("/api/screen/capture", image, "image/png", {"X-App": app.encode("ascii", "ignore").decode()})

    def stop(self) -> dict:
        return self._ask("/api/screen/stop")


# ---------- bucle ----------

class Watcher:
    def __init__(self, cfg: dict):
        self.brain = Brain(cfg.get("WHITE_URL", "http://192.168.1.10:8700"), cfg.get("AGENT_TOKEN", ""))
        self.interval = max(2.0, float(cfg.get("INTERVAL", "3")))
        self.status = queue.Queue()     # (texto, color, aviso) para el indicador
        self.looking = None
        self._last = b""
        self._stop_ya = threading.Event()
        self._stopped_in = 0.0            # tras parar aquí, no se hace caso a un «mirando» viejo del cerebro

    def stop(self) -> None:
        """Atajo o clic: deja de mirar en el acto, aunque el cerebro tarde en contestar."""
        self.looking = False
        self._stopped_in = time.time()
        self._stop_ya.set()
        self.status.put(("○ White no mira", "#8a949e", ""))
        threading.Thread(target=self._stop_remote, daemon=True).start()

    def _stop_remote(self):
        try:
            self.brain.stop()
        except (OSError, urllib.error.URLError) as e:
            print(f"no he podido avisar al cerebro: {e}", file=sys.stderr)

    def step(self) -> None:
        v = window_enabled()
        pause = ("locked" if v.locked else
                 "private" if v.title is None or is_private(v.title, v.process) else "")
        if pause or not self.looking:
            r = self.brain.heartbeat(pause)
            self.looking = r.get("looking", False) and time.time() - self._stopped_in > 10
            if not self.looking:
                self.status.put(("○ White no mira", "#8a949e", ""))
            elif v.title is None and not v.locked:
                self.status.put(("❚❚ no sé qué ventana es", "#ffb84d", ""))
            else:
                self.status.put(("❚❚ privado: no miro", "#ffb84d", ""))
            self._last = b""
            return
        cap = grab(v)
        if not cap:
            self.brain.heartbeat()
            return
        w, h, data = cap
        signature = fingerprint(data)
        if signature == self._last:
            self.brain.heartbeat()
            self.status.put(("● White mira", "#00e5ff", None))
            return
        self._last = signature
        image = png(w, h, data) if w else data
        del data
        if self._stop_ya.is_set():       # se pulsó el atajo mientras capturaba: no se manda
            return
        r = self.brain.capture(image, v.process)
        self.looking = r.get("looking", False)
        alert = ""
        if r.get("new_items"):
            a = r["new_items"][0]
            alert = ("⚠ " if a["kind"] == "safety" else "✖ ") + a["advice"]
        self.status.put(("● White mira" if self.looking else "○ White no mira",
                         "#00e5ff" if self.looking else "#8a949e", alert or None))

    def loop(self) -> None:
        while True:
            self._stop_ya.clear()
            try:
                self.step()
            except (OSError, urllib.error.URLError, ValueError) as e:
                self.status.put(("⚠ sin conexión con White", "#ff6b6b", None))
                print(f"error: {e}", file=sys.stderr)
            time.sleep(self.interval if self.looking else 5)


def indicator(watcher: Watcher) -> None:
    """Ventanita siempre encima, arriba a la derecha. Clic = dejar de mirar."""
    import tkinter as tk
    root = tk.Tk()
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    try:
        root.attributes("-alpha", 0.9)
    except tk.TclError:
        pass
    root.configure(bg="#0b1420")
    stamp = tk.Label(root, text="… conectando", fg="#8a949e", bg="#0b1420", font=("Segoe UI", 10, "bold"),
                     padx=10, pady=4, cursor="hand2")
    stamp.pack(anchor="e")
    alert = tk.Label(root, text="", fg="#ffffff", bg="#3a1d1d", font=("Segoe UI", 10), wraplength=360,
                     justify="left", padx=10, pady=6)
    stamp.bind("<Button-1>", lambda e: watcher.stop())
    hide = {"id": None}

    def place():
        root.update_idletasks()
        root.geometry(f"+{root.winfo_screenwidth() - root.winfo_reqwidth() - 12}+8")

    def look_queue():
        try:
            while True:
                text, color, new = watcher.status.get_nowait()
                stamp.config(text=text + "   (clic o Ctrl+Alt+P: parar)" if "looks" in text and "no" not in text
                             else text, fg=color)
                if new:
                    alert.config(text=new)
                    alert.pack(anchor="e", fill="x")
                    if hide["id"]:
                        root.after_cancel(hide["id"])
                    hide["id"] = root.after(15000, alert.pack_forget)
                place()
        except queue.Empty:
            pass
        root.attributes("-topmost", True)
        root.after(400, look_queue)

    place()
    look_queue()
    root.mainloop()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--config", required=True)
    ap.add_argument("--try_out", action="store_true", help="dice qué haría ahora, sin enviar nada")
    ap.add_argument("--stop", action="store_true", help="dice a White que deje de mirar (para un atajo de Linux)")
    a = ap.parse_args()
    cfg = read_config(a.config)
    watcher = Watcher(cfg)
    if a.stop:
        print(watcher.brain.stop())
        return 0
    if a.try_out:
        v = window_enabled()
        print(f"Ventana: {v.title!r} ({v.process}) bloqueada={v.locked}")
        if v.locked or v.title is None or is_private(v.title or "", v.process):
            print("→ no capturaría (privada, bloqueada o desconocida)")
        else:
            cap = grab(v)
            print("→ capturaría" + (f" {cap[0]}×{cap[1]}" if cap and cap[0] else "") if cap else "→ no puedo capturar")
        return 0
    if not cfg.get("AGENT_TOKEN"):
        print("Falta AGENTE_TOKEN (el token PROPIO del PC: panel → Red y agentes → Token)", file=sys.stderr)
        return 2
    listen_to_shortcut(watcher.stop)
    threading.Thread(target=watcher.loop, daemon=True).start()
    indicator(watcher)
    return 0


if __name__ == "__main__":
    sys.exit(main())
