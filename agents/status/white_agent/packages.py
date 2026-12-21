"""System packages on small Debian/Fedora machines, with PackageKit (pkcon).

The agent stays unprivileged and polkit lets it install and remove packages (rule in `admin/`, added
by `install.sh ... --admin`). Never on TrueNAS: it is a closed system; its catalog apps are used there.
"""

from __future__ import annotations

import re

from . import shell

WAIT_PACKAGES = 480   # s (like update_app: less than the 10 min expiry)


def _status_package(package: str) -> tuple[bool | None, str]:
    """(installed, detail) without privileges. None if the package does not exist."""
    ok, text = shell.output(["pkcon", "-p", "resolve", package], 60)
    if ok or "pkcon" not in text:
        lines = [l.strip() for l in text.splitlines() if l.strip().startswith(("Installed", "Available"))
                  and re.search(rf"\b{re.escape(package)}-\d", l)]
        if not lines:
            return None, "it is not in the repositories"
        installed = any(l.startswith("Installed") for l in lines)
        return installed, re.sub(r"\s+", " ", lines[0])[:200]
    # Without PackageKit: apt or dnf (only to look).
    ok, text = shell.output(["apt-cache", "policy", package], 30)
    if ok and text:
        m = re.search(r"Installed: (\S+)", text) or re.search(r"Instalados: (\S+)", text)
        c = re.search(r"Candidate: (\S+)", text) or re.search(r"Candidato: (\S+)", text)
        if not c:
            return None, "it is not in the repositories"
        installed = bool(m and m.group(1) not in ("(none)", "(ninguno)"))
        return installed, f"version {c.group(1)}"
    ok, text = shell.output(["rpm", "-q", package], 15)
    if ok:
        return True, text.strip()
    ok, text = shell.output(["dnf", "-q", "info", package], 90)
    return (False, "available") if ok else (None, "it is not in the repositories")


def packages(action: str, package: str, trial: bool) -> tuple[bool, str]:
    if shell.is_truenas():
        return False, ("TrueNAS does not take system packages (an update would lose them). "
                       'For programs, use catalog apps: "install_app".')
    installed, detail = _status_package(package)
    if action == "search_package":
        if installed is None:
            return True, f"{package}: {detail}."
        return True, f"{package}: {'already installed' if installed else 'not installed'} ({detail})."
    if installed is None:
        return False, f"{package}: {detail}."
    remove = action == "uninstall_package"
    if remove and not installed:
        return False, f"{package} is not installed."
    if not remove and installed:
        return False, f"{package} is already installed ({detail})."
    has_pkcon = shell.output(["pkcon", "--version"], 10)[0]
    if trial:
        if not has_pkcon:
            return False, ("PackageKit is missing on this machine, so I can't install without being root. "
                           "Once, on the machine: sudo sh install.sh <machine> \"<services>\" --admin")
        verb = "remove" if remove else "install"
        return True, (f"I would do: {verb} {package} ({detail}) with PackageKit. "
                      f"To undo it: {'install' if remove else 'uninstall'}_package {package}.")
    command = ["pkcon", "-y", "-p", "remove" if remove else "install", package]
    ok, text = shell.output(command, WAIT_PACKAGES)
    now, _ = _status_package(package)
    if not ok or now == remove:
        if "Not authorized" in text or "not authorized" in text:
            return False, "polkit won't let me: the admin rule is missing (sudo sh install.sh <machine> \"<services>\" --admin)."
        return False, f"It did not go well: {text[-600:]}"
    if remove:
        return True, f"{package} removed. To put it back: install_package {package}."
    return True, f"{package} installed. To remove it: uninstall_package {package}."
