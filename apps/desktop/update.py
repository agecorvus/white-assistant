"""The app updates itself from your own White server.

It asks for the same zip as "Install on your PC" (with the token), compares it file by file with
what is installed and, if something changed, replaces it. The previous version stays in
`app.prior` so you can go back. If the new code doesn't compile, or the zip has odd paths,
nothing is touched. Turn it off with `update = no` in desktop.ini.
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
EACH_S = 1800          # check again every half hour


def _relevant(path: PurePosixPath) -> bool:
    """The same as install.ps1 copies: the root .py files, web/ and requirements.txt."""
    if path.is_absolute() or ".." in path.parts or "\\" in str(path) or ":" in str(path):
        return False
    if len(path.parts) == 1:
        return path.suffix == ".py" or path.name == "requirements.txt"
    return path.parts[0] == "web"


def changes(data: bytes, app: Path) -> dict[str, bytes]:
    """Files of the zip that are missing or different in `app`."""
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
    """Checks that everything compiles, backs up what there is and writes the new files."""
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
    request = urllib.request.Request(url.rstrip("/") + f"/api/downloads/{name}.zip",
                                 headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(request, timeout=15) as r:
        return r.read()


AGENT = Path("C:/WhiteAgent/windows_agent.py")   # the Windows agent, if installed


def update_agent(url: str, token: str, target: Path = AGENT) -> bool:
    """Writes the agent's new version; it sees the change and restarts itself."""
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
        print(f"I couldn't update the agent: {type(e).__name__}", flush=True)
        return False
    print("Agent updated", flush=True)
    return True


def update(url: str, token: str, app: Path) -> bool:
    """True if something changed (restart needed). Without network, or on failure: False."""
    if any((p / ".git").exists() for p in (app, *app.parents)):
        return False                                    # it is running from the repository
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
    except Exception as e:  # it never stops the app from starting
        print(f"I couldn't update myself: {type(e).__name__}", flush=True)
        return False
    print(f"App updated: {', '.join(sorted(new_items))}", flush=True)
    return True
