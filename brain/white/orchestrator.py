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

from . import mask
from . import injection
from .savings import module_util, needs_tools
from .ai_choice import MODELS, Choice, choose
from .ai_gemini import Gemini
from .ai_prompt import TONES_PROMPT, WITHOUT_TOOLS, cap_chat, prompt_system
from .ai_status import StatusAI, classify, text_wait
from .answer import Answer
from .log import add_up_ai
from .long_tasks import prompt_resume

MAX_ROUNDS = 5  # cap of tool round trips per message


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


class Orchestrator(Gemini):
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


__all__ = ["Orchestrator", "TONES_PROMPT", "prompt_system"]
