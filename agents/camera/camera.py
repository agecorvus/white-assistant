"""Servicio de la cámara USB del servidor. Solo lo usa el cerebro, por la red interna de Docker.

Arranca apagada. Encendida, `v4l2-ctl` le pide MJPEG a la cámara y aquí solo se guarda el
**último** fotograma, en memoria: nada se graba ni se escribe en disco. Si nadie pide imagen
durante APAGAR_TRAS segundos, se apaga sola.

    POST /encender · POST /apagar · GET /estado · GET /foto.jpg     (todo con el token)
"""

from __future__ import annotations

import hmac
import json
import os
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TURN_OFF_AFTER = 300
MAX_PENDING = 4 * 1024 * 1024


def cut_jpeg(pending: bytearray) -> list[bytes]:
    """Saca los JPEG completos (FFD8…FFD9) y deja en `pendiente` lo que aún no está entero."""
    photos = []
    while True:
        ini = pending.find(b"\xff\xd8")
        if ini < 0:
            del pending[:-1]   # puede quedar medio marcador
            return photos
        end = pending.find(b"\xff\xd9", ini + 2)
        if end < 0:
            del pending[:ini]
            if len(pending) > MAX_PENDING:
                pending.clear()
            return photos
        photos.append(bytes(pending[ini:end + 2]))
        del pending[:end + 2]


def command_capture(device: str, width: int, height: int) -> list[str]:
    return ["v4l2-ctl", "-d", device, f"--set-fmt-video=width={width},height={height},pixelformat=MJPG",
            "--stream-mmap", "--stream-to=-"]


class Camera:
    def __init__(self, command: list[str], clock=time.monotonic):
        self.command = command
        self.clock = clock
        self.process: subprocess.Popen | None = None
        self.photo: bytes | None = None
        self.requested = 0.0
        self.lock = threading.Lock()

    def lit(self) -> bool:
        return self.process is not None and self.process.poll() is None

    def turn_on(self) -> None:
        with self.lock:
            if self.lit():
                self.requested = self.clock()
                return
            self.photo = None
            self.requested = self.clock()
            self.process = subprocess.Popen(self.command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            threading.Thread(target=self._read, args=(self.process,), daemon=True).start()

    def turn_off(self) -> None:
        with self.lock:
            process, self.process, self.photo = self.process, None, None
        if process:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()

    def _read(self, process: subprocess.Popen) -> None:
        pending = bytearray()
        while True:
            chunk = process.stdout.read1(65536)
            if not chunk:
                return
            pending += chunk
            photos = cut_jpeg(pending)
            if photos and process is self.process:
                self.photo = photos[-1]

    def last(self) -> bytes | None:
        self.requested = self.clock()
        return self.photo if self.lit() else None

    def watch(self) -> None:
        """Apaga la cámara si nadie la mira."""
        if self.process and self.clock() - self.requested > TURN_OFF_AFTER:
            self.turn_off()


def server(camera: Camera, token: str, address=("0.0.0.0", 8600)) -> ThreadingHTTPServer:
    class Request(BaseHTTPRequestHandler):
        def _reply(self, code: int, body: bytes, kind: str = "application/json") -> None:
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _status(self) -> None:
            self._reply(200, json.dumps({"lit": camera.lit()}).encode())

        def _authorized(self) -> bool:
            received = self.headers.get("Authorization", "").removeprefix("Bearer ")
            if hmac.compare_digest(received.encode(), token.encode()):
                return True
            self._reply(401, b"{}")
            return False

        def do_GET(self):
            if not self._authorized():
                return
            if self.path == "/status":
                return self._status()
            if self.path == "/photo.jpg":
                photo = camera.last()
                if photo is None:
                    return self._reply(503, b"{}")
                return self._reply(200, photo, "image/jpeg")
            self._reply(404, b"{}")

        def do_POST(self):
            if not self._authorized():
                return
            if self.path == "/turn_on":
                try:
                    camera.turn_on()
                except OSError:
                    return self._reply(503, b"{}")
                return self._status()
            if self.path == "/turn_off":
                camera.turn_off()
                return self._status()
            self._reply(404, b"{}")

        def log_message(self, *args):   # sin registro: se pide una foto muchas veces por segundo
            pass

    return ThreadingHTTPServer(address, Request)


def main() -> int:
    token = os.environ.get("WHITE_TOKEN", "")
    if not token:
        print("Falta WHITE_TOKEN", file=sys.stderr)
        return 2
    camera = Camera(command_capture(os.environ.get("CAMERA_DEVICE", "/dev/video0"),
                                  int(os.environ.get("CAMERA_WIDTH", "640")),
                                  int(os.environ.get("CAMERA_HEIGHT", "480"))))
    s = server(camera, token)

    def watch():
        while True:
            time.sleep(10)
            camera.watch()

    threading.Thread(target=watch, daemon=True).start()
    print("Cámara lista (apagada)", flush=True)
    s.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
