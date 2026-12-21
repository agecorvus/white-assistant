"""White portátil: todo en un USB, sin instalar nada en el ordenador donde se enchufa.

- El token del cerebro va **cifrado en el propio USB** (`datos/token.cifrado`) con la
  contraseña de White: scrypt (sal aleatoria, n=2^15) para sacar la clave y Fernet
  (AES-128-CBC + HMAC-SHA256) para cifrar. Sin la contraseña, el USB no sirve de nada.
- La contraseña se escribe al abrir White.bat y no se guarda en ningún sitio.
- La configuración y los datos de la WebView también se quedan en el USB (`datos/`).

Fuera de casa la dirección de la LAN no responde: entonces se usa `url_fuera` del
escritorio.ini (el Cloudflare Access del 8700, con la llave de seguridad; ver acceso.py).
"""

from __future__ import annotations

import base64
import getpass
import hashlib
import json
import os
import secrets
from pathlib import Path

N_SCRYPT = 2 ** 15


def root() -> Path | None:
    """Carpeta del USB (la pone White.bat en WHITE_USB), o None si no es la versión portátil."""
    r = os.environ.get("WHITE_USB", "").strip()
    return Path(r) if r else None


def file() -> Path:
    return (root() or Path(".")) / "data" / "token.encrypted"


def _key(password: str, sal: bytes, n: int) -> bytes:
    k = hashlib.scrypt(password.encode("utf-8"), salt=sal, n=n, r=8, p=1, maxmem=128 * 1024 * 1024, dklen=32)
    return base64.urlsafe_b64encode(k)


def encrypt(token: str, password: str, n: int = N_SCRYPT) -> dict:
    from cryptography.fernet import Fernet
    sal = secrets.token_bytes(16)
    data = Fernet(_key(password, sal, n)).encrypt(token.encode("utf-8"))
    return {"v": 1, "n": n, "sal": base64.b64encode(sal).decode(), "data": data.decode()}


def decrypt(strongbox: dict, password: str) -> str | None:
    """El token, o None si la contraseña no es la buena."""
    from cryptography.fernet import Fernet, InvalidToken
    try:
        sal = base64.b64decode(strongbox["sal"])
        return Fernet(_key(password, sal, int(strongbox.get("n", N_SCRYPT)))).decrypt(strongbox["data"].encode()).decode()
    except (InvalidToken, KeyError, ValueError):
        return None


def prepare_interactive() -> bool:
    """Primera vez: pide el token (se ve) y la contraseña de White (dos veces, sin verse)."""
    print("White portátil: primera vez en este USB.")
    print("Pega el token de White (Ajustes del panel) y pulsa Enter:")
    token = input("Token: ").strip()
    if len(token) < 16 or any(c.isspace() for c in token):
        print(f"Eso no parece el token ({len(token)} caracteres). No guardo nada.")
        return False
    while True:
        c1 = getpass.getpass("Contraseña de White (no se ve al escribir; mínimo 10): ")
        if len(c1) < 10:
            print("Demasiado corta.")
            continue
        if getpass.getpass("Repítela: ") != c1:
            print("No coinciden.")
            continue
        break
    f = file()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(encrypt(token, c1)), encoding="utf-8")
    print(f"Token guardado cifrado en {f}. Sin la contraseña no se puede leer.")
    return True


def open_interactive(attempts: int = 3) -> str:
    """Pide la contraseña y devuelve el token ("" si falla)."""
    strongbox = json.loads(file().read_text(encoding="utf-8"))
    for i in range(attempts):
        t = decrypt(strongbox, getpass.getpass("Contraseña de White: "))
        if t:
            return t
        print("No es esa." + (" Otra vez." if i < attempts - 1 else ""))
    return ""
