"""Part of White: what happens with each message (rules first, then the AI)."""
from __future__ import annotations

from . import rules
from .answer import Answer
from .log import pin_down_command, drop_command
from .voice_silence import _mute


class Messages:
    # ---------- messages ----------

    def message(self, text: str, channel: str, who: str = "user", ai: str | None = None) -> Answer:
        """`ai`: level picked in the chat (auto | quick | medium | powerful); see ai_choice.py."""
        # The action log keeps the original command, the AI used and its cost.
        marks = pin_down_command(text)
        try:
            return self._message(text, channel, who, ai)
        finally:
            drop_command(marks)

    def _message(self, text: str, channel: str, who: str, ai: str | None) -> Answer:
        self.refresh_settings()
        # "with opus: ..." picks the AI; the prefix is removed so the rules understand the rest (and
        # it is not repeated in the history sent to the AI).
        from .ai_choice import remove_prefix
        text, in_message = remove_prefix(text)
        # A password said in the chat is not stored and never reaches the AI or the log.
        from .strongbox import HOW_SAVE, seems_secret
        if seems_secret(text):
            self.conversation.note("user", "[message with a password: not stored]", channel)
            self.log.note("secret_in_chat", who, channel, {}, "not stored and not sent to the AI")
            resp = Answer(f"{self.cfg.treatment}, I'm not storing that or passing it on to anyone. {HOW_SAVE} "
                             "If it was a real password, you had better change it.", "rule:secret")
            self.conversation.note("white", resp.text, channel, resp.via)
            return resp
        self.conversation.note("user", text, channel)
        ctx = rules.Context(spending=self.spending, treatment=self.cfg.treatment,
                              tone=self.cfg.tone, white=self, who=who, channel=channel)
        # A message only triggers reminders that already existed (not the one it creates).
        earlier = self.reminders.pending_items_ids() if self.reminders else set()
        from .long_tasks import PATTERN_RESUME
        resume = bool(PATTERN_RESUME.match(rules.normalize(text)))
        r = None if resume else rules.resolve(text, ctx)
        if resume:  # goes before the rules because it may use the AI
            resp = self._resume(who, channel)
        elif r:
            resp = Answer(r.text, f"rule:{r.rule}", pending_items=r.pending_items, data=r.data)
        elif self.orchestrator and self.cfg.provider_active("claude"):
            try:
                choice = self.orchestrator.choose(text, self.role(who), ai, in_message)
                resp = self.orchestrator.reply(text, self, who, channel, choice=choice)
            except Exception as e:  # noqa: BLE001 - White never goes silent
                self.log.note("failure_internal", who, channel, {"kind": type(e).__name__},
                                     str(e)[:300], ok=False)
                resp = Answer(
                    f"{self.cfg.treatment}, something failed inside while processing that "
                    f"({type(e).__name__}) and I don't know whether all of it was done. I've noted it in the log; "
                    "check the list of actions before repeating it.",
                    "error",
                )
        else:
            resp = Answer(
                f"{self.cfg.treatment}, I can't understand that without AI. Something needs configuring: the Claude key "
                '(sudo bash scripts/setup/put_key.sh on the server) and restarting White. Meanwhile, say "help" '
                "to see the commands I understand without AI.",
                "without_ai",
            )
        if earlier:
            self._reminders_message(text, resp, earlier)
        _mute(resp, channel)  # voice: no URLs/IPs, and no reply to commands that went well
        if resp.text or channel != "voice":
            self.conversation.note("white", resp.text, channel, resp.via)
        return resp

    def _resume(self, who: str, channel: str) -> Answer:
        """"Resume": continues the last interrupted task without repeating what was done."""
        from .long_tasks import text_status
        if self.role(who) != "admin":
            from .profiles import NO_ALLOWED
            return Answer(NO_ALLOWED, "rule:resume")
        t = self.long_tasks.interrupted()
        if not t:
            return Answer("I have nothing unfinished from the last 24 hours.", "rule:resume")
        if not (self.orchestrator and self.cfg.provider_active("claude")):
            return Answer(text_status(t) + "\nI need the AI to continue, and it is not configured right now.",
                             "rule:resume")
        self.log.note("resume", who, channel, {"task": t["id"]}, t["text"][:200])
        try:
            return self.orchestrator.reply(t["text"], self, who, channel, resume=t)
        except Exception as e:  # noqa: BLE001 - never silent
            return Answer(f"{self.cfg.treatment}, I couldn't resume it ({type(e).__name__}). "
                             "It is still noted.", "error")

    def _reminders_message(self, text: str, resp: Answer, earlier: set[int]) -> None:
        """What you say is context too: "open the arduino project" triggers the Arduino one."""
        from .reminders import text_fired
        skip = self.reminders.event(text, "message", only=earlier)
        if skip:
            resp.text += text_fired(skip)
            resp.data = {**resp.data, "reminders": resp.data.get("reminders", []) + skip}
