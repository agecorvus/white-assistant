"""Orchestrator: Claude decides which tools to use.

Only reached when no rule solved the order. Each call to the API:
  1. asks the spending control for permission (daily, monthly and token limits);
  2. sends only the last turns of the conversation;
  3. records the real tokens and cost.

Tools that need confirmation do NOT run here: White creates the pending action
and Claude just says it is waiting for a "yes".

If the API fails (no internet, overloaded server, bad key), the answer says so,
tells what had already been done and when it will retry; see `ai_status.py`.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request

from . import mask
from . import injection
from .savings import module_util, needs_tools
from .ai_choice import MODELS, NAMES, Choice, choose
from .ai_status import StatusAI, classify, text_wait
from .core import Answer
from .log import add_up_ai
from .long_tasks import prompt_resume

MAX_ROUNDS = 5  # cap of tool round trips per message
# Chat without tools: cap of answer tokens (about 150 words) unless detail is asked for.
CAP_CHAT = 350
_ASKS_DETAIL = re.compile(r"\b(details?|detailed|in depth|step by step|extensive\w*|long|at length|"
                           r"everything you know|with examples|complete|full)\b", re.IGNORECASE)
WITHOUT_TOOLS = (" You have no tools in this message: answer directly and briefly (one to three "
                    "sentences, about 80 words at most, unless detail is asked for). If something in the house had to be checked or "
                    "changed, ask the user to say it more specifically. What White spends on AI is known by "
                    'a rule: if asked about spending or tokens, tell the user to ask "how much did that '
                    'cost?" or "how much have I spent this month?".')


def cap_chat(text: str, maximum: int) -> int:
    """Answer tokens for a question without tools."""
    return maximum if _ASKS_DETAIL.search(text) else min(maximum, CAP_CHAT)
URL_GEMINI = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


def messages_gemini(messages: list[dict]) -> list[dict]:
    """History in Gemini's format: role user/model and the text in "parts"."""
    output: list[dict] = []
    for m in messages:
        if not isinstance(m.get("content"), str):
            continue  # tool blocks: Gemini does not need them to chat
        role = "user" if m["role"] == "user" else "model"
        if output and output[-1]["role"] == role:
            output[-1]["parts"][0]["text"] += "\n" + m["content"]
        else:
            output.append({"role": role, "parts": [{"text": m["content"]}]})
    while output and output[0]["role"] != "user":
        output.pop(0)
    return output


TONES_PROMPT = {
    "serious": "Sober, professional tone.",
    "humor": "Friendly tone, with a short touch of humour now and then.",
    "white": (
        "Personality: a film-style AI butler. "
        "Efficient and competent, serious in manner, but with fine dry irony and light, "
        "affectionate sarcasm (never hurtful, never humiliating). Talk to the user "
        "with familiarity and wit, without lectures. Now and then (not always) you "
        'kindly disagree with opinions, tastes or doubtful plans ("are you sure? I would see it like this...") '
        "and then help anyway. One short jab per answer at most, and none if the "
        "matter is serious or urgent, or the user is stressed. Irony never makes you skip "
        'confirmations, reveal secrets or question a "no"; about actions on machines or '
        "security you are clear and direct. If the user says something dangerous or harmful to themselves, drop the "
        "sarcasm and warn them seriously."),
}


def prompt_system(cfg) -> str:
    tone = TONES_PROMPT.get(cfg.tone, TONES_PROMPT["white"])
    return (
        f"You are {cfg.name}, the user's personal assistant. You call them \"{cfg.treatment}\". "
        "You always speak English. Short answers: one to three sentences, unless detail is asked for. "
        f"{tone} "
        "You use the tools to know things about their machines and services; do not make data up. "
        "If a tool says it needs confirmation, do NOT take it as done: say what you are going to "
        'do and that it is waiting for a "yes". Never ask for or repeat passwords. '
        "If you cannot do something yet, say so clearly. "
        "Workshop: NEVER refuse an assembly or a simulation because a part is missing from the catalog: call "
        "simulate_assembly anyway (what is missing becomes a generic block with its name) and start assembling. "
        "If asked for a part that is not in the catalog (check with catalog_parts), you can add it "
        "with save_part from its public pinout and datasheet, always giving the source; "
        'it enters as "not verified" and you must tell the user. Assemblies are saved in Obsidian with save_project '
        "and reopened with open_project (list them with list_projects). "
        "Machines: for data about a machine use ask_agent; for something that changes it (restarting a service "
        'or container) or that goes to "all", first dry_run_agent_task and, if the dry run goes well, '
        "run_agent_task (asks for confirmation). The remote terminal (agent_terminal) only if the user "
        "expressly asks for it. If an agent does not answer, say so once and do not insist. "
        "Alerts have a priority (urgent, important, informative); in quiet hours only "
        "the urgent ones interrupt. For the trading bots use bot_report."
    )


def _with_cache_at_the_end(messages: list[dict]) -> list[dict]:
    """Copy of the messages with a cache point in the last block.

    In the tool round trips of one message, what was already sent is read from
    the cache instead of being paid again in full. The original list is not
    touched (it is still used to add the following turns)."""
    if not messages:
        return messages
    last = dict(messages[-1])
    content = last["content"]
    if isinstance(content, str):
        blocks = [{"type": "text", "text": content}]
    else:
        blocks = [b if isinstance(b, dict) else b.model_dump(exclude_none=True) for b in content]
    if not blocks:
        return messages
    blocks[-1] = {**blocks[-1], "cache_control": {"type": "ephemeral"}}
    last["content"] = blocks
    return messages[:-1] + [last]


class Orchestrator:
    def __init__(self, cfg, spending, client=None, status: StatusAI | None = None):
        self.cfg = cfg
        self.spending = spending
        self._client = client
        self.status = status  # circuit breaker for API failures (None = without it)

    @property
    def client(self):
        # Created on first use: without a key it is never imported or connected.
        if self._client is None:
            import anthropic

            self._client = anthropic.Anthropic(api_key=self.cfg.claude_key, max_retries=2)
        return self._client

    def _call(self, model: str, messages, tools, max_tokens):
        extra = {}
        if self.cfg.claude_fallback and "haiku" not in model:
            # If the main model refuses, the API retries with another one (Haiku has no such retry).
            extra = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
        # Cache: tools and instructions (about 7,800 tokens, the same in every message) are kept 5
        # minutes at Anthropic and cost far less when read from there. The second cache point, in
        # the last message, makes tool round trips cheaper.
        text_system = prompt_system(self.cfg)
        if not tools:
            text_system += WITHOUT_TOOLS
        system = [{"type": "text", "text": text_system, "cache_control": {"type": "ephemeral"}}]
        return self.client.beta.messages.create(
            model=model,
            max_tokens=max_tokens,
            system=system,
            **({"tools": tools} if tools else {}),
            messages=mask.mask_data(_with_cache_at_the_end(messages)),
            output_config={"effort": self.cfg.claude_effort},
            **extra,
        )

    def _post_gemini(self, url: str, body: dict) -> dict:
        """HTTP call to Gemini (separate so that tests can replace it).
        The key goes in a header, not in the URL, so it does not end up in logs."""
        request = urllib.request.Request(
            url, data=json.dumps(mask.mask_data(body)).encode(), method="POST",
            headers={"Content-Type": "application/json", "x-goog-api-key": self.cfg.gemini_key})
        with urllib.request.urlopen(request, timeout=30) as r:  # noqa: S310 - fixed Google URL
            return json.loads(r.read())

    def _gemini(self, text: str, white, who: str, channel: str, choice: Choice,
                good: bool = False) -> Answer | None:
        """Answers with Gemini (without tools). None if it cannot: then Claude answers.
        `good`: hard question, with Gemini Flash (GEMINI_MODEL_GOOD) instead of Lite."""
        aut = self.spending.authorize("gemini")
        if not aut.allowed:
            return None
        model = self.cfg.gemini_model_good if good else self.cfg.gemini_model
        messages = messages_gemini(white.conversation.for_claude())
        if not messages or messages[-1]["role"] != "user":
            messages.append({"role": "user", "parts": [{"text": text}]})
        system = prompt_system(self.cfg) + WITHOUT_TOOLS
        if channel == "voice":
            system += (' Voice channel: if the user gives an order and it is carried out, answer only "[silence]"; '
                        "speak only if they ask something, there is an error or a confirmation is missing. "
                        "Never read out URLs, IPs or technical data.")
        generation: dict = {"maxOutputTokens": cap_chat(text, aut.max_tokens)}
        if "lite" not in model:
            # Flash thinks by default (hundreds of paid tokens that eat the cap); with "low" it
            # answers small talk just as well.
            generation["thinkingConfig"] = {"thinkingLevel": "low"}
        body = {"systemInstruction": {"parts": [{"text": system}]}, "contents": messages,
                  "generationConfig": generation}
        try:
            r = self._post_gemini(URL_GEMINI.format(model=model), body)
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
            code = getattr(e, "code", None)
            white.log.note("failure_ai", who, channel, {"provider": "gemini", "code": code},
                                   f"Gemini did not answer ({type(e).__name__}); Claude answers", ok=False)
            return None
        usage = r.get("usageMetadata") or {}
        input = int(usage.get("promptTokenCount") or 0)
        output = int(usage.get("candidatesTokenCount") or 0) + int(usage.get("thoughtsTokenCount") or 0)
        reason = f"gemini ({choice.reason}): {text[:80]}"
        cost = self.spending.record("gemini", model, input, output, reason)
        add_up_ai("gemini", cost)
        candidates = r.get("candidates") or []
        portions = (candidates[0].get("content") or {}).get("parts") or [] if candidates else []
        final = " ".join(p.get("text", "") for p in portions if not p.get("thought")).strip()
        if not final:
            return None  # blocked by its filter or empty: better let Claude answer
        if candidates[0].get("finishReason") == "MAX_TOKENS":
            final += " (answer cut by the token limit)"
        name = "Gemini Flash (hard, cheap)" if good else NAMES["gemini"]
        data = {"ai": {"level": "gemini", "model": model, "name": name, "reason": choice.reason}}
        return Answer(final, "gemini", input + output, cost, aut.alert or "", [], data)

    def _jot(self, answer, model: str, reason: str) -> tuple[int, float]:
        u = answer.usage
        written = getattr(u, "cache_creation_input_tokens", 0) or 0
        seen_ids = getattr(u, "cache_read_input_tokens", 0) or 0
        input = u.input_tokens + written + seen_ids
        output = u.output_tokens
        cost = self.spending.record("claude", model, input, output, reason,
                                     cache_seen_ids=seen_ids, cache_written=written)
        add_up_ai("claude", cost)
        return input + output, cost

    def choose(self, text: str, role: str, requested: str | None = None,
               in_message: str | None = None) -> Choice:
        return choose(text, self.cfg.ai_mode, requested, in_message, role, self.cfg.claude_model)

    def _without_ai(self, reason: str, wait_s: int, completed: list[str], pending_items, data,
                tokens, cost, alert, annotated: bool = False) -> Answer:
        """Answer when Claude is not available: what happens, what was done and when it retries."""
        portions = [f"{self.cfg.treatment}, I can't use the AI right now: {reason}."]
        if completed:
            portions.append("Before the failure I had already done: " + ", ".join(completed)
                          + ". I did not go on with the rest.")
        if annotated:
            portions.append("I noted the step where it stopped: say \"resume\" whenever you want and I'll go on without repeating anything.")
        if pending_items:
            portions.append('There are actions waiting for your "yes" in the pending list.')
        if wait_s:
            portions.append(f"I'll try again in {text_wait(wait_s)}.")
        portions.append("Simple orders (status, reminders, alerts...) still work.")
        return Answer(" ".join(portions), "without_ai", tokens, cost, alert, pending_items, data)

    def reply(self, text: str, white, who: str, channel: str,
                  resume: dict | None = None, choice: Choice | None = None) -> Answer:
        """Answers with Claude. `resume` is an interrupted task (long_tasks.py) to go on with.
        `choice` says which model to use (ai_choice.py); without it, auto decides."""
        choice = choice or self.choose(resume["text"] if resume else text, white.role(who))
        ya_flash = choice.level == "medium" and choice.reason.startswith("auto")  # hard ones already go to Gemini Flash
        if (channel in ("voice", "panel", "telegram", "api") and not (channel == "panel" and ya_flash)) \
                and not choice.reason.startswith(("requested", "chosen")) \
                and choice.level != "gemini" and self.cfg.provider_active("gemini"):
            # By voice or in the panel chat, small talk goes to Gemini (cheaper) unless another AI
            # is asked for. Anything about the house stays with Claude.
            choice = Choice("gemini", "", f"{channel}: Gemini by default")
        earlier = white.conversation.for_claude()
        prior = next((m["content"] for m in reversed(earlier) if m["role"] == "assistant"), "")
        if not isinstance(prior, str):
            prior = ""
        with_home = needs_tools(text, resume=bool(resume), prior=prior)
        # Gemini, the cheapest, for chatting: when asked for, or in auto for simple things without
        # tools.
        has_gemini = self.cfg.provider_active("gemini")
        wants_gemini = choice.level == "gemini" or (
            choice.level == "quick" and choice.reason.startswith("auto"))
        # Hard but nothing to do with the house (explain, compare...): Gemini Flash instead of
        # Sonnet.
        wants_good = choice.level == "medium" and choice.reason.startswith("auto")
        if has_gemini and (wants_gemini or wants_good) and not with_home and not resume:
            if self.status is None or not self.status.wait_for_s():
                done = self._gemini(text, white, who, channel, choice, good=wants_good)
                if done:
                    return done
        if choice.level == "gemini":
            # Without Gemini, or when the house must be checked: Haiku answers.
            by_what = "the house must be checked" if with_home else "Gemini not available"
            choice = Choice("quick", MODELS["quick"], f"{choice.reason}; {by_what}")
        if has_gemini and not with_home and not resume and not self.spending.authorize("claude").allowed:
            # Claude reached its spending limit: Gemini answers the chat (if it has budget).
            done = self._gemini(text, white, who, channel, Choice("gemini", "", "claude out of budget"))
            if done:
                return done
        model = choice.model
        reason = f"{choice.level} ({choice.reason}): {text[:80]}"
        wait = self.status.wait_for_s() if self.status else 0
        if wait:
            # Open circuit breaker: the API is not hammered, the answer is immediate.
            return self._without_ai(self.status.down()["reason"], wait, [], [], {}, 0, 0.0, "",
                                annotated=bool(resume))

        # Nothing about the house (chat, general knowledge): no tools, and the call drops from
        # ~7,800 to ~1,500 tokens (savings.py). Otherwise only the tools of the subject; when
        # resuming, all of them.
        tools = ([h.schema_claude() for h in white.available(white.role(who))
                         if resume or module_util(getattr(h.function, "__module__", ""), text)]
                        if with_home else [])
        messages = white.conversation.for_claude()
        requested = prompt_resume(resume) if resume else text
        if messages and messages[-1]["role"] == "user":
            if resume:
                messages[-1] = {"role": "user", "content": requested}
        else:
            messages.append({"role": "user", "content": requested})

        # Long task: opened at the first step with tools (or it is the one being resumed).
        tasks = getattr(white, "long_tasks", None)
        task = resume["id"] if resume else None

        def cut(reason: str) -> bool:
            """Marks the task as interrupted. Returns whether there was something to note."""
            if tasks and task:
                tasks.close(task, "interrupted", reason)
                return True
            return False

        def finish(status: str = "finished") -> None:
            if tasks and task:
                tasks.close(task, status)

        tokens, cost, alert, pending_items = 0, 0.0, "", []
        data: dict = {}  # what the panel uses (part added, guide...), from the last tool
        completed: list[str] = []  # tools already run, to tell about them if something fails halfway
        came_back = False
        views: set[str] = set()  # calls already made (tool + parameters), to stop loops
        for _ in range(MAX_ROUNDS):
            aut = self.spending.authorize("claude")
            if not aut.allowed:
                if aut.alternative == "gemini" and not completed:
                    # Claude at 100%: fall back to the cheapest AI (chat only, no tools).
                    r_g = self._gemini(text, white, who, channel, choice)
                    if r_g is not None:
                        r_g.alert = r_g.alert or f"{aut.reason} I'll answer with Gemini, which is cheaper."
                        return r_g
                extra = (' I noted the step where it stopped: say "resume" when there is budget.'
                         if cut(aut.reason) else "")
                return Answer(f"{self.cfg.treatment}, {aut.reason}{extra}", "claude",
                                 tokens, cost, alert, pending_items, data)
            alert = aut.alert or alert

            try:
                cap = aut.max_tokens if tools else cap_chat(text, aut.max_tokens)
                r = self._call(model, messages, tools, cap)
            except Exception as e:  # noqa: BLE001 - any API failure ends in a clear answer
                reason, is_down = classify(e)
                wait = self.status.failure(reason) if (self.status and is_down) else 0
                white.log.note("failure_ai", who, channel,
                                       {"kind": type(e).__name__, "code": getattr(e, "status_code", None)},
                                       reason, ok=False)
                annotated = cut(reason)
                return self._without_ai(reason, wait, completed, pending_items, data, tokens, cost, alert, annotated)
            if self.status and self.status.success():
                came_back = True
            t, c = self._jot(r, model, reason)
            tokens, cost = tokens + t, cost + c

            if r.stop_reason == "refusal":
                finish("abandoned")
                return Answer("Claude refused to answer that (a safety filter of the model itself, not a failure). Try asking in another way or with more context.", "claude",
                                 tokens, cost, alert, pending_items, data)

            usages = [b for b in r.content if b.type == "tool_use"]
            if r.stop_reason != "tool_use" or not usages:
                final = " ".join(b.text for b in r.content if b.type == "text").strip()
                if r.stop_reason == "max_tokens":
                    final += " (answer cut by the token limit)"
                if came_back:
                    final = "(The AI works again.) " + final
                finish()
                data["ai"] = {"level": choice.level, "model": model, "name": choice.name,
                               "reason": choice.reason}
                return Answer(final or "Fact.", "claude", tokens, cost, alert, pending_items, data)

            # The content is returned as is (including the thinking blocks).
            messages.append({"role": "assistant", "content": r.content})
            results = []
            for usage in usages:
                params = usage.input if isinstance(usage.input, dict) else json.loads(usage.input or "{}")
                fingerprint = usage.name + json.dumps(params, sort_keys=True, default=str)
                if fingerprint in views:
                    # Same call again: it is not repeated, the model is told to answer now.
                    results.append({"type": "tool_result", "tool_use_id": usage.id, "is_error": True,
                                       "content": "You already made this same call. Do not repeat it: answer with what you have."})
                    continue
                views.add(fingerprint)
                res, id_p = white.run(usage.name, params, who, channel)
                if tasks and task is None:
                    task = tasks.kick_off(text, who, channel)
                if tasks:
                    tasks.step(task, usage.name, params, res.text, res.ok, id_p)
                if id_p:
                    pending_items.append(id_p)
                if res.ok:
                    data.update(res.data)
                    if not id_p:
                        completed.append(usage.name)
                results.append({
                    "type": "tool_result", "tool_use_id": usage.id,
                    "content": injection.mark(res.text), "is_error": not res.ok,
                })
            messages.append({"role": "user", "content": results})

        extra = (' I noted what was done: say "resume" to go on from there.'
                 if cut("too many tool round trips") else "")
        return Answer("I have gone round in circles with this." + extra + " Could you ask me in another way?",
                         "claude", tokens, cost, alert, pending_items, data)
