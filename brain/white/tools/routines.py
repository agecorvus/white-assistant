"""YAML routines in the vault (`80-White/routines`): create, list and run."""

from __future__ import annotations

from ..gaps import missing
from ..routines import Routines, run, read
from .base import Result, tool


def _store(ctx):
    if not ctx.vault:
        return None
    return Routines(ctx.vault.own / "routines")


@tool("list_routines", "Lists the saved routines (and reports the ones with errors).")
def list_routines(ctx, params):
    alm = _store(ctx)
    if not alm:
        return missing("I don't have the vault", "configuration", "mount the vault (WHITE_VAULT)")
    ok, errors = alm.all_of()
    lines = [f"- {r.name} ({len(r.steps)} steps)" for r in ok] or ["There are no routines."]
    lines += [f"- ERROR en {f}: {e}" for f, e in errors.items()]
    return Result("\n".join(lines), {"routines": [r.name for r in ok]})


@tool("save_routine",
             "Creates or changes a routine from its YAML (name, phrases, mode_simulation, steps).",
             parameters={"yaml": {"type": "string", "description": "YAML text of the routine"}}, required=["yaml"],
             confirm=True, control=True,
             summary=lambda p: "Save a routine in the vault")
def save_routine(ctx, params):
    alm = _store(ctx)
    if not alm:
        return missing("I don't have the vault", "configuration", "mount the vault (WHITE_VAULT)")
    try:
        r = read(params["yaml"])
    except ValueError as exc:
        return Result(f"The routine is not valid: {exc}", ok=False)
    path = alm.save(r)
    return Result(f'Routine "{r.name}" saved ({len(r.steps)} steps, simulation={r.mode_simulation}).',
                     {"path": str(path)})


def _shift(ctx, params, simulate):
    alm = _store(ctx)
    if not alm:
        return missing("I don't have the vault", "configuration", "mount the vault (WHITE_VAULT)")
    r = alm.search(params["name"])
    if not r:
        return Result(f"I can't find the routine \"{params['name']}\".", ok=False)
    white = getattr(ctx, "white", None)

    def runner(action, p):
        res, pending = white.run(action, p, ctx.who, ctx.channel)
        return res.ok, res.text, pending is not None

    def note(action, p, text, ok):
        if white:
            white.log.note(action, ctx.who, ctx.channel, p, text, ok)

    res = run(r, runner if white else None, note, simulate=simulate)
    return Result(res.text, {"ok": res.ok, "stopped_in": res.stopped_in}, ok=res.ok)


@tool("simulate_routine", "Tells what a routine would do without touching anything.",
             parameters={"name": {"type": "string"}}, required=["name"])
def simulate_routine(ctx, params):
    return _shift(ctx, params, True)


@tool("run_routine",
             "Runs a routine step by step; stops if something fails or asks for confirmation.",
             parameters={"name": {"type": "string"}}, required=["name"], confirm=True, control=True,
             summary=lambda p: f"Run the routine \"{p.get('name')}\"",
             simulate=lambda ctx, p: _shift(ctx, p, True))
def run_routine(ctx, params):
    return _shift(ctx, params, False)
