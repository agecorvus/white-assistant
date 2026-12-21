"""Masks secrets by value.

The action log only looks at parameter names. This looks at the content: it
replaces with "***" any known secret (those taken out of the strongbox and the
keys in the environment) and anything shaped like an API key, a Bearer token or a
password inside a URL.

Used in the action log, the program logs, the voice, Telegram and the AI calls.
"""

from __future__ import annotations

import logging
import os
import re
import threading

MASK = "***"
MIN_LENGTH = 6  # a shorter value would give false positives everywhere

# Typical shapes of credentials. When in doubt, hide it.
_PATTERNS = [
    re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}"),                    # Anthropic / OpenAI
    re.compile(r"\bxi-[A-Za-z0-9_\-]{16,}"),                    # ElevenLabs
    re.compile(r"\bsk_[A-Za-z0-9]{24,}"),                       # ElevenLabs (new format)
    re.compile(r"\bAIza[0-9A-Za-z_\-]{30,}"),                   # Google / Gemini
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}"),                # GitHub
    re.compile(r"\b\d{8,10}:[A-Za-z0-9_\-]{30,}"),              # Telegram bot token
    re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._~+/\-]{12,}=*"),   # Authorization header
    re.compile(r"(?i)((?:xi-api-key|x-api-key|api[_-]?key|authorization)\s*[:=]\s*)[^\s,;\"']{8,}"),
    re.compile(r"(?i)((?:password|passwd|passcode|secret|token)\s*[:=]\s*)[^\s,;\"']{4,}"),
    re.compile(r"(://[^/\s:@]+:)[^@\s/]{3,}(@)"),               # user:password@host
]

_NAMES_ENVIRONMENT = ("KEY", "TOKEN", "SECRET", "PASSWORD")

_lock = threading.Lock()
_values: set[str] = set()


def record(value: str | None) -> None:
    """Notes a secret so it is hidden wherever it shows up from now on."""
    if value and len(value) >= MIN_LENGTH:
        with _lock:
            _values.add(value)


def forget_everything() -> None:
    """For the tests only."""
    with _lock:
        _values.clear()


def _of_environment() -> list[str]:
    output = []
    for name, value in os.environ.items():
        if any(p in name.upper() for p in _NAMES_ENVIRONMENT) and len(value) >= MIN_LENGTH:
            output.append(value)
    return output


def mask(text):
    """Returns the text without secrets. Accepts anything: non-text passes through unchanged."""
    if not isinstance(text, str) or not text:
        return text
    with _lock:
        known = list(_values)
    # Longest first, so that nothing is left of one that contains another.
    for v in sorted(set(known) | set(_of_environment()), key=len, reverse=True):
        if v in text:
            text = text.replace(v, MASK)
    for pattern in _PATTERNS:
        if pattern.groups:
            text = pattern.sub(lambda m: m.group(1) + MASK + (m.group(2) if pattern.groups > 1 else ""), text)
        else:
            text = pattern.sub(MASK, text)
    return text


def mask_data(datum):
    """The same for nested dictionaries and lists (parameters, JSON payloads)."""
    if isinstance(datum, str):
        return mask(datum)
    if isinstance(datum, dict):
        return {k: mask_data(v) for k, v in datum.items()}
    if isinstance(datum, (list, tuple)):
        return [mask_data(v) for v in datum]
    return datum


class FilterSecrets(logging.Filter):
    """`logging` filter: rewrites the already formatted message, without secrets."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:
            message = str(record.msg)
        record.msg = mask(message)
        record.args = None
        if record.exc_info and not record.exc_text:
            record.exc_text = logging.Formatter().formatException(record.exc_info)
        if record.exc_text:
            record.exc_text = mask(record.exc_text)
        return True


def install_in_logs() -> None:
    """Puts the filter on every root handler (idempotent)."""
    root = logging.getLogger()
    for h in root.handlers:
        if not any(isinstance(f, FilterSecrets) for f in h.filters):
            h.addFilter(FilterSecrets())
