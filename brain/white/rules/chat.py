"""Greetings, small talk and help: answered here, without spending tokens."""

from __future__ import annotations

import random
import re

from .base import Answer, Context, clean, rule, use


def _good_morning(ctx: Context, _m) -> Answer:
    """"Good morning": short greeting plus the summary of the day."""
    r = use(ctx, "day_summary", "good_morning")
    r.text = f"Good morning, {ctx.treatment}. Here is how things are:\n{r.text}"
    return r


def _hello(ctx: Context, _m) -> str:
    if ctx.tone == "white":
        return random.choice([
            f"Here I am, {ctx.treatment}. Go on.",
            f"Hello, {ctx.treatment}. Everything works, for now. What do you need?",
            f"Present, {ctx.treatment}. So, what are we building or breaking today?"])
    if ctx.tone == "humor":
        return f"Hello, {ctx.treatment}. Here I am, what do you need?"
    return f"Hello, {ctx.treatment}. What do you need?"


_HOW = r"^(how (are (you|things)|is (it|everything)( going)?|is your day)( doing| going| today)?|whats up|what is up)$"
_THANKS = r"^((many )?thanks|thank you)( very much| so much| a lot)?$|^(great|perfect|awesome|agreed)( thanks| thank you)?$"
_BYE = r"^(goodbye|bye|bye bye|see you( later| tomorrow| soon)?|good night)$"
_WHO = r"^(who are you|what are you|what is your name)$"

_CHAT = [
    (_HOW, lambda c: f"All up and running, {c.treatment}. What can I do for you?"),
    (_THANKS, lambda c: f"You're welcome, {c.treatment}."),
    (r"^good (afternoon|evening)$", lambda c: f"{clean(c.original).capitalize()}, {c.treatment}. What do you need?"),
    (_BYE, lambda c: f"See you later, {c.treatment}. I'll be here if you need me."),
    (_WHO, lambda c: f"I'm White, your home assistant, {c.treatment}. Say \"help\" and I'll tell you what I can do."),
]

# The same with the witty tone (WHITE_TONE=white); what is missing falls back to _CHAT.
_CHAT_WHITE = [
    (_HOW, lambda c: random.choice([
        f"Running at 100%, {c.treatment}; sleeping is a human thing. And you?",
        "No complaints, and you don't even pay me. What can I do for you?"])),
    (_THANKS, lambda c: random.choice([
        "That's what I'm here for. A \"you're the best\" wouldn't hurt, though.",
        f"You're welcome, {c.treatment}. I'll add it to my list of merits."])),
    (_BYE, lambda c: f"See you later, {c.treatment}. I'll stay here, no social life but all ears."),
    (_WHO, lambda c: "I'm White: a film-style assistant on a smaller budget and with more patience. "
                     "Say \"help\" and I'll tell you what I can do."),
]


def _chat(ctx: Context, _m) -> str | None:
    text = clean(ctx.original)
    for pattern, answer in (_CHAT_WHITE if ctx.tone == "white" else []) + _CHAT:
        if re.search(pattern, text):
            return answer(ctx)
    return None


def _welcome(ctx: Context, _m) -> str:
    from .. import welcome
    return welcome.text(welcome.check(ctx.white))


# Examples shown by "help", by subject.
_EXAMPLES = {
    "Home": ("how are my machines?", "turn on the PC", "network map", "network devices",
             "device 192.168.1.50 is Ana's phone"),
    "Services": ("status of service smbd on nas", "disk space on nas", "containers on nas",
                 "dry run restart service X on Y", "restart service X on Y", "are there updates on nas?",
                 "update the app X on nas", "terminal of Y: command"),
    "Alerts": ("any alerts?", "mute the alerts for 2 hours", "unmute the alerts", "how is the bot doing?"),
    "Notes": ("note this: ...", "diary greenhouse: today I ...", "where did I leave off with the greenhouse?",
              "search my notes for ...", "write the weekly summary"),
    "Reminders": ("remind me to call Pedro tomorrow at 9", "remind me to buy resistors when I open the Arduino project",
                  "what reminders do I have?", "remove reminder 3"),
    "Workshop": ("add an HC-SR04", "I need something to measure distance", "show me how to connect a servo",
                 "save the project as ...", "open the project ...", "assemble the project ... step by step"),
    "Jobs": ("what jobs are running?", "cancel job 3", "resume job 3"),
    "Other": ("what time is it?", "how much have I spent this month?", "open the panel", "clear the history",
              "yes / no to confirm"),
}


def _help(ctx: Context, _m) -> str:
    lines = [f"{subject}: " + ", ".join(f"\"{e}\"" for e in examples) + "." for subject, examples in _EXAMPLES.items()]
    return (f"{ctx.treatment}, without spending tokens I understand:\n" + "\n".join(lines)
            + "\nAnything else goes to the AI, if there is an API key.")


RULES = [
    rule("good_morning", r"^good morning$", _good_morning),
    rule("hello", r"^(hello|hi|hey|hello there|hi there)$", _hello),
    rule("chat", "|".join((_HOW, _THANKS, r"^good (afternoon|evening)$", _BYE, _WHO)), _chat),
    rule("welcome", r"^(welcome|setup guide|getting started|what (is|am i) (missing|left to set up|connected)|"
                    r"what (is|do i have) left to (configure|connect|set up)|how is (the|my) setup)$", _welcome),
]

HELP = [
    rule("help", r"^(help|help me|what can you do|what do you know how to do)$", _help),
    rule("without_detail", r"\b(you dont need to|no need to) tell me (all )?(that|so much)\b",
         lambda ctx, _m: "Fine, I'll only tell you what you ask for."),
]
