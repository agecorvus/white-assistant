"""Strongbox: what can be done from the chat.

- `strongbox`: what is inside (name, user, purpose, last use). NEVER the secret:
  there is no tool for that.
- `remove_from_strongbox`: deletes an entry, with confirmation and admin level.

Saving is not done here: secrets only enter through
`scripts/setup/strongbox.sh save <name>` on the server (hidden typing).
"""

from __future__ import annotations

from ..strongbox import HOW_SAVE, ErrorStrongbox
from ..gaps import no_available
from .base import Result, tool


def _without_strongbox(ctx) -> Result | None:
    if not ctx.strongbox or not ctx.strongbox.configured:
        return no_available("strongbox")
    return None


@tool("strongbox",
             "Lists what is in White's strongbox: names, user and purpose of each "
             "credential. Never shows passwords. To save one, the user runs a script on the server.",
             level="admin")
def strongbox(ctx, params) -> Result:
    if (r := _without_strongbox(ctx)):
        return r
    try:
        listing = ctx.strongbox.listing()
    except ErrorStrongbox as exc:
        return Result(str(exc), ok=False)
    if not listing:
        return Result(f"The strongbox is empty. {HOW_SAVE}", {"strongbox": []})
    portions = [f"\"{e['name']}\"" + (f" (user {e['user']})" if e["user"] else "")
              + (f": {e['purpose']}" if e["purpose"] else "")
              + (f"; used {e['usages']} times" if e["usages"] else "; never used") for e in listing]
    return Result("In the strongbox there is: " + "; ".join(portions) + ".", {"strongbox": listing})


@tool("remove_from_strongbox", "Removes a credential from White's strongbox (it cannot be undone).",
             parameters={"name": {"type": "string", "description": 'Name of the entry, e.g. "router"'}},
             required=["name"], confirm=True, control=True, irreversible=True, level="admin",
             summary=lambda p: f"remove \"{p.get('name', '?')}\" from the strongbox")
def remove_from_strongbox(ctx, params) -> Result:
    if (r := _without_strongbox(ctx)):
        return r
    try:
        removed = ctx.strongbox.remove(params["name"], who=ctx.who, channel=ctx.channel)
    except ErrorStrongbox as exc:
        return Result(str(exc), ok=False)
    if not removed:
        return Result(f"I don't have \"{params['name']}\" in the strongbox.", ok=False)
    return Result(f"Removed \"{params['name']}\" from the strongbox.")
