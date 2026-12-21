"""Signature of the agents' requests.

Each request carries the time (X-Stamp, Unix seconds) and an HMAC-SHA256 signature
(X-Signature) of "mark \\n METHOD route \\n body". The key is the SHA-256
fingerprint of the agent token. A stolen request cannot be replayed after the
window has passed, nor reused as is within it.

The agent has its own copy of the signing function (standard library only).
"""

from __future__ import annotations

import hashlib
import hmac
import time

WINDOW_S = 60


def fingerprint_key(token: str) -> bytes:
    return hashlib.sha256(token.encode()).hexdigest().encode()


def sign(token: str, stamp: str, method: str, path: str, body: bytes) -> str:
    message = f"{stamp}\n{method.upper()} {path}\n".encode() + (body or b"")
    return hmac.new(fingerprint_key(token), message, hashlib.sha256).hexdigest()


class Verifier:
    """Checks signature and window, and remembers the signatures seen to stop replays."""

    def __init__(self, clock=time.time):
        self.clock = clock
        self._views: dict[str, float] = {}

    def check(self, token: str, stamp: str, signature: str, method: str, path: str, body: bytes) -> str | None:
        """None if everything is fine; otherwise, the reason for the rejection."""
        try:
            t = float(stamp)
        except (TypeError, ValueError):
            return "invalid timestamp"
        now = self.clock()
        if abs(now - t) > WINDOW_S:
            return "request outside the 60 s window"
        expected = sign(token, stamp, method, path, body)
        if not hmac.compare_digest(expected, signature or ""):
            return "invalid signature"
        self._views = {f: c for f, c in self._views.items() if now - c <= WINDOW_S * 2}
        if signature in self._views:
            return "repeated request"
        self._views[signature] = now
        return None
