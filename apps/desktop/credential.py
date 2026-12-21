"""White's token in the system's credential store (never in a file).

Windows: Credential Manager. Linux: Secret Service (GNOME Keyring / KWallet).
Saved once with `python white_desktop.py --save-token` (you see it as you paste it).
"""

from __future__ import annotations

import os

SERVICE = "White"
USER = "desktop"


def read() -> str:
    """The token, or "" if there is none. WHITE_TOKEN in the environment wins (for testing)."""
    if os.environ.get("WHITE_TOKEN"):
        return os.environ["WHITE_TOKEN"].strip()
    try:
        import keyring
        return (keyring.get_password(SERVICE, USER) or "").strip()
    except Exception:
        return ""


def _clipboard() -> str:
    """What was copied, for consoles where pasting doesn't work."""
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
    # Shown as typed: pasting blind, you can't tell whether it worked.
    print("Paste the token (right click or Ctrl+V) and press Enter.")
    print("If nothing gets pasted, copy it with Ctrl+C and press Enter: I'll take it from the clipboard.")
    token = input("Token: ").strip()
    if len(token) < 16:
        token = _clipboard()
        if len(token) >= 16:
            print(f"Taken from the clipboard ({len(token)} characters).")
    if len(token) < 16 or any(c.isspace() for c in token):
        print(f"That doesn't look like the token ({len(token)} characters; White's has 64). Nothing saved.")
        print("Copy it again and run the installer once more.")
        return False
    keyring.set_password(SERVICE, USER, token)
    print("Token saved in the system's credential store.")
    return True


def delete() -> None:
    import keyring
    try:
        keyring.delete_password(SERVICE, USER)
    except Exception:
        pass
