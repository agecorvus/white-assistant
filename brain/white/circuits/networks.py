"""Shared pieces of the validator: problems, nets of joined pins and resistors."""

from __future__ import annotations

from dataclasses import dataclass

from .catalog import MODELS


@dataclass
class Problem:
    level: str           # error | warning | info
    message: str
    pins: list[str]


class ErrorAssembly(ValueError):
    """Part or pin that does not exist."""


def _ohmios(kind: str) -> float:
    """Resistor value if the part is one (extra "ohms"), otherwise 0."""
    return float(MODELS[kind].extra.get("ohmios", 0)) if kind in MODELS else 0.0


# Pin types of a part that carry a signal to or from the board.
OUTPUTS = ("output_digital", "output_analog")
INPUTS = ("signal", "input_digital", "load")


def _networks(wires: list[tuple[str, str]]) -> list[set[str]]:
    """Union of connected pins (simple union-find)."""
    parent: dict[str, str] = {}

    def root(p):
        parent.setdefault(p, p)
        while parent[p] != p:
            parent[p] = parent[parent[p]]
            p = parent[p]
        return p

    for a, b in wires:
        parent[root(a)] = root(b)
    groups: dict[str, set[str]] = {}
    for p in parent:
        groups.setdefault(root(p), set()).add(p)
    return list(groups.values())
