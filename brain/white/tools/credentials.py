"""`use_credential`: White uses a credential from its strongbox WITHOUT showing it.

It asks the strongbox for it on the spot, uses it against the service, discards it and
returns only "ok" or "failed". The secret never appears in the result, the log or the
console (the masker covers it if it slips through).

Services it can check (`CHECKS`): add a new one with a function (secret) -> bool.
"""

from __future__ import annotations

import urllib.error
import urllib.request

from ..strongbox import ErrorStrongbox
from ..gaps import no_available
from .base import Result, tool


def _http_elevenlabs(secret: str) -> bool:
    """Asks ElevenLabs for the user with the key. True if it is accepted."""
    req = urllib.request.Request("https://api.elevenlabs.io/v1/user", headers={"xi-api-key": secret})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return 200 <= r.status < 300
    except (urllib.error.URLError, OSError, ValueError):
        return False


# service -> function (secret) -> bool. The tests replace it with a simulated one.
CHECKS = {"elevenlabs": _http_elevenlabs}


def _simulate(ctx, params) -> Result:
    service = str(params.get("service", "")).strip().lower()
    return Result(f'Simulation: I would ask the strongbox for the credential "{service}", try it against the '
                     f"service and say only ok or failed. Nothing was used.", {"simulated": True})


@tool("use_credential",
             'Uses a credential from the strongbox to log in to or test a service (e.g. "elevenlabs"). '
             "It neither shows nor returns the credential: it only says ok or failed.",
             parameters={"service": {"type": "string", "description": 'Name of the entry in the strongbox, e.g. "elevenlabs"'}},
             required=["service"], confirm=True, level="admin", simulate=_simulate,
             summary=lambda p: f"use the credential \"{p.get('service', '?')}\"")
def use_credential(ctx, params) -> Result:
    service = str(params.get("service", "")).strip().lower()
    if not ctx.strongbox or not ctx.strongbox.configured:
        return no_available("strongbox")
    check = CHECKS.get(service)
    if check is None:
        return Result(f"failed: I don't know how to use \"{service}\" yet (I know: {', '.join(sorted(CHECKS))}).", ok=False)
    try:
        _, secret = ctx.strongbox.use(service, purpose="use_credential", who=ctx.who, channel=ctx.channel)
    except ErrorStrongbox as exc:
        return Result(f"failed: {exc}", ok=False)
    try:
        okay = check(secret)
    finally:
        secret = None  # discarded at once
    if okay:
        return Result("ok")
    return Result("failure", ok=False)
