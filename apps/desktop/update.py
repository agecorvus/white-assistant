"""La app se actualiza sola desde el propio White (el TrueNAS).

Pide el mismo zip que «Instalar en el PC» (con el token), compara fichero a fichero con lo instalado
y, si algo cambia, lo sustituye. Lo anterior queda en «app.anterior» para poder volver atrás.
Si el código nuevo no compila, o el zip trae rutas raras, no se toca nada.
Se apaga con `actualizar = no` en escritorio.ini.
"""

from __future__ import annotations

import io
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

PREFIX = "white-desktop/"
EACH_S = 1800          # se vuelve a mirar cada media hora


def _relevant(path: PurePosixPath) -> bool:
    """Lo mismo que copia instalar.ps1: los .py de la raíz, web/ y requirements.txt."""
    if path.is_absolute() or ".." in path.parts or "\\" in str(path) or ":" in str(path):
        return False
    if len(path.parts) == 1:
        return path.suffix == ".py" or path.name == "requirements.txt"
    return path.parts[0] == "web"


def changes(data: bytes, app: Path) -> dict[str, bytes]:
    """Ficheros del zip que faltan o son distintos en `app`."""
    new_items = {}
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for name in z.namelist():
            if not name.startswith(PREFIX) or name.endswith("/"):
                continue
            path = PurePosixPath(name[len(PREFIX):])
            if not _relevant(path):
                continue
            content = z.read(name)
            target = app / Path(*path.parts)
            if not target.is_file() or target.read_bytes() != content:
                new_items[str(path)] = content
    return new_items


def apply(new_items: dict[str, bytes], app: Path) -> None:
    """Comprueba que todo compila, guarda copia de lo actual y escribe lo nuevo."""
    for path, content in new_items.items():
        if path.endswith(".py"):
            compile(content, path, "exec")
    backup = app.with_name(app.name + ".prior")
    shutil.rmtree(backup, ignore_errors=True)
    shutil.copytree(app, backup, ignore=shutil.ignore_patterns("__pycache__"))
    for path, content in new_items.items():
        target = app / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)


def download(url: str, token: str, name: str = "desktop") -> bytes:
    pet = urllib.request.Request(url.rstrip("/") + f"/api/downloads/{name}.zip",
                                 headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(pet, timeout=15) as r:
        return r.read()


AGENT = Path("C:/WhiteAgent/windows_agent.py")   # el agente de Windows, si está instalado


def update_agent(url: str, token: str, target: Path = AGENT) -> bool:
    """Deja la versión nueva del agente; él mismo ve que ha cambiado y se vuelve a arrancar."""
    if not target.is_file():
        return False
    try:
        with zipfile.ZipFile(io.BytesIO(download(url, token, "windows_agent"))) as z:
            new = z.read("white-windows_agent/windows_agent.py")
        if target.read_bytes() == new:
            return False
        compile(new, target.name, "exec")
        shutil.copy2(target, target.with_name(target.name + ".prior"))
        target.write_bytes(new)
    except Exception as e:
        print(f"No he podido actualizar el agente: {type(e).__name__}", flush=True)
        return False
    print("Agente actualizado", flush=True)
    return True


def update(url: str, token: str, app: Path) -> bool:
    """True si ha cambiado algo (hay que volver a arrancar). Sin red o con fallo: False."""
    if any((p / ".git").exists() for p in (app, *app.parents)):
        return False                                    # se está usando desde el repositorio
    update_agent(url, token)
    try:
        new_items = changes(download(url, token), app)
        if not new_items:
            return False
        apply(new_items, app)
        if "requirements.txt" in new_items:
            subprocess.run([sys.executable, "-m", "pip", "install", "--quiet", "-r",
                            str(app / "requirements.txt")], timeout=600, check=False,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception as e:  # nunca impide que la app arranque
        print(f"No me he podido actualizar: {type(e).__name__}", flush=True)
        return False
    print(f"App actualizada: {', '.join(sorted(new_items))}", flush=True)
    return True
