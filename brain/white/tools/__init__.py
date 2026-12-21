"""Tools package: imports every module so that they register themselves."""

import importlib
import pkgutil

from .base import LOG, Tool, Result, tool  # noqa: F401


def load_all_of() -> dict[str, Tool]:
    for module in pkgutil.iter_modules(__path__):
        if module.name != "base":
            importlib.import_module(f"{__name__}.{module.name}")
    return LOG
