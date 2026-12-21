"""Base of White's tools.

A tool is a function with a name, a description for Claude, a parameter schema and
a few flags:

- `confirm`: if True, White does NOT run it when asked. It creates a pending action
  and only runs it when the user says "yes".
- `control`: if True, it changes something in the world (turn on, delete...). It is
  forbidden in query mode (panel through the Cloudflare tunnel).
- `simulate`: function (ctx, params) -> Result that says what it would do without
  touching anything. If present, the first confirmation simulates instead of running
  (dry run by default, see core.confirm).
- `irreversible`: the confirmation warns that it cannot be undone. Reversible ones
  return `data["undo"]` (see undo.py).

To add a tool just create a module in this package and decorate the function with
`@tool(...)`. It is discovered by itself at startup.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable


@dataclass
class Result:
    """What a tool returns.

    `text` is short: it is what Claude and the user read.
    `data` is optional and used by the panel (cards, lists...).
    """

    text: str
    data: dict[str, Any] = field(default_factory=dict)
    ok: bool = True


@dataclass
class Tool:
    name: str
    description: str
    function: Callable[..., Result]
    parameters: dict[str, Any] = field(default_factory=dict)  # JSON Schema properties
    required: list[str] = field(default_factory=list)
    confirm: bool = False
    control: bool = False
    # Sentence that asks for confirmation, built from the parameters.
    summary: Callable[[dict], str] | None = None
    # Check before asking for confirmation: (white, params) -> error or None. It avoids asking
    # "shall I?" about something that cannot be done.
    previous: Callable[[Any, dict], str | None] | None = None
    # Dry run: (ctx, params) -> Result without changing anything.
    simulate: Callable[[Any, dict], Result] | None = None
    # White cannot undo it: the confirmation says so (undo.py).
    irreversible: bool = False
    # Who can use it (profiles.py): query, home or admin. None = according to `control`.
    level: str | None = None

    def text_confirmation(self, params: dict) -> str:
        if self.summary:
            return self.summary(params)
        return f"Run \"{self.name}\" with {params or 'no parameters'}"

    def schema_claude(self) -> dict:
        """Definition in the tool format of the Claude API."""
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": {
                "type": "object",
                "properties": self.parameters,
                "required": self.required,
                "additionalProperties": False,
            },
        }

    def validate(self, params: dict) -> str | None:
        """Minimal parameter check. Returns the error or None."""
        if not isinstance(params, dict):
            return "The parameters must be an object."
        missing_items = [r for r in self.required if r not in params]
        if missing_items:
            return f"Missing parameters: {', '.join(missing_items)}"
        surplus = [k for k in params if k not in self.parameters]
        if surplus:
            return f"Unknown parameters: {', '.join(surplus)}"
        return None


LOG: dict[str, Tool] = {}


def tool(name: str, description: str, *, parameters=None, required=None,
                confirm=False, control=False, summary=None, previous=None, simulate=None,
                irreversible=False, level=None):
    """Decorator that registers a tool."""

    def decorate(function):
        if name in LOG:
            raise ValueError(f"Duplicated tool: {name}")
        LOG[name] = Tool(
            name=name, description=description, function=function,
            parameters=parameters or {}, required=required or [],
            confirm=confirm, control=control, summary=summary, previous=previous,
            simulate=simulate, irreversible=irreversible, level=level,
        )
        return function

    return decorate
