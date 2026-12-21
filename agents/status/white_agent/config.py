"""Reads the KEY=value configuration file."""

from __future__ import annotations


def read_config(path: str) -> dict:
    cfg = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, _, value = line.partition("=")
                cfg[key.strip()] = value.strip().strip('"').strip("'")
    return cfg


def listing(text: str) -> list[str]:
    return [t.strip() for t in (text or "").split(",") if t.strip()]
