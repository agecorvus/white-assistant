"""Self-editing with approval: propose, approve and undo the last change.

White does NOT touch its code when proposing. `propose_change` checks the change on a
temporary copy (the Python compiles), saves the proposal with its summary and waits.
Only `approve_change` (with confirmation and the word "approved") applies it, reusing
`edit_source`, which keeps a copy and is reversible. Security files (safety rules, action
lists, spending limits, confirmations) demand a second explicit confirmation. It never
deploys: rebuilding belongs to `scripts/maintenance/update_white.sh`, only when the user asks. That
script runs the full tests; here only the syntax is checked.
"""

import difflib
import json
import py_compile
import tempfile
import time
from pathlib import Path

from . import self_edit as ae
from .base import Result, tool

# Files that, if changed, change how the house is protected.
PROTECTED = {"strongbox.py", "spending.py", "core.py", "fleet.py", "config.py", "log.py",
              "undo.py", "self_edit.py", "approved_self_edit.py", "limits.py", "auth.py", "agent_auth.py",
             "core_confirm.py", "core_messages.py", "core_context.py", "fleet_actions.py",
             "answer.py", "voice_silence.py"}


def _protected(path: str) -> bool:
    return Path(path).name in PROTECTED


def _dir(ctx) -> Path:
    d = ae._data(ctx) / "proposals"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _summary_prop(p) -> str:
    return f"Propose a change in my code: {p.get('path', '?')}"


@tool("propose_change",
             "Proposes a change in White's OWN code without applying it: checks it (it compiles), saves a summary with "
             'the diff and waits for the user to say "approved". Only from the panel.',
             parameters={"path": {"type": "string"}, "former": {"type": "string"},
                         "new": {"type": "string"}, "reason": {"type": "string"}},
             required=["path", "former", "new", "reason"], summary=_summary_prop)
def propose_change(ctx, params) -> Result:
    if ctx.who != "panel":
        return Result("I only propose changes to my code from the panel with a token.", ok=False)
    if not ae.ROOT.is_dir():
        return ae._without_source()
    try:
        p = ae._path(params["path"])
        text = p.read_text(encoding="utf-8")
    except (ValueError, OSError) as exc:
        return Result(str(exc), ok=False)
    n = text.count(params["former"])
    if n != 1:
        return Result(f"The fragment appears {n} times; I need exactly one.", ok=False)
    new = text.replace(params["former"], params["new"])
    if p.suffix == ".py":
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t) / "x.py"
            tmp.write_text(new, encoding="utf-8")
            try:
                py_compile.compile(str(tmp), doraise=True)
            except py_compile.PyCompileError as exc:
                return Result(f"That change does not compile; I won't propose it. {exc.msg[:200]}", ok=False)
    diff = "".join(difflib.unified_diff(text.splitlines(True), new.splitlines(True),
                                        params["path"], params["path"] + " (new)", n=2))
    pid = time.strftime("%Y%m%d%H%M%S")
    prot = _protected(params["path"])
    (_dir(ctx) / f"{pid}.json").write_text(json.dumps({
        "id": pid, "path": params["path"], "former": params["former"], "new": params["new"],
        "reason": params["reason"], "protected": prot, "status": "pending"}, ensure_ascii=False),
        encoding="utf-8")
    alert = (" It touches a security file! Approving it also demands confirm_protection=true." if prot else "")
    return Result(f"Proposal {pid} ready ({params['reason']}). It compiles.{alert} "
                     f'If you agree, say "approved {pid}".\n{diff[:1500]}',
                     {"id": pid, "protected": prot})


@tool("approve_change",
             "Applies a proposed change to White's code after the user's \"approved\". It neither rebuilds nor "
             "deploys. If it touches a security file it also asks for confirm_protection=true.",
             parameters={"id": {"type": "string"}, "word": {"type": "string"},
                         "confirm_protection": {"type": "boolean"}},
             required=["id", "word"], confirm=True, control=True,
             summary=lambda p: f"Apply the proposal {p.get('id', '?')} to my code")
def approve_change(ctx, params) -> Result:
    if ctx.who != "panel":
        return Result("I only apply changes to my code from the panel with a token.", ok=False)
    if str(params["word"]).strip().lower() != "approved":
        return Result('Without the word "approved" I apply nothing.', ok=False)
    f = _dir(ctx) / f"{Path(str(params['id'])).name}.json"
    if not f.is_file():
        return Result("I can't find that proposal.", ok=False)
    prop = json.loads(f.read_text(encoding="utf-8"))
    if prop["status"] != "pending":
        return Result("That proposal was already resolved.", ok=False)
    if prop["protected"] and not params.get("confirm_protection"):
        return Result("It is a security file: I need a second confirmation "
                         "(confirm_protection=true).", ok=False)
    r = ae.edit_source(ctx, {k: prop[k] for k in ("path", "former", "new", "reason")})
    if r.ok:
        prop["status"] = "applied"
        f.write_text(json.dumps(prop, ensure_ascii=False), encoding="utf-8")
        # The server (scripts/maintenance/update_if_requested.sh) reads this notice: tests, snapshot and
        # rollback.
        (ae._data(ctx) / "update.requested").write_text(prop["id"] + "\n", encoding="utf-8")
        r.text += " I left the update requested."
    return r


@tool("undo_last_change",
             "Undoes the last change made to White's own code, returning the file to its previous copy.",
             confirm=True, control=True,
             summary=lambda p: "Undo the last change to my code")
def undo_last_change(ctx, params) -> Result:
    reg = ae._data(ctx) / "changes.jsonl"
    if not reg.is_file():
        return Result("There are no changes of mine to undo.", ok=False)
    lines = [x for x in reg.read_text(encoding="utf-8").splitlines() if x.strip()]
    if not lines:
        return Result("There are no changes of mine to undo.", ok=False)
    last = json.loads(lines[-1])
    try:
        ae.restore(ctx, last["path"], last["backup"])
    except (ValueError, OSError) as exc:
        return Result(str(exc), ok=False)
    reg.write_text("\n".join(lines[:-1]) + ("\n" if len(lines) > 1 else ""), encoding="utf-8")
    return Result(f"Undone the last change in {last['path']}.")
