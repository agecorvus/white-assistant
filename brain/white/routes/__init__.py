"""The HTTP API, one module per topic. Each one has `add_routes(app, ctx)`."""
from __future__ import annotations

from fastapi import FastAPI

from . import agents, alerts, basics, circuits, house, media, overview, panel_config, projects, senses
from .common import Context


def add_all(app: FastAPI, ctx: Context) -> None:
    for topic in (basics, overview, panel_config, agents, house, alerts, circuits, senses, media, projects):
        topic.add_routes(app, ctx)
