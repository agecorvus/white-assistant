"""White on the desktop: an always-on-top orb, voice and one window per monitor.

    python white_desktop.py                start the app
    python white_desktop.py --save-token   keep the brain's token in the system credential store
    python white_desktop.py --try-out      check the setup without opening anything

This file only starts things up. The pieces: `app.py` (orders), `windows.py`, `workshops.py`,
`pc.py` (commands and programs), `ear.py` (microphone), `proxy.py` and `config.py`.
"""

from __future__ import annotations

import argparse
import os
import platform
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))  # the portable Python on the USB stick doesn't add it by itself

import access  # noqa: E402
import credential  # noqa: E402
import portable  # noqa: E402
import update  # noqa: E402
from app import App  # noqa: E402
from config import folder_config, read_config  # noqa: E402
from proxy import Proxy  # noqa: E402

__all__ = ["App", "folder_config", "read_config", "main"]


def try_out(cfg: dict, token: str) -> int:
    """Check the brain, the token, the window library and the microphone."""
    print(f"Brain: {cfg['url']}")
    print("Token:", "saved" if token else "MISSING (python white_desktop.py --save-token)")
    status, _, _ = Proxy(cfg["url"], token).brain("GET", "/api/status", wait=8)
    print("API with the token:", {200: "ok", 401: "wrong token", 403: "token not allowed",
                                  502: "can't reach it"}.get(status, status))
    try:
        import webview
        print("pywebview:", getattr(webview, "__version__", "yes"))
    except ImportError:
        print("pywebview: MISSING (pip install pywebview)")
    if not cfg["audio_local"]:
        print("Local audio: off (audio_local = no). The microphone and speakers are not touched.")
    else:
        try:
            import sounddevice as sd
            print("Microphone:", sd.query_devices(kind="input")["name"])
            import faster_whisper  # noqa: F401
            print("faster-whisper: yes, model", cfg["model"])
        except Exception as e:
            print("Ear: not available (you can type in the small window):", type(e).__name__)
    print("Known apps:", ", ".join(cfg["apps"]) or "none")
    return 0 if status == 200 else 1


def restart() -> None:
    """Start the app again (already with the new code) and leave this one."""
    subprocess.Popen([sys.executable, str(Path(__file__).resolve()), *sys.argv[1:]], cwd=str(HERE))
    os._exit(0)


def watch_upgrades(url: str, token: str) -> None:
    while True:
        time.sleep(update.EACH_S)
        if update.update(url, token, HERE):
            restart()


def portable_login(cfg: dict) -> tuple[str, object]:
    """USB stick: (token, extra headers). The token is "" if it can't get in.

    Away from home, where `url` doesn't answer, it goes through `url_outside`
    (Cloudflare Access) and changes `cfg["url"]`.
    """
    if not portable.root():
        print("--portable is used from White.bat (WHITE_USB is missing).")
        return "", None
    if not portable.file().exists() and not portable.prepare_interactive():
        return "", None
    token = portable.open_interactive()
    if not token or access.answers(cfg["url"]):
        return token, None
    if not cfg["url_outside"]:
        print(f"I can't reach {cfg['url']} and there is no url_outside in data/desktop.ini (Cloudflare Access).")
        return "", None
    exe = access.cloudflared(portable.root())
    if not exe:
        print("cloudflared.exe is missing from the USB stick: it is needed to get in from outside.")
        return "", None
    cfg["url"] = cfg["url_outside"]
    jwt = access.token_access(cfg["url"], exe)
    if not jwt:
        print("I couldn't get in through Cloudflare Access.")
        return "", None
    return token, lambda: {"cf-access-token": jwt}


def main() -> int:
    ap = argparse.ArgumentParser(description="White on the desktop")
    ap.add_argument("--save-token", action="store_true", help="keep the token in the system credential store")
    ap.add_argument("--try-out", action="store_true", help="check the setup without opening anything")
    ap.add_argument("--config", type=Path, help="another desktop.ini")
    ap.add_argument("--portable", action="store_true", help="run from a USB stick (White.bat)")
    args = ap.parse_args()
    if args.save_token:
        return 0 if credential.save_interactive() else 1
    cfg = read_config(args.config)
    headers = None
    if args.portable:
        token, headers = portable_login(cfg)
        if not token:
            return 1
    else:
        token = credential.read()
    if args.try_out:
        return try_out(cfg, token)
    if not token:
        print("The token is missing: python white_desktop.py --save-token")
        return 1

    if cfg["update"] and not args.portable:
        if update.update(cfg["url"], token, HERE):
            restart()
        threading.Thread(target=watch_upgrades, args=(cfg["url"], token), daemon=True).start()

    if platform.system() == "Linux" and os.environ.get("WAYLAND_DISPLAY"):
        os.environ.setdefault("GDK_BACKEND", "x11")  # windows can't be positioned under Wayland
    import webview

    proxy = Proxy(cfg["url"], token, headers=headers)
    app = App(cfg, proxy, webview)
    proxy.app = app
    proxy.start_up()
    app.create_mini()
    data = folder_config() / "webview"
    data.mkdir(parents=True, exist_ok=True)
    threading.Thread(target=app.start_up_ear, daemon=True).start()
    webview.start(private_mode=False, storage_path=str(data))
    if app.ear:
        app.ear.stop()
    proxy.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
