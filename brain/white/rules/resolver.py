"""The ordered list of rules and the function that picks one.

The order matters: the first rule that matches (and does not return None) answers.
"""

from __future__ import annotations

import re

from . import chat, control, desktop, eyes, flipper, information, machines, notes, workshop
from .base import Answer, Context, Rule, clean, use

RULES: list[Rule] = [
    *eyes.CAMERA,
    *notes.REMINDERS,
    *control.TASKS,
    *information.REPORT,
    *notes.FACTS,
    *control.JOBS,
    *notes.NOTES,
    *information.SEARCH,
    *notes.WEEKLY,
    *control.CONFIRM,
    *information.SPENDING,
    *machines.NETWORK,
    *machines.CHANGES,
    *information.ALERTS,
    *machines.STATUS,
    *information.CLOCK,
    *workshop.PANEL,
    *workshop.PROJECTS,
    *eyes.SCREEN,
    *control.STATES,
    *workshop.SELECTED,
    *workshop.EXPLODED,
    *workshop.MODELS,
    *flipper.RULES,
    *notes.FILES,
    *information.DAY,
    *workshop.BUILD,
    *chat.RULES,
    *control.SELF_EDIT,
    *chat.HELP,
    *desktop.RULES,
]

# "Simulate how a rover is assembled": that is for the AI and its `simulate_assembly` tool,
# not for the rules about a single part or a guide.
_SIMULATE = re.compile(r"\b(simulate|simulation|assembly|how (is|are|do i|do you) (a |an |the )?.*\b(assembled?|built|build))\b"
                       r"|\b(assemble|build)\b.*\b(simulation|step by step)\b")


def is_simulation(text: str) -> bool:
    """True for "simulate it" or "how do I build ...", except the Flipper, which has its own rule."""
    return bool(_SIMULATE.search(text)) and "flipper" not in text


def resolve(text: str, ctx: Context) -> Answer | None:
    ctx.original = text
    order = clean(text)
    listing = _compound(order, ctx, only_listing=True)   # "I want a servo and a led" goes before the rule of one part
    if listing is not None:
        return listing
    simulation = is_simulation(order)
    for rule in RULES:
        if simulation and rule.name in ("part", "guide"):
            continue
        m = rule.pattern.search(order)
        if m:
            r = rule.action(ctx, m)
            if r is None:  # the rule looked and it was not for it
                continue
            return r if isinstance(r, Answer) else Answer(text=r, rule=rule.name)
    return _compound(order, ctx)


# "remove that part and add a led": two workshop orders in one sentence. It is only cut if a
# workshop rule understands ALL the portions; otherwise the whole sentence goes on.
_VERBS = r"put|add|place|bring|remove|delete|erase|enlarge|shrink|rotate|turn|isolate|show|make|move|hide|focus"
_CUT = re.compile(rf"\s*(?:,|;|\s+and then|\s+and|\s+then)\s+(?=(?:{_VERBS})\b)")
_LISTING = re.compile(r"^(?:put|add|place|bring|give me|get me|i need|i want)(?: in the workshop)? (?P<r>.+)$")
_ITEM = r"(?=(?:a|an|the|something)\s)"


def _portions(order: str, only_listing: bool) -> tuple[list[str], bool]:
    portions = [] if only_listing else [p.strip() for p in _CUT.split(order) if p.strip()]
    listing = _LISTING.match(order)
    if listing and len(portions) < 2:
        # "I want a servo and a led": a list of parts with one verb at the beginning.
        chunks = [t.strip() for t in re.split(rf"\s+and\s+{_ITEM}|\s*,\s*{_ITEM}|\s+(?=(?:a|an)\s)", listing["r"]) if t.strip()]
        if 2 <= len(chunks) <= 4:
            return [f"i need {t}" if t.startswith("something") else f"add {t}" for t in chunks], True
    return portions, False


def _workshop_order(portion: str, ctx: Context) -> Answer | None:
    ctx.original = portion
    for rule in RULES:
        if rule.name != "part" and not rule.name.startswith(("exploded", "workshop_")):
            continue
        m = rule.pattern.search(portion)
        r = rule.action(ctx, m) if m else None
        if r is not None:
            return r
    return None


def _compound(order: str, ctx: Context, only_listing: bool = False) -> Answer | None:
    portions, listing = _portions(order, only_listing)
    if not 2 <= len(portions) <= 4:
        return None
    previous, completed = ctx.original, []
    try:
        for portion in portions:
            r = _workshop_order(portion, ctx)
            alternatives = r.data.get("alternatives") if r else None
            if alternatives and listing:
                # In a list, when several parts would do, the first one is taken.
                r = use(ctx, "put_part", "part", {"part": alternatives[0]["kind"]})
                r.text += " (I picked that one; tell me if you prefer another.)"
            if r is None or not (r.data.get("exploded") or r.data.get("part")):
                return None
            completed.append(r)
    finally:
        ctx.original = previous
    return Answer(text=" ".join(r.text for r in completed), rule="workshop_several",
                  pending_items=[p for r in completed for p in r.pending_items],
                  data={"several": [r.data for r in completed]})
