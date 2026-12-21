"""Profiles.

The administrator can do everything. Other people in the family may talk to White
too, but only for harmless lookups and home control (lights, music).

- **admin**: the owner. Enters with `WHITE_TOKEN` (the panel) and can do anything.
- **family**: each person with their own token in `FAMILY=name:token,...` in
  `.env`. They can only talk through `POST /api/message` (the rest of the API
  still requires the administrator token) and only use tools of level `query` or
  `home`. They cannot confirm or cancel actions, undo, or resume tasks.

Level of a tool (the `level` argument of `@tool`):
- `query`: changes nothing (default for look-only tools).
- `home`: lights, plugs, music.
- `admin`: changes something (default for the rest).
"""

from __future__ import annotations

ADMIN = "admin"
FAMILY = "family"
LEVELS = ("query", "hogar", "admin")
ALLOWED = {ADMIN: set(LEVELS), FAMILY: {"query", "hogar"}}
# Names the system itself uses as "who": nobody in the family may be called that.
RESERVED = {"user", "panel", "system", "agent", "admin", "white", "*"}
TOKEN_MINIMUM = 32

NO_ALLOWED = ("Only the administrator can ask for that. A permission is missing: yours is a family profile "
                "(lookups and, later on, lights and music).")


class ErrorProfiles(ValueError):
    pass


def read_family(text: str, tokens_busy: set[str]) -> dict[str, str]:
    """"ana:token1,leo:token2" -> {token: name}. Validates names and tokens."""
    res: dict[str, str] = {}
    for chunk in (text or "").split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        name, _, token = chunk.partition(":")
        name, token = name.strip().lower(), token.strip()
        if not name or not name.replace("_", "").replace("-", "").isalnum() or len(name) > 30:
            raise ErrorProfiles(f'FAMILY: invalid name "{name}" (letters and numbers, up to 30)')
        if name in RESERVED:
            raise ErrorProfiles(f'FAMILY: "{name}" is a reserved name')
        if name in res.values():
            raise ErrorProfiles(f'FAMILY: "{name}" is repeated')
        if len(token) < TOKEN_MINIMUM:
            raise ErrorProfiles(f'FAMILY: the token of "{name}" is too short (minimum {TOKEN_MINIMUM})')
        if token in tokens_busy or token in res:
            raise ErrorProfiles(f'FAMILY: the token of "{name}" is the same as another one')
        res[token] = name
    return res


def level_of(tool) -> str:
    if getattr(tool, "level", None) in LEVELS:
        return tool.level
    return "admin" if tool.control else "query"


def can(role: str, tool) -> bool:
    return level_of(tool) in ALLOWED.get(role, set())
