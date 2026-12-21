"""Service for the server's USB camera. Only the brain uses it, over Docker's internal network.

It starts switched off. When on, `v4l2-ctl` asks the camera for MJPEG and only the **latest** frame
is kept, in memory: nothing is recorded or written to disk. If nobody asks for an image for
TURN_OFF_AFTER seconds, it switches itself off.

    POST /turn_on · POST /turn_off · GET /status · GET /photo.jpg     (all with the token)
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
    """Takes out the complete JPEGs (FFD8...FFD9) and leaves in `pending` what is not whole yet."""
    photos = []
    while True:
        ini = pending.find(b"\xff\xd8")
        if ini < 0:
            del pending[:-1]   # there may be half a marker left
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
        """Switches the camera off if nobody is watching."""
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

        def log_message(self, *args):   # no log: a photo is requested many times per second
            pass

    return ThreadingHTTPServer(address, Request)


def main() -> int:
    token = os.environ.get("WHITE_TOKEN", "")
    if not token:
        print("WHITE_TOKEN is missing", file=sys.stderr)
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
    print("Camera ready (off)", flush=True)
    s.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
