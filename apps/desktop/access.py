"""Entrar al cerebro desde fuera de casa por Cloudflare Access (con la llave de seguridad).

Decidido por el usuario (2026-12-06): fuera de casa se entra al 8700 por el túnel de
Cloudflare con Access, y Access exige **tocar la Security Key**. Cómo encaja aquí:

1. `cloudflared access login <url_fuera>` abre el navegador en la página de Access; el
   usuario entra y toca la llave (WebAuthn). cloudflared guarda un JWT de corta duración.
2. `cloudflared access token -app=<url_fuera>` devuelve ese JWT, y el proxy local lo manda en
   la cabecera `cf-access-token` en cada petición. El token de White sigue yendo aparte.

Falta configurarlo en Cloudflare (aplicación de Access para el 8700 con la llave como
único método): se hace con el usuario, con sus claves. Hasta entonces, `url_fuera` vacío.
"""

from __future__ import annotations

import shutil
import subprocess
import urllib.request
from pathlib import Path


def cloudflared(joined_a: Path | None = None) -> str | None:
    """Ruta de cloudflared: la del USB si va dentro, si no la del sistema."""
    if joined_a:
        for name in ("cloudflared.exe", "cloudflared"):
            p = joined_a / name
            if p.is_file():
                return str(p)
    return shutil.which("cloudflared")


def answers(url: str, wait: float = 3) -> bool:
    """¿Contesta el cerebro en esa dirección? (/salud no necesita token)."""
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/health", timeout=wait) as r:
            return r.status == 200
    except Exception:
        return False


def token_access(url: str, exe: str, enter: bool = True) -> str:
    """JWT de Access para `url` ("" si no hay). Con `entrar`, abre el inicio de sesión si hace falta."""
    def ask() -> str:
        r = subprocess.run([exe, "access", "token", f"-app={url}"], capture_output=True, text=True, timeout=30)
        t = (r.stdout or "").strip()
        return t if r.returncode == 0 and t.count(".") == 2 else ""
    t = ask()
    if not t and enter:
        print("Abriendo Cloudflare Access en el navegador: entra y toca tu llave de seguridad…")
        subprocess.run([exe, "access", "login", url], timeout=300)
        t = ask()
    return t
