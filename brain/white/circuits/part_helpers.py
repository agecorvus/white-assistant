"""Voltage ranges and the shortcut used to describe catalogue parts."""

from __future__ import annotations

from .common_parts import _module

V35 = {"range_of": (3.0, 5.5)}       # modules with a regulator or that tolerate 3.3 and 5 V
V5 = {"range_of": (4.5, 5.5)}
V33 = {"range_of": (2.7, 3.6)}
COMMAND = " Careful: the pin order changes between makers; check yours."


def _s(kind, name, tam, color, pins, cat, function, alias, voltage=(3.3, 5.0), consumption=None, desc="", **more):
    """Shortcut to avoid repeating the field names."""
    return _module(kind, name, tam, color, pins, category=cat, function=function, alias=tuple(alias),
                   voltage=tuple(voltage), consumption_ma=consumption, description=desc, **more)
