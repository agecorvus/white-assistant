"""Minimal YAML reader (no dependencies) for White's configuration files.

Supports: maps nested by indentation, lists with "- ", inline lists "[a, b]",
text (quoted or not), numbers, true/false/null and comments with "#". No anchors,
multi-line blocks or anything stranger: if something is not understood, it raises
`ErrorYaml` with the line instead of guessing.
"""
from __future__ import annotations


class ErrorYaml(ValueError):
    pass


def _scale_by(t: str):
    t = t.strip()
    if len(t) >= 2 and t[0] == t[-1] and t[0] in "'\"":
        return t[1:-1]
    if t.startswith("{") and t.endswith("}"):
        interior = t[1:-1].strip()
        res = {}
        for chunk in (_chunk(interior) if interior else []):
            k, _, v = chunk.partition(":")
            res[k.strip()] = _scale_by(v.strip())
        return res
    if t.startswith("[") and t.endswith("]"):
        interior = t[1:-1].strip()
        return [_scale_by(x) for x in _chunk(interior)] if interior else []
    under = t.lower()
    if under in ("true", "yes", "yes"):
        return True
    if under == "false":
        return False
    if under in ("null", "~", ""):
        return None
    try:
        return int(t)
    except ValueError:
        pass
    try:
        return float(t)
    except ValueError:
        return t


def _chunk(t: str) -> list[str]:
    """Splits on commas, respecting the quotes."""
    res, current, quote, prof = [], "", "", 0
    for c in t:
        if not quote and c in "[{":
            prof += 1
        elif not quote and c in "]}":
            prof -= 1
        if quote:
            current += c
            if c == quote:
                quote = ""
        elif c in "'\"":
            quote = c
            current += c
        elif c == "," and prof == 0:
            res.append(current)
            current = ""
        else:
            current += c
    res.append(current)
    return res


def _without_comment(l: str) -> str:
    quote = ""
    for i, c in enumerate(l):
        if quote:
            if c == quote:
                quote = ""
        elif c in "'\"":
            quote = c
        elif c == "#" and (i == 0 or l[i - 1] in " \t"):
            return l[:i]
    return l


def load(text: str):
    lines = []
    for n, raw in enumerate(text.splitlines(), 1):
        l = _without_comment(raw).rstrip()
        if not l.strip():
            continue
        if "\t" in l[: len(l) - len(l.lstrip())]:
            raise ErrorYaml(f"line {n}: use spaces, not tabs")
        lines.append((n, len(l) - len(l.lstrip()), l.strip()))
    if not lines:
        return {}
    value, pos = _block(lines, 0, lines[0][1])
    if pos != len(lines):
        raise ErrorYaml(f"line {lines[pos][0]}: unexpected indentation")
    return value


def _par(n: int, t: str) -> tuple[str, str]:
    if ":" not in t:
        raise ErrorYaml(f'line {n}: missing ":"')
    k, _, v = t.partition(":")
    return k.strip().strip("'\""), v.strip()


def _block(ls, i, indentation):
    if ls[i][2].startswith("- ") or ls[i][2] == "-":
        return _listing(ls, i, indentation)
    return _mapping(ls, i, indentation)


def _mapping(ls, i, indentation):
    res = {}
    while i < len(ls) and ls[i][1] == indentation and not ls[i][2].startswith("-"):
        n, _, t = ls[i]
        k, v = _par(n, t)
        i += 1
        if v:
            res[k] = _scale_by(v)
        elif i < len(ls) and (ls[i][1] > indentation or (ls[i][1] == indentation and ls[i][2].startswith("- "))):
            res[k], i = _block(ls, i, ls[i][1])
        else:
            res[k] = None
    if i < len(ls) and ls[i][1] > indentation:
        raise ErrorYaml(f"line {ls[i][0]}: unexpected indentation")
    return res, i


def _listing(ls, i, indentation):
    res = []
    while i < len(ls) and ls[i][1] == indentation and (ls[i][2].startswith("- ") or ls[i][2] == "-"):
        n, _, t = ls[i]
        rest = t[1:].strip()
        i += 1
        if not rest:
            if i < len(ls) and ls[i][1] > indentation:
                v, i = _block(ls, i, ls[i][1])
                res.append(v)
            else:
                res.append(None)
        elif ":" in rest and not rest.startswith(("'", '"', "[")):
            # An item that is a map: its first key sits on the same line as the dash.
            k, v = _par(n, rest)
            internal = indentation + 2
            sub = [(n, internal, rest)]
            while i < len(ls) and ls[i][1] >= internal:
                sub.append(ls[i])
                i += 1
            m, _ = _mapping(sub, 0, internal)
            res.append(m)
        else:
            res.append(_scale_by(rest))
    return res, i
