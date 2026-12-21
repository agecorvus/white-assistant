"""Request bodies of the API."""
from __future__ import annotations

from pydantic import BaseModel, Field


class Assembly(BaseModel):
    parts: dict[str, str]
    wires: list[tuple[str, str]] = Field(default_factory=list, max_length=500)


class Compatibility(BaseModel):
    kind: str = Field(min_length=1, max_length=60)
    boards: list[str] = Field(default_factory=list, max_length=20)


class Event(BaseModel):
    event: str = Field(min_length=1, max_length=120)


class Know(BaseModel):
    name: str = Field(min_length=1, max_length=60)


class Report(BaseModel):
    machine: str = Field(min_length=1, max_length=40)
    report: dict
    log: dict | None = None   # {system, capacities, version}


class ResultTask(BaseModel):
    ok: bool
    output: str = Field(default="", max_length=20_000)


class Silence(BaseModel):
    minutes: int = Field(ge=0, le=24 * 60)


class PermissionTerminal(BaseModel):
    allow: bool


class ProjectNew(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    assembly: dict
    capture: str = Field(default="", max_length=5_000_000)  # data:image/png;base64,...
    note: str = Field(default="", max_length=500)


class Message(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    channel: str = Field(default="api", pattern="^(panel|telegram|voice|api)$")
    ai: str | None = Field(default=None, pattern="^(auto|gemini|quick|medium|powerful)$")  # ai_choice.py
