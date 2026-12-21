"""PNG writing and change detection, without dependencies."""

from __future__ import annotations

import hashlib
import struct
import zlib


def png(width: int, height: int, rgb: bytes) -> bytes:
    """RGB (3 bytes per pixel, rows from top to bottom) -> PNG."""
    row = width * 3
    raw = b"".join(b"\x00" + rgb[y * row:(y + 1) * row] for y in range(height))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 3)) + chunk(b"IEND", b""))


def bgra_to_rgb(bgra: bytes) -> bytes:
    rgb = bytearray(len(bgra) // 4 * 3)
    rgb[0::3], rgb[1::3], rgb[2::3] = bgra[2::4], bgra[1::4], bgra[0::4]
    return bytes(rgb)


def fingerprint(rgb: bytes) -> bytes:
    """Cheap sample of the image to know whether it changed (1 of every 97 bytes)."""
    return hashlib.blake2b(rgb[::97], digest_size=16).digest()
