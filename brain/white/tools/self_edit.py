"""White reads and changes its own source code (with a handbrake).

- `read_source`, `search_source`: read-only, no confirmation.
- `edit_source`: changes a fragment of a file. Asks for confirmation, keeps a previous
  copy, checks that the Python compiles and otherwise leaves it as it was. Reversible.
- `note_failure` / `list_failures` / `close_failure`: the user reports a fault and White
  notes it down to fix it.

Limits on purpose: the container's code is the image's, so a change is not noticed until
the rebuild (`sudo bash scripts/maintenance/update_white.sh`, which runs the tests and rolls back if
something fails). White does not restart itself. Only what is under /source (brain, panel
and agents) can be touched; never `.env`, keys or hidden files.
"""

from __future__ import annotations

import json
import os
import py_compile
import re
import shutil
import tempfile
import time
from pathlib import Path

from ..undo import recipe
from ..gaps import missing
from .base import Result, tool

ROOT = Path(os.environ.get("WHITE_SOURCE", "/source"))
EXTENSIONS = {".py", ".js", ".css", ".html", ".md", ".sh", ".yml", ".json", ".txt"}
MAX_READING = 12000
FORBIDDEN = {".env", "strongbox.py"}  # the strongbox does not rewrite itself


def _path(rel: str) -> Path:
    """Resolves `rel` inside ROOT or raises ValueError."""
    p = (ROOT / rel.lstrip("/")).resolve()
    if ROOT.resolve() not in p.parents and p != ROOT.resolve():
        raise ValueError("That path is outside my code.")
    portions = p.relative_to(ROOT.resolve()).parts
    if any(x.startswith(".") for x in portions) or p.name in FORBIDDEN or p.suffix not in EXTENSIONS:
        raise ValueError("I don't touch that file (hidden, secret or not an editable type).")
    return p


def _without_source() -> Result:
    return missing("the source code mounted on /source", "configuration",
                 "mount ./brain/white, ./panel and ./agents on /source in docker-compose.yml")


def _data(ctx) -> Path:
    d = ctx.cfg.dir_data / "self_edit"
    d.mkdir(parents=True, exist_ok=True)
    return d


@tool("read_source",
             "Reads a file of White's own code (relative path, e.g. \"brain/white/core.py\" or "
             '"panel/js/voice.js"). With since/until only some lines are read.',
             parameters={"path": {"type": "string"}, "since": {"type": "integer"}, "until": {"type": "integer"}},
             required=["path"])
def read_source(ctx, params) -> Result:
    if not ROOT.is_dir():
        return _without_source()
    try:
        p = _path(params["path"])
        lines = p.read_text(encoding="utf-8").splitlines()
    except (ValueError, OSError) as exc:
        return Result(str(exc), ok=False)
    d, h = max(1, int(params.get("since") or 1)), int(params.get("until") or len(lines))
    chunk = "\n".join(f"{i}: {l}" for i, l in enumerate(lines[d - 1:h], d))
    if len(chunk) > MAX_READING:
        chunk = chunk[:MAX_READING] + "\n... (cut; ask for a range of lines)"
    return Result(chunk, {"lines": len(lines)})


@tool("search_source",
             "Searches a text or expression in White's code and returns file:line. To find where something is.",
             parameters={"text": {"type": "string"}, "folder": {"type": "string", "description": "Optional, e.g. brain/white"}},
             required=["text"])
def search_source(ctx, params) -> Result:
    if not ROOT.is_dir():
        return _without_source()
    try:
        pattern = re.compile(params["text"], re.IGNORECASE)
    except re.error:
        pattern = re.compile(re.escape(params["text"]), re.IGNORECASE)
    base = ROOT
    if params.get("folder"):
        try:
            base = _path(params["folder"] + "/x.py").parent
        except ValueError as exc:
            return Result(str(exc), ok=False)
    output = []
    for f in sorted(base.rglob("*")):
        if not f.is_file() or f.suffix not in EXTENSIONS or "vendor" in f.parts or "tests" in f.parts:
            continue
        if any(x.startswith(".") for x in f.relative_to(ROOT).parts):
            continue
        try:
            for i, l in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
                if pattern.search(l):
                    output.append(f"{f.relative_to(ROOT)}:{i}: {l.strip()[:140]}")
        except (OSError, UnicodeDecodeError):
            continue
        if len(output) >= 40:
            break
    return Result("\n".join(output) or "No matches.", {"n": len(output)})


def _summary_edition(p) -> str:
    return f"Edit my code: {p.get('path', '?')} (change of {len(p.get('new', ''))} characters)"


@tool("edit_source",
             "Changes White's OWN code: replaces an exact fragment (\"old\", it must appear only once) "
             'with "new" in a file. Keeps a copy, checks that the Python compiles and otherwise leaves it as '
             "it was. The change is not active until the rebuild; tell the user.",
             parameters={"path": {"type": "string"}, "former": {"type": "string"}, "new": {"type": "string"},
                         "reason": {"type": "string"}},
             required=["path", "former", "new", "reason"],
             confirm=True, control=True, summary=_summary_edition)
def edit_source(ctx, params) -> Result:
    if not ROOT.is_dir():
        return _without_source()
    try:
        p = _path(params["path"])
        text = p.read_text(encoding="utf-8")
    except (ValueError, OSError) as exc:
        return Result(str(exc), ok=False)
    former, new = params["former"], params["new"]
    n = text.count(former)
    if n != 1:
        return Result(f"The fragment appears {n} times; I need it to appear exactly once.", ok=False)
    result = text.replace(former, new)
    if p.suffix == ".py":
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t) / "x.py"
            tmp.write_text(result, encoding="utf-8")
            try:
                py_compile.compile(str(tmp), doraise=True)
            except py_compile.PyCompileError as exc:
                return Result(f"With that change the Python does not compile; I touched nothing. {exc.msg[:200]}", ok=False)
    backup = _data(ctx) / "backups" / f"{int(time.time())}_{p.name}"
    backup.parent.mkdir(parents=True, exist_ok=True)
    # copyfile and not copy2: some ACLs do not let permissions be copied.
    shutil.copyfile(p, backup)
    try:
        p.write_text(result, encoding="utf-8")
    except OSError as exc:
        return Result(f"I can't write there ({exc.strerror}). The /source mount is read-only "
                         "or I have no permission.", ok=False)
    with (_data(ctx) / "changes.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "path": params["path"],
                            "reason": params["reason"], "who": ctx.who, "backup": str(backup)},
                           ensure_ascii=False) + "\n")
    return Result(
        f"Done: {params['path']} changed ({params['reason']}). Previous copy saved. "
        "It is not active yet: I must be rebuilt with scripts/maintenance/update_white.sh (it runs the tests "
        "and rolls back if they fail).",
        {"path": params["path"],
         "undo": recipe("restore_source", {"path": params["path"], "backup": str(backup)},
                            f"Restore {params['path']} to the previous copy")})


def restore(ctx, path: str, backup: str) -> None:
    """Copies the file back. Raises ValueError/OSError if it cannot."""
    p = _path(path)
    c = Path(backup).resolve()
    if _data(ctx).resolve() not in c.parents:
        raise ValueError("That copy is not mine.")
    shutil.copyfile(c, p)


@tool("restore_source",
             "Returns a file of White's code to the previous copy saved by edit_source.",
             parameters={"path": {"type": "string"}, "backup": {"type": "string"}},
             required=["path", "backup"], confirm=True, control=True,
             summary=lambda p: f"Restore my code: {p.get('path', '?')}")
def restore_source(ctx, params) -> Result:
    try:
        restore(ctx, params["path"], params["backup"])
    except (ValueError, OSError) as exc:
        return Result(str(exc), ok=False)
    return Result(f"Restaurado {params['path']}.")


def _failures(ctx) -> Path:
    return _data(ctx) / "failures.jsonl"


def _read_failures(ctx) -> list[dict]:
    f = _failures(ctx)
    if not f.exists():
        return []
    return [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]


def _save_failures(ctx, listing: list[dict]) -> None:
    _failures(ctx).write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in listing), encoding="utf-8")


@tool("note_failure",
             "Notes a fault the user reports (\"you are slow\", \"you don't speak\") to fix it. Afterwards, "
             "look for it in the code with search_source and propose the fix with edit_source.",
             parameters={"description": {"type": "string"}}, required=["description"], control=True)
def note_failure(ctx, params) -> Result:
    listing = _read_failures(ctx)
    new = {"id": (max((x["id"] for x in listing), default=0) + 1), "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
             "description": params["description"][:500], "status": "opened"}
    listing.append(new)
    _save_failures(ctx, listing)
    return Result(f"Fault no. {new['id']} noted. I will look in my code for where it may be.",
                     {"id": new["id"]})


@tool("list_failures", "Lists the reported faults still open.")
def list_failures(ctx, params) -> Result:
    opened_items = [x for x in _read_failures(ctx) if x["status"] == "opened"]
    if not opened_items:
        return Result("There are no open faults.")
    return Result("\n".join(f"{x['id']}. {x['description']}" for x in opened_items), {"n": len(opened_items)})


@tool("close_failure", "Marks a fault as fixed.",
             parameters={"id": {"type": "integer"}, "note": {"type": "string"}}, required=["id"], control=True)
def close_failure(ctx, params) -> Result:
    listing = _read_failures(ctx)
    for x in listing:
        if x["id"] == int(params["id"]):
            x["status"], x["note"] = "closed", params.get("note", "")
            _save_failures(ctx, listing)
            return Result(f"Fault {x['id']} closed.")
    return Result("I can't find that fault.", ok=False)
