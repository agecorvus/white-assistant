"""Windows of the desktop app: open, place, enlarge, move and close them (mixin of `App`)."""

from __future__ import annotations

import platform
import shlex
import subprocess

import monitors

MINI = (280, 330)
BACKGROUND = "#05080c"


class Windows:
    """Expects from `App`: cfg, proxy, webview, windows, monitor_of, last."""

    def _screens(self) -> list[dict]:
        try:
            return [monitors.screen(s.x, s.y, s.width, s.height) for s in self.webview.screens] or [monitors.screen()]
        except Exception:
            return [monitors.screen()]

    def _busy(self) -> list[int]:
        busy = [self.monitor_of.get("mini", 0)]
        return busy + [m for k, m in self.monitor_of.items() if k != "mini" and k in self.windows]

    @staticmethod
    def _place(v, p: dict) -> None:
        x, y, width, height = monitors.rect_centered(p)
        if hasattr(v, "restore"):
            v.restore()
        v.resize(width, height)
        v.move(x, y)
        v.maximize()

    def launch(self, window: dict) -> dict:
        """{view, section, title} or {app}: opens the window (or brings it back) on the free monitor.
        With {"view": "workshop", "side": "left"|"right"}, the workshop of that side."""
        if window.get("app"):
            return self._open_app(str(window["app"]))
        if window.get("side") in ("left", "right"):
            return self._workshop_side(window["side"])
        view = str(window.get("view") or "assistant")
        section = str(window.get("section") or "")
        key = f"{view}/{section}" if section else view
        path = f"/?view={view}" + (f"&section={section}" if section else "") + ("&window=workshop" if view == "workshop" else "")
        title = "White · " + str(window.get("title") or view)
        return self._window(key, title, self.proxy.url_input(path))

    def change_window(self, action: str) -> dict:
        """Enlarge, full screen, shrink, close or move the window in use."""
        v = self.windows.get(self.last) if self.last else None
        if v is None:
            return {"ok": False, "text": "I have no window open."}
        try:
            if action == "enlarge":
                v.maximize()
                return {"ok": True, "text": "Done."}
            if action == "screen_full":
                v.toggle_fullscreen()
                return {"ok": True, "text": "Full screen."}
            if action == "shrink":
                v.minimize()
                return {"ok": True, "text": "Out of the way."}
            if action == "close":
                v.destroy()
                return {"ok": True, "text": "Closed."}
            if action == "move":
                screens = self._screens()
                target = monitors.other_monitor(self.monitor_of.get(self.last, 0), screens)
                self._place(v, screens[target])
                self.monitor_of[self.last] = target
                return {"ok": True, "text": "On the other monitor."}
        except Exception as e:
            return {"ok": False, "text": f"I couldn't: {type(e).__name__}."}
        return {"ok": False, "text": "I don't know how to do that with a window."}

    def _open_app(self, name: str) -> dict:
        target = None
        for n, v in self.cfg["apps"].items():
            if n.lower() == name.lower():
                name, target = n, v.strip()
        if not target:
            known = ", ".join(self.cfg["apps"]) or "none (add them in desktop.ini)"
            return {"ok": False, "text": f'I don\'t know the application "{name}". I know: {known}.'}
        if target.startswith("cmd:"):
            # Only what the user wrote in their own ini file, and without a shell.
            try:
                portions = shlex.split(target[4:], posix=platform.system() != "Windows")
                subprocess.Popen(portions, close_fds=True,
                                 creationflags=getattr(subprocess, "DETACHED_PROCESS", 0))
                return {"ok": True, "text": f"Opening {name}."}
            except OSError as e:
                return {"ok": False, "text": f"I couldn't open {name}: {e.strerror or e}."}
        if not target.startswith(("http://", "https://")):
            return {"ok": False, "text": f"The entry for {name} in desktop.ini is neither a URL nor cmd:."}
        return self._window("app:" + name, name, target)

    def _window(self, key: str, title: str, url: str, monitor: int | None = None,
                rect: tuple | None = None) -> dict:
        if self.webview is None:
            return {"ok": False, "text": "No windows (test mode)."}
        screens = self._screens()
        v = self.windows.get(key)
        if v is not None:
            try:
                v.show()
                v.restore()
                self.last = key
                return {"ok": True, "text": f"It was already open: {title.replace('White · ', '')}."}
            except Exception:
                self.windows.pop(key, None)
        free = monitor if monitor is not None else monitors.choose_free(screens, self._busy(), self.cfg["monitor"])
        x, y, width, height = rect or monitors.rect_centered(screens[free])
        v = self.webview.create_window(title, url, x=x, y=y, width=width, height=height,
                                       background_color=BACKGROUND, text_select=True)
        self.windows[key] = v
        self.monitor_of[key] = free
        self.last = key

        def on_closed():
            self.windows.pop(key, None)
            self.monitor_of.pop(key, None)
            if self.last == key:
                self.last = next(reversed(self.windows), None) if self.windows else None
        try:
            v.events.closed += on_closed
            if rect is None:  # half a monitor (two workshops on one screen) is not maximised
                v.events.shown += lambda: v.maximize()
        except Exception:
            pass
        return {"ok": True, "text": ""}

    def create_mini(self):
        """The small window with the orb: always on top, bottom right of the main monitor."""
        x, y = monitors.corner_mini(self._screens()[0], *MINI)
        self.monitor_of["mini"] = 0
        self.mini = self.webview.create_window(
            "White", self.proxy.url_input("/_app/mini.html"), x=x, y=y, width=MINI[0], height=MINI[1],
            frameless=True, easy_drag=False, on_top=True, resizable=False, background_color=BACKGROUND)
        return self.mini
