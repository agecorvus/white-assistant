"""What every group of routes needs."""
from __future__ import annotations

from fastapi import Depends, FastAPI, HTTPException

from ..auth import require_token
from ..config import Config
from .agent_auth import agent_dependencies


class Context:
    def __init__(self, app: FastAPI, cfg: Config):
        self.cfg = cfg
        self.white = lambda: app.state.white   # it only exists once the app has started
        self.protected = [Depends(require_token)]
        self.agent_current, self.agent_with_own_token = agent_dependencies(cfg, self.white)

    def only_control(self) -> None:
        if self.cfg.mode == "query":
            raise HTTPException(403, "From here you can only look")
