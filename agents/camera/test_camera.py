"""Pruebas del servicio de cámara con una «cámara» de mentira (biblioteca estándar)."""

import sys
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import camera  # noqa: E402

PHOTO = b"\xff\xd8hola\xff\xd9"
FAKE = [sys.executable, "-c",
         "import sys,time\nwhile True:\n sys.stdout.buffer.write(b'\\xff\\xd8hola\\xff\\xd9');"
         "sys.stdout.flush();time.sleep(0.02)"]


class Tests(unittest.TestCase):
    def test_short_jpeg_split_parts(self):
        pending = bytearray(b"junk" + PHOTO + PHOTO[:4])
        self.assertEqual(camera.cut_jpeg(pending), [PHOTO])
        pending += PHOTO[4:]
        self.assertEqual(camera.cut_jpeg(pending), [PHOTO])

    def test_http_with_token_and_off_state_automatic(self):
        now = [0.0]
        c = camera.Camera(FAKE, clock=lambda: now[0])
        s = camera.server(c, "secret", ("127.0.0.1", 0))
        threading.Thread(target=s.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{s.server_address[1]}"

        def ask(path, method="GET", token="secret"):
            p = urllib.request.Request(url + path, method=method, headers={"Authorization": "Bearer " + token})
            with urllib.request.urlopen(p, timeout=5) as r:
                return r.read()

        try:
            with self.assertRaises(urllib.error.HTTPError) as e:
                ask("/turn_on", "POST", "other")
            self.assertEqual(e.exception.code, 401)
            self.assertFalse(c.lit())
            with self.assertRaises(urllib.error.HTTPError) as e:   # apagada: no hay imagen
                ask("/photo.jpg")
            self.assertEqual(e.exception.code, 503)
            ask("/turn_on", "POST")
            for _ in range(200):
                if c.photo:
                    break
                time.sleep(0.02)
            self.assertEqual(ask("/photo.jpg"), PHOTO)
            now[0] = camera.TURN_OFF_AFTER + 1
            c.watch()
            self.assertFalse(c.lit())
        finally:
            c.turn_off()
            s.shutdown()
            s.server_close()


if __name__ == "__main__":
    unittest.main()
