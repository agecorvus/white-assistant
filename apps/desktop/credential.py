"""El token de White en el almacén de credenciales del sistema (nunca en un fichero).

Windows: Administrador de credenciales. Fedora: Secret Service (GNOME Keyring / KWallet).
Se guarda una vez con `python white_escritorio.py --guardar-token` (se ve al pegarlo).
"""

from __future__ import annotations

import os

SERVICE = "White"
USER = "desktop"


def read() -> str:
    """El token, o "" si no hay. WHITE_TOKEN en el entorno manda (para probar)."""
    if os.environ.get("WHITE_TOKEN"):
        return os.environ["WHITE_TOKEN"].strip()
    try:
        import keyring
        return (keyring.get_password(SERVICE, USER) or "").strip()
    except Exception:
        return ""


def _clipboard() -> str:
    """Lo copiado (Ctrl+C) en el portapapeles, para no tener que pegar en una consola que no lo ve."""
    import platform
    import subprocess
    try:
        if platform.system() == "Windows":
            command = ["powershell", "-NoProfile", "-Command", "Get-Clipboard -Raw"]
        else:
            command = ["wl-paste", "-n"] if os.environ.get("WAYLAND_DISPLAY") else ["xclip", "-o", "-selection", "clipboard"]
        r = subprocess.run(command, capture_output=True, text=True, timeout=10)
        return (r.stdout or "").strip()
    except Exception:
        return ""


def save_interactive() -> bool:
    import keyring
    # Se ve al escribir (lo pidió el usuario: a ciegas no sabía si se había pegado).
    print("Pega el token (clic derecho o Ctrl+V) y pulsa Enter.")
    print("Si no pega nada, cópialo con Ctrl+C y pulsa Enter sin escribir: lo cojo del portapapeles.")
    token = input("Token: ").strip()
    if len(token) < 16:
        token = _clipboard()
        if len(token) >= 16:
            print(f"Cogido del portapapeles ({len(token)} caracteres).")
    if len(token) < 16 or any(c.isspace() for c in token):
        print(f"Eso no parece el token (he recibido {len(token)} caracteres; el de White tiene 64). No guardo nada.")
        print("Cópialo otra vez y vuelve a ejecutar instalar.bat.")
        return False
    keyring.set_password(SERVICE, USER, token)
    print("Token guardado en el almacén de credenciales del sistema.")
    return True


def delete() -> None:
    import keyring
    try:
        keyring.delete_password(SERVICE, USER)
    except Exception:
        pass
