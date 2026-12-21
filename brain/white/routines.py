"""White's routines: lists of steps stored as YAML in the vault.

They live in `80-White/routines/<name>.yaml`. Example:

    name: going to bed
    phrases: [going to bed, good night white]
    mode_simulation: true
    steps:
      - action: alerts_summary
      - action: silence_alerts
        parameters: {hours: 8}
        reversible: true

Rules:
- Only actions from a closed list (`ACTIONS`) are valid: White's tools.
- If a step fails, the routine stops and says why (it does not go on blindly).
- `mode_simulation: true` (the default) tells what it would do without touching anything.
- An irreversible step, or one with `confirm: true`, ALWAYS asks for confirmation:
  in the real runner the core itself does it (it stays pending and the routine
  stops there).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .miniyaml import ErrorYaml, load

# Closed list of actions allowed inside a routine.
ACTIONS = {
    "alerts_summary", "silence_alerts", "date_time", "day_summary",
    "machines_status", "turn_on_pc", "create_reminder", "jot_note",
    "note_daily", "open_panel", "show_spending", "network_devices",
}
# Actions that cannot be undone: they always ask for confirmation.
IRREVERSIBLE = {"turn_on_pc"}
# Actions that change something (they ask for confirmation in the real run).
MAX_STEPS = 20


@dataclass
class Step:
    action: str
    parameters: dict = field(default_factory=dict)
    reversible: bool = True
    confirm: bool = False

    @property
    def asks_confirmation(self) -> bool:
        return self.confirm or self.action in IRREVERSIBLE or not self.reversible


@dataclass
class Routine:
    name: str
    phrases: list[str]
    steps: list[Step]
    mode_simulation: bool = True


@dataclass
class ResultRoutine:
    ok: bool
    simulated: bool
    lines: list[str]
    stopped_in: int | None = None
    reason: str = ""

    @property
    def text(self) -> str:
        return "\n".join(self.lines)


def normalize(t: str) -> str:
    t = unicodedata.normalize("NFD", t.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return " ".join(re.sub(r"[^a-z0-9 ]+", " ", t).split())


def name_file(name: str) -> str:
    return re.sub(r"\s+", "-", normalize(name)) or "routine"


def validate(data) -> Routine:
    """Turns what was read from the YAML into a Routine or raises ValueError with the reason."""
    if not isinstance(data, dict):
        raise ValueError("the routine must be a map with name, phrases and steps")
    name = str(data.get("name", "")).strip()
    if not name:
        raise ValueError('"name" is missing')
    phrases = data.get("phrases") or [name]
    if isinstance(phrases, str):
        phrases = [phrases]
    if not isinstance(phrases, list) or not all(isinstance(f, str) for f in phrases):
        raise ValueError('"phrases" must be a list of texts')
    steps_raw = data.get("steps")
    if not isinstance(steps_raw, list) or not steps_raw:
        raise ValueError('"steps" is missing (a list with at least one step)')
    if len(steps_raw) > MAX_STEPS:
        raise ValueError(f"too many steps (maximum {MAX_STEPS})")
    steps = []
    for i, p in enumerate(steps_raw, 1):
        if not isinstance(p, dict) or "action" not in p:
            raise ValueError(f'step {i} needs "action"')
        action = str(p["action"]).strip()
        if action not in ACTIONS:
            raise ValueError(f'step {i} uses "{action}", which is not in the list of allowed actions')
        params = p.get("parameters") or {}
        if not isinstance(params, dict):
            raise ValueError(f"the parameters of step {i} must be a map")
        steps.append(Step(action, params, bool(p.get("reversible", True)), bool(p.get("confirm", False))))
    return Routine(name, [str(f) for f in phrases], steps, bool(data.get("mode_simulation", True)))


def read(text: str) -> Routine:
    try:
        return validate(load(text))
    except ErrorYaml as exc:
        raise ValueError(f"Malformed YAML: {exc}") from exc


def to_yaml(r: Routine) -> str:
    """Writes the routine in the minimal YAML that miniyaml can read."""
    def v(x):
        if isinstance(x, bool):
            return "true" if x else "false"
        if isinstance(x, (int, float)):
            return str(x)
        return '"' + str(x).replace('"', "'") + '"'
    out = [f"name: {v(r.name)}", "phrases: [" + ", ".join(v(f) for f in r.phrases) + "]",
           f"mode_simulation: {v(r.mode_simulation)}", "steps:"]
    for p in r.steps:
        out.append(f"  - action: {p.action}")
        if p.parameters:
            out.append("    parameters: {" + ", ".join(f"{k}: {v(x)}" for k, x in p.parameters.items()) + "}")
        out.append(f"    reversible: {v(p.reversible)}")
        if p.confirm:
            out.append("    confirm: true")
    return "\n".join(out) + "\n"


class Routines:
    """Routines folder (80-White/routines)."""

    def __init__(self, folder: Path):
        self.folder = Path(folder)

    def all_of(self) -> tuple[list[Routine], dict[str, str]]:
        """Valid routines, and errors by file (a broken one does not take down the rest)."""
        ok, errors = [], {}
        if self.folder.is_dir():
            for f in sorted(self.folder.glob("*.yaml")):
                try:
                    ok.append(read(f.read_text(encoding="utf-8")))
                except (ValueError, OSError) as exc:
                    errors[f.name] = str(exc)
        return ok, errors

    def search(self, text: str) -> Routine | None:
        t = normalize(text)
        for r in self.all_of()[0]:
            if t == normalize(r.name) or t in {normalize(f) for f in r.phrases}:
                return r
        return None

    def save(self, r: Routine) -> Path:
        self.folder.mkdir(parents=True, exist_ok=True)
        path = (self.folder / f"{name_file(r.name)}.yaml").resolve()
        if not path.is_relative_to(self.folder.resolve()):
            raise ValueError("invalid path")
        path.write_text(to_yaml(r), encoding="utf-8")
        return path


Runner = Callable[[str, dict], "tuple[bool, str, bool]"]  # -> (ok, text, pending_confirmation)


def run(r: Routine, runner: Runner | None, note: Callable[..., None] | None = None,
             *, simulate: bool | None = None) -> ResultRoutine:
    """Runs the routine step by step. Stops at the first failure or pending confirmation.

    `simulate` None uses the routine's own `mode_simulation`. In simulation the runner
    is not called: it only tells what it would do.
    """
    sim = r.mode_simulation if simulate is None else simulate
    lines = [f'Routine "{r.name}"' + (" (simulation: I touch nothing)" if sim else "")]
    for i, p in enumerate(r.steps, 1):
        label = f"{i}. {p.action}" + (f" {p.parameters}" if p.parameters else "")
        if p.action not in ACTIONS:  # extra defence in case someone builds the routine by hand
            lines.append(f"{label}: not allowed")
            return ResultRoutine(False, sim, lines, i, "action not allowed")
        if sim:
            extra = " (would ask for confirmation)" if p.asks_confirmation else ""
            lines.append(f"{label}: I would do this{extra}")
            if note:
                note(f"routine {r.name}: {p.action} (trial)", p.parameters, "simulated", True)
            continue
        if runner is None:
            return ResultRoutine(False, sim, lines + [f"{label}: no runner"], i, "no runner")
        try:
            ok, text, pending = runner(p.action, p.parameters)
        except Exception as exc:
            ok, text, pending = False, f"error: {exc}", False
        if note:
            note(f"routine {r.name}: {p.action}", p.parameters, text, ok)
        if pending:
            lines.append(f"{label}: waiting for your confirmation. I stop here.")
            return ResultRoutine(False, sim, lines, i, "pending confirmation")
        if not ok:
            lines.append(f"{label}: failed ({text}). I stop here.")
            return ResultRoutine(False, sim, lines, i, text)
        lines.append(f"{label}: done")
    lines.append("Routine complete.")
    return ResultRoutine(True, sim, lines)
