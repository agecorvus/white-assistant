"""Telegram bot: talk to White from the phone and receive the alerts.

Security: it only answers the chat in TELEGRAM_CHAT_ID; any other chat gets nothing (except
/start, which tells its own id so it can be configured). Commands follow the same path as the
panel: rules -> AI, confirmation with "yes" before anything that changes something, and the log.
A secret is never sent: passwords said here are not stored. The token (from @BotFather) lives only
in .env. Without internet nothing breaks: it retries.

It uses long polling (the brain calls Telegram; no open port) and only the standard library.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
import urllib.error
import urllib.request

from . import mask
from .alerts import key, sort

log = logging.getLogger("white.telegram")
API = "https://api.telegram.org"
FORGETTING_S = 3600            # an alert that disappears for more than an hour and returns is sent again
MAX_TEXT = 3800           # Telegram allows 4096


class Telegram:
    def __init__(self, white, token: str, chat: str, stop: threading.Event, timeout: int = 25):
        self.white = white
        self.token = token
        self.chat = str(chat).strip()
        self.stop = stop
        self.timeout = timeout
        self.offset = 0
        self.sent: dict[str, float] = {}   # alert key -> last time it was sent

    # ---------- HTTP ----------

    def _call(self, method: str, data: dict, wait: int = 15) -> dict:
        req = urllib.request.Request(f"{API}/bot{self.token}/{method}", json.dumps(mask.mask_data(data)).encode(),
                                     {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=wait) as r:
            return json.loads(r.read())

    def _note(self, action: str, who: str, parameters: dict, result: str, ok: bool) -> None:
        """Leaves a trace in the action log; never breaks the Telegram loop."""
        try:
            self.white.log.note(action, who, "telegram", parameters, result, ok=ok)
        except Exception:
            pass

    def send(self, text: str, chat: str | None = None, quiet: bool = False) -> None:
        """silent=True: arrives without sound or vibration (resting mode)."""
        for i in range(0, max(1, len(text)), MAX_TEXT):
            try:
                data = {"chat_id": chat or self.chat, "text": text[i:i + MAX_TEXT]}
                if quiet:
                    data["disable_notification"] = True
                self._call("sendMessage", data)
            except Exception as e:   # no network or wrong token: logged without the token
                log.warning("Could not send to Telegram: %s", type(e).__name__)
                self._note("telegram_sending_fallido", "system", {"error": type(e).__name__}, "could not be sent", ok=False)
                return

    # ---------- incoming messages ----------

    def attend(self, message: dict) -> None:
        chat = str(message.get("chat", {}).get("id", ""))
        text = (message.get("text") or "").strip()
        if not text:
            return
        if text.startswith("/start") and not self.chat:
            self.send(f"Your chat id is {chat}. Put it in .env as TELEGRAM_CHAT_ID and restart White.", chat)
            return
        if chat != self.chat:
            log.warning("Message from an unauthorised chat: ignored")
            # Who tried it is noted (chat id), never the other person's text.
            self._note("access_denied", chat or "unknown", {"reason": "unauthorised chat"}, "ignorado", ok=False)
            return
        if text.startswith("/start"):
            text = "hello"
        try:
            r = self.white.message(text, "telegram")
        except Exception as e:
            log.exception("Error atendiendo Telegram")
            self.send(f"Something failed ({type(e).__name__}). Check the panel.")
            return
        self.send(r.text + (f"\n\n{r.alert}" if r.alert else ""))

    # ---------- alerts to the phone ----------

    def alerts(self) -> None:
        """Only what is truly urgent reaches Telegram (no vibrations for minor alerts)."""
        now = time.time()
        current = set()
        for a in sort(self.white.all_of_the_alerts()):
            k = key(a)
            current.add(k)
            if a["priority"] != "urgent":
                continue
            if k in self.sent:   # already sent: not repeated while it stays active
                self.sent[k] = now
                continue
            self.sent[k] = now
            icon = "🚨" if a["priority"] == "urgent" else "⚠️"
            self.send(f"{icon} {a.get('machine', '')}: {a.get('message', '')}")
        for k in [k for k in self.sent if k not in current and now - self.sent[k] > FORGETTING_S]:
            del self.sent[k]

    # ---------- loop ----------

    def shift(self) -> None:
        # Alerts that already existed at start-up are sent once (if still active and urgent).
        last_alert = 0.0
        while not self.stop.is_set():
            try:
                r = self._call("getUpdates", {"offset": self.offset, "timeout": self.timeout,
                                                "allowed_updates": ["message"]}, wait=self.timeout + 10)
                for u in r.get("result", []):
                    self.offset = u["update_id"] + 1
                    if "message" in u:
                        self.attend(u["message"])
            except urllib.error.HTTPError as e:
                log.warning("Telegram answered %s", e.code)
                self.stop.wait(30 if e.code != 409 else 10)
            except Exception as e:
                log.warning("Telegram without connection: %s", type(e).__name__)
                self.stop.wait(15)
            if self.chat and time.time() - last_alert > 30:
                last_alert = time.time()
                try:
                    self.alerts()
                except Exception:
                    log.exception("Error while sending alerts to Telegram")


BOT: "Telegram | None" = None


def notify(text: str, severe: bool = False, silence: bool = False) -> None:
    """Sends an alert to the Telegram chat if there is a bot and a chat; otherwise does nothing.

    With silence=True (White resting or off) only serious alerts get through, and
    they arrive without sound."""
    if silence and not severe:
        return
    if BOT is not None and BOT.chat:
        BOT.send(text, quiet=silence)


def start_up(white, stop: threading.Event) -> threading.Thread | None:
    """Starts the bot if TELEGRAM_TOKEN is set; without it, White works as usual."""
    token = os.environ.get("TELEGRAM_TOKEN", "").strip()
    if not token:
        return None
    global BOT
    bot = BOT = Telegram(white, token, os.environ.get("TELEGRAM_CHAT_ID", ""), stop)
    thread = threading.Thread(target=bot.shift, daemon=True, name="telegram")
    thread.start()
    return thread
