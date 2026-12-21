"""Moving files by voice, only inside White's working folder.

Everything happens in `<data>/files`: neither the rest of the data, nor the secrets, nor
anything of the system. It asks for confirmation and leaves a recipe to undo it ("undo
the last thing"). It never overwrites an existing file.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from ..undo import recipe
from .base import Result, tool


def _root(ctx) -> Path:
    r = ctx.cfg.dir_data / "files"
    r.mkdir(parents=True, exist_ok=True)
    return r


def resolve(root: Path, rel: str) -> Path:
    """Path inside `root` or ValueError. No hidden files and no escaping with ".."."""
    root = root.resolve()
    p = (root / str(rel).strip().lstrip("/")).resolve()
    if p != root and root not in p.parents:
        raise ValueError("That path is outside my files folder.")
    if any(x.startswith(".") for x in p.relative_to(root).parts):
        raise ValueError("I don't touch hidden files.")
    return p


def _search(root: Path, name: str) -> Path | None:
    """If `name` is not an exact path, looks for it by name in any subfolder."""
    try:
        p = resolve(root, name)
        if p.exists():
            return p
    except ValueError:
        return None
    found = [f for f in root.rglob(Path(name).name)
                if not any(x.startswith(".") for x in f.relative_to(root).parts)]
    return found[0] if len(found) == 1 else None


def _summary(p) -> str:
    return f"Move \"{p.get('origin', '?')}\" to \"{p.get('target', '?')}\""


@tool("move_file",
             "Moves or renames a file or folder inside White's files folder. \"origin\" is the name or "
             'path; "target" is the target folder (created if missing) or the new path. It never overwrites.',
             parameters={"origin": {"type": "string"}, "target": {"type": "string"}},
             required=["origin", "target"], confirm=True, summary=_summary)
def move_file(ctx, params) -> Result:
    root = _root(ctx)
    try:
        src = _search(root, params["origin"])
        if src is None or src == root.resolve():
            return Result(f"I can't find \"{params['origin']}\" in my files folder "
                             "(or there are several with that name).", ok=False)
        dst = resolve(root, params["target"])
    except ValueError as exc:
        return Result(str(exc), ok=False)
    if dst.is_dir() or not dst.suffix and not src.is_dir() and not dst.exists() and params["target"].endswith("/"):
        dst = dst / src.name
    elif not dst.exists() and not dst.suffix and not src.is_dir():
        dst = dst / src.name  # "to the folder documents": new folder
    if dst.exists():
        return Result(f"\"{dst.relative_to(root.resolve())}\" already exists; I won't overwrite anything.", ok=False)
    if src == dst or src in dst.parents:
        return Result("That makes no sense: the target is inside the origin.", ok=False)
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        shutil.move(str(src), str(dst))
    except OSError as exc:
        return Result(f"I could not move it ({exc.strerror}).", ok=False)
    a, b = str(src.relative_to(root.resolve())), str(dst.relative_to(root.resolve()))
    return Result(f'Done: "{a}" is now in "{b}".', {
        "origin": a, "target": b,
        "undo": recipe("move_file_previous", {"origin": a, "target": b},
                           f'Return "{b}" to "{a}"')})


def give_back(ctx, origin: str, target: str) -> None:
    """Undoes a move: what is in `target` goes back to `origin`."""
    root = _root(ctx)
    d, o = resolve(root, target), resolve(root, origin)
    if not d.exists():
        raise ValueError("It is no longer where I left it.")
    if o.exists():
        raise ValueError("There is something else in the original place now.")
    o.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(d), str(o))


@tool("list_files", "Lists what is in White's files folder (or in a subfolder).",
             parameters={"folder": {"type": "string"}})
def list_files(ctx, params) -> Result:
    root = _root(ctx)
    try:
        base = resolve(root, params.get("folder") or "")
    except ValueError as exc:
        return Result(str(exc), ok=False)
    if not base.is_dir():
        return Result("That folder does not exist.", ok=False)
    names = sorted(f"{f.name}/" if f.is_dir() else f.name for f in base.iterdir() if not f.name.startswith("."))
    if not names:
        return Result("My files folder is empty.", {"n": 0})
    return Result("There is: " + ", ".join(names[:30]) + ".", {"n": len(names)})
