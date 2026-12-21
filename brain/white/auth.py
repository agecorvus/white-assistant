"""Token authentication for the whole API.

The header "Authorization: Bearer <token>" is accepted. The comparison takes
constant time, so it gives no hints about the token.
"""

from __future__ import annotations

import hmac
import time

from fastapi import HTTPException, Request, status


def token_valid(received: str, expected: str) -> bool:
    if not received or not expected:
        return False
    return hmac.compare_digest(received.encode(), expected.encode())


def extract_token(request: Request) -> str:
    header = request.headers.get("authorization", "")
    kind, _, value = header.partition(" ")
    if kind.lower() == "bearer":
        return value.strip()
    return ""


_LAST_DENIAL: dict[tuple[str, str], float] = {}
_GROUP_UP_SEG = 60.0


def note_denied(request: Request, reason: str, code: int = 401) -> None:
    """Leaves a denied access in the log (who, from where, to which route).

    The received token is never stored. So that a scan does not flood the log,
    there is at most one entry per minute, IP and reason.
    """
    try:
        ip = request.client.host if request.client else "?"
        now = time.monotonic()
        key = (ip, reason)
        if now - _LAST_DENIAL.get(key, -_GROUP_UP_SEG) < _GROUP_UP_SEG:
            return
        _LAST_DENIAL[key] = now
        if len(_LAST_DENIAL) > 500:
            _LAST_DENIAL.clear()
        white = getattr(request.app.state, "white", None)
        if white is None:
            return
        white.log.note("access_denied", ip, "api",
                               {"path": request.url.path, "method": request.method, "code": code},
                               reason, ok=False)
    except Exception:  # the log must never break the error response
        pass


def require_token_agent(request: Request) -> None:
    """Dependency for the status agents: they can only send reports."""
    expected = request.app.state.cfg.agent_token
    if not token_valid(extract_token(request), expected):
        note_denied(request, "invalid agent token")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid agent token",
                            headers={"WWW-Authenticate": "Bearer"})


def require_token(request: Request) -> None:
    """FastAPI dependency: cuts the request if the token is wrong."""
    expected = request.app.state.cfg.token
    if not token_valid(extract_token(request), expected):
        note_denied(request, "invalid token")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token",
            headers={"WWW-Authenticate": "Bearer"},
        )


def profile_current(request: Request) -> tuple[str, str]:
    """Dependency for talking to White: (role, who). Admin with WHITE_TOKEN; family with their own."""
    from .profiles import ADMIN, FAMILY
    received = extract_token(request)
    cfg = request.app.state.cfg
    if token_valid(received, cfg.token):
        return ADMIN, "user"
    for token, name in cfg.family.items():
        if token_valid(received, token):
            return FAMILY, name
    note_denied(request, "invalid token (profile)")
    raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token",
                        headers={"WWW-Authenticate": "Bearer"})


# ---------- single-use ticket to open the panel on the PC ---------- The window the Windows agent
# opens is an empty browser profile without the panel token. Instead of putting the token in the URL
# (it would end up in histories and logs), the agent asks the brain for a ticket with ITS OWN token,
# puts it in the URL, and the panel exchanges it once for the token.

TICKET_SECONDS = 120
_MAX_FAILURES = 10          # failed exchanges per minute, in total, before blocking
_TICKETS: dict[str, float] = {}
_FAILURES: list[float] = []


def emit_ticket(now: float | None = None) -> str:
    import secrets
    now = time.monotonic() if now is None else now
    for t in [t for t, expires in _TICKETS.items() if expires < now]:
        _TICKETS.pop(t, None)
    if len(_TICKETS) >= 20:  # there are never this many windows opening at once
        _TICKETS.clear()
    ticket = secrets.token_urlsafe(24)
    _TICKETS[ticket] = now + TICKET_SECONDS
    return ticket


def redeem_ticket(ticket: str, now: float | None = None) -> bool | None:
    """True if valid (and spends it), False if not, None if there are too many failures in a row."""
    now = time.monotonic() if now is None else now
    _FAILURES[:] = [f for f in _FAILURES if now - f < 60]
    if len(_FAILURES) >= _MAX_FAILURES:
        return None
    expires = _TICKETS.pop(ticket or "", None)
    if expires is not None and expires >= now:
        return True
    _FAILURES.append(now)
    return False
