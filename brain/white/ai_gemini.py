"""Gemini: the cheap AI for chatting, without tools."""

from __future__ import annotations

import json
import urllib.error
import urllib.request

from . import mask
from .ai_choice import NAMES, Choice
from .ai_prompt import WITHOUT_TOOLS, cap_chat, prompt_system
from .answer import Answer
from .log import add_up_ai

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


class Gemini:
    """Part of the orchestrator: expects `cfg` and `spending`."""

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
