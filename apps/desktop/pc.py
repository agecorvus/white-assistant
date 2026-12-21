"""Control of this PC: install programs and run commands, always after your "yes" (mixin of `App`).

Two steps, always: White says exactly what it is going to do, and does it only when the answer
is "yes". The "yes" has to be TYPED, because anyone in the room could say it out loud. For
commands (not for installing) `spoken_yes = yes` in desktop.ini also accepts a spoken one.
"""

from __future__ import annotations

import platform
import re
import subprocess
import threading

import winget
from commands import normalize, program_to_install, program_to_uninstall

FAILED = (OSError, subprocess.SubprocessError)
YES = {"yes", "go ahead", "do it", "ok do it", "yes do it", "confirm"}
NO = {"no", "cancel", "leave it", "stop", "never mind"}
YES_INSTALL = YES | {"yes install it", "install it", "yes uninstall it", "uninstall it", "yes remove it"}
NO_INSTALL = NO | {"don t install it", "do not install it", "don t uninstall it"}
YES_RUN = YES | {"yes run it", "run it"}
NO_RUN = NO | {"don t run it", "do not run it"}


class PC:
    """Expects from `App`: cfg, proxy, pending_install, pending_run."""

    # ---------- programs (winget, Windows only) ----------

    def _install_pc(self, text: str, spoken: bool) -> dict | None:
        """"install VLC" -> searches and proposes; typed "yes" -> installs. None if it is about something else."""
        t = normalize(text)
        if self.pending_install and t in YES_INSTALL:
            if spoken:
                return {"text": 'For safety, type "yes" in White\'s window to go ahead.'}
            p, self.pending_install = self.pending_install, None
            threading.Thread(target=self._winget_now, args=(p,), daemon=True).start()
            return {"text": f"{'Uninstalling' if p.get('remove') else 'Installing'} {p['name']}. I'll tell you when it's done."}
        if self.pending_install and t in NO_INSTALL:
            self.pending_install = None
            return {"text": "Okay, I won't touch anything."}
        remove = program_to_uninstall(text)
        name = remove or program_to_install(text)
        if not name or not winget.available():
            return None   # another machine, or not Windows: the brain decides
        try:
            found = winget.search_installed(name) if remove else winget.search(name)
        except FAILED as e:
            return {"text": f"I couldn't look up the programs: {type(e).__name__}."}
        if not found:
            where = "among the installed programs" if remove else "in winget"
            return {"text": f'I can\'t find "{name}" {where}.'}
        p = self.pending_install = dict(found[0], remove=bool(remove))
        if remove:
            return {"text": f"I'm going to uninstall {p['name']} ({p['id']}). Type \"yes\" to remove it or \"no\" to keep it."}
        other = ", ".join(h["name"] for h in found[1:3])
        return {"text": f"I found {p['name']} ({p['id']}, version {p['version']})."
                        + (f" There is also: {other}." if other else "")
                        + ' Type "yes" to install it or "no" to leave it.'}

    def _winget_now(self, p: dict) -> None:
        remove = p.get("remove")
        try:
            ok, output = (winget.uninstall if remove else winget.install)(p["id"])
        except FAILED as e:
            ok, output = False, type(e).__name__
        done = "uninstalled" if remove else "installed"
        text = f"{p['name']} {done}." if ok else f"{p['name']} was not {done}: {output[-200:]}"
        self.proxy.notify({"kind": "answer", "ear": "", "text": text})

    # ---------- commands ----------

    _RUNS = re.compile(r"^\s*(?:(?:hey[, ]+)?white[, ]+)?(?:run|execute)\s+(?:on\s+(?:the\s+|my\s+|this\s+)?(?:pc|computer|windows)\s+)?"
                       r"(?:(?:the\s+)?command\s+|powershell\s+|cmd\s+)?(?P<cmd>.+?)\s*$", re.I | re.S)

    def _run_pc(self, text: str, spoken: bool) -> dict | None:
        """"run <command>" -> shows it; "yes" -> runs it on this PC and tells you what came out."""
        t = normalize(text)
        if self.pending_run and t in YES_RUN:
            if spoken and not self.cfg.get("spoken_yes"):
                return {"text": 'For safety, type "yes" in White\'s window to run it.'}
            cmd, self.pending_run = self.pending_run, None
            threading.Thread(target=self._run_now, args=(cmd,), daemon=True).start()
            return {"text": "Running. I'll tell you what comes out."}
        if self.pending_run and t in NO_RUN:
            self.pending_run = None
            return {"text": "Okay, I won't run anything."}
        m = self._RUNS.match(text or "")
        if not m or len(m["cmd"]) > 500 or self._not_a_command(text):
            return None
        self.pending_run = m["cmd"].strip()
        return {"text": f'I\'m going to run on this PC: {self.pending_run}\nType "yes" to do it or "no" to cancel.'}

    def _not_a_command(self, text: str) -> bool:
        """"run the morning routine" or "run the simulation" are for the brain."""
        return re.search(r"\b(run|execute) (the |a |my )?([\w ]+ )?(routine|simulation|demo|check|test|backup)s?$",
                         normalize(text)) is not None

    def _run_now(self, cmd: str) -> None:
        shell = ["powershell", "-NoProfile", "-Command", cmd] if platform.system() == "Windows" else ["sh", "-c", cmd]
        try:
            r = subprocess.run(shell, capture_output=True, text=True, timeout=120,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            output = ((r.stdout or "") + (r.stderr or "")).strip()
            text = "Done." if r.returncode == 0 else f"It ended with an error ({r.returncode})."
            text += f"\n{output[-1200:]}" if output else ""
        except subprocess.TimeoutExpired:
            text = "The command took more than 2 minutes, so I stopped it."
        except FAILED as e:
            text = f"I couldn't run it: {type(e).__name__}."
        self.proxy.notify({"kind": "answer", "ear": "", "text": text})
