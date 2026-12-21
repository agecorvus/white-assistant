""""Undo the last thing" tool. The logic is in white/undo.py."""

from __future__ import annotations

from ..gaps import no_available
from .base import Result, tool


@tool("undo_last",
             "Undoes the last reversible action of the last 24 h (creating or removing a reminder, "
             "naming a device, silencing alerts). Actions on machines are not undone.",
             control=True)
def undo_last(ctx, params) -> Result:
    if not ctx.undo:
        return no_available("undo")
    ok, text = ctx.undo.apply_last(ctx)
    return Result(text, ok=ok)
