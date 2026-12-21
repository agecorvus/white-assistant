"""The heart of the desktop app: receives orders (typed or heard) and decides who handles them.

Order of a sentence: this PC (`pc.py`) -> its windows (`windows.py`, `workshops.py`) -> the brain.
The windows are pywebview's; `webview` is passed in so that everything can be tested without it.
"""

from __future__ import annotations

import time

from commands import command_local, filter_ear, greeting
from pc import PC
from proxy import Proxy
from system_voice import say_system
from windows import Windows
from workshops import Workshops

CONVERSATION_OPENED = 10   # seconds after White speaks in which you don't have to say "White"


class App(PC, Windows, Workshops):
    def __init__(self, cfg: dict, proxy: Proxy, webview=None):
        self.cfg = cfg
        self.proxy = proxy
        self.webview = webview
        self.windows: dict[str, object] = {}   # key (view or app) -> window
        self.monitor_of: dict[str, int] = {}
        self.last: str | None = None           # the window that "enlarge it", "close it"… refer to
        self.mini = None
        self.ear = None
        self.muted = False
        self.end_speaks = 0.0
        self.alert_ear = ""
        self.pending_install: dict | None = None   # program found, waiting for the typed "yes"
        self.pending_run: str | None = None        # command waiting for the "yes"

    # ---------- state for the mini window ----------

    def status(self) -> dict:
        return {"greeting": greeting(self.cfg["name"]) if self.cfg["greet"] else "",
                "ear": self.ear is not None, "alert": self.alert_ear,
                "audio_local": self.cfg["audio_local"], "language": self.cfg.get("language", "en-US")}

    # ---------- listening and speaking ----------

    def conversation_opened(self) -> bool:
        return time.time() - self.end_speaks < CONVERSATION_OPENED

    def speaking(self, yes: bool) -> None:
        if not yes:
            self.end_speaks = time.time()
        if self.ear:
            self.ear.pause(yes or self.muted)

    def say(self, text: str) -> None:
        if not self.cfg["audio_local"]:
            return  # the PC's speakers are off: the voice comes out of the satellite
        try:
            say_system(text, self.cfg.get("language", "en-US"))
        except Exception:
            pass

    def start_up_ear(self) -> None:
        if not self.cfg["audio_local"]:
            self.alert_ear = "Local audio is off: type to me (voice goes through the satellite)."
            return
        if not self.cfg["ear"]:
            self.alert_ear = ""
            return
        try:
            from ear import Ear
            self.ear = Ear(self.to_hear, lambda: self.proxy.notify({"kind": "listening"}),
                           self.cfg["model"], self.cfg["microphone"],
                           to_interrupt=lambda: self.proxy.notify({"kind": "interrupt"}),
                           language=self.cfg.get("language", "en-US").split("-")[0])
            self.ear.start_up()
        except Exception as e:
            self.ear = None
            self.alert_ear = f"No microphone ({type(e).__name__}). Type to me: press any key."

    def to_hear(self, text: str, seconds: float = 0) -> None:
        """Called by the ear (another thread). What is not meant for White is ignored in silence."""
        command = filter_ear(text, self.conversation_opened())
        if command is None:
            self.proxy.notify({"kind": "nothing"})
            return
        if command == "white":
            self.proxy.notify({"kind": "answer", "ear": text, "text": "Yes?"})
            return
        self.proxy.notify({"kind": "ear", "text": command})
        r = self.process(command, ear=True)  # already filtered
        self.proxy.notify({"kind": "answer", "ear": command, "text": r.get("text", "")})

    # ---------- orders ----------

    def process(self, text: str, voice: bool = False, ear: bool = False) -> dict:
        spoken = voice or ear
        if voice:
            command = filter_ear(text, self.conversation_opened())
            if command is None:
                return {"ignored": True, "text": ""}
            if command == "white":
                return {"text": "Yes?"}
            text = command
        for own in (self._run_pc, self._install_pc):
            answer = own(text, spoken)
            if answer is not None:
                return answer
        local = command_local(text, self.cfg["apps"])
        if local:
            return self.do_local(local)
        return self._ask_brain(text)

    def _ask_brain(self, text: str) -> dict:
        r = self.proxy.message(text, "voice")
        data = r.get("data") or {}
        if data.get("window"):
            opened = self.launch(data["window"])
            if not opened.get("ok"):
                r["text"] = opened.get("text") or r.get("text", "")
        self._to_workshop(data)
        return {"text": r.get("text", ""), "pending_items": r.get("pending_items") or [], "via": r.get("via", "")}

    def do_local(self, command: dict) -> dict:
        action = command.get("action")
        if action == "launch":
            return self.launch(command["window"])
        if action == "two_workshops":
            return self.two_workshops()
        if action in ("pass_on", "merge"):
            return self.pass_on_parts(everything=action == "merge")
        if action in ("mute", "listen_to"):
            self.muted = action == "mute"
            if self.ear:
                self.ear.mute = self.muted
                self.ear.pause(self.muted)
            return {"ok": True, "text": ""}
        return self.change_window(action)
