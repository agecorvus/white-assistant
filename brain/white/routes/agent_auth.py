"""Who is calling: an agent's token and, when configured, its HMAC signature."""
from __future__ import annotations

from fastapi import Depends, HTTPException, Request

from ..auth import note_denied, extract_token
from ..signature import Verifier


def agent_dependencies(cfg, white):
    """Returns the two FastAPI dependencies: any agent, and an agent with its own token."""

    verifier = Verifier()

    async def signature_agent(request: Request) -> None:
        """HMAC signature with a 60 s window. Without headers it is only demanded if AGENT_SIGNATURE_MANDATORY."""
        stamp, signature = request.headers.get("x-stamp"), request.headers.get("x-signature")
        if not stamp and not signature:
            if cfg.signature_mandatory:
                note_denied(request, "agent request without a signature")
                raise HTTPException(401, "The request signature is missing")
            return
        reason = verifier.check(extract_token(request), stamp or "", signature or "", request.method,
                                       request.url.path, await request.body())
        if reason:
            note_denied(request, f"agent signature rejected: {reason}")
            raise HTTPException(401, f"Signature rejected: {reason}")

    def agent_current(request: Request, _signature: None = Depends(signature_agent)) -> str:
        """Machine that owns the agent's token, or "*" if it uses the common one."""
        who = white().fleet.identify(extract_token(request), cfg.agent_token)
        if not who:
            note_denied(request, "invalid agent token")
            raise HTTPException(401, "Invalid agent token", headers={"WWW-Authenticate": "Bearer"})
        if cfg.mode == "query":
            note_denied(request, "agent on the query brain", 403)
            raise HTTPException(403, "Agents go to the main brain, not to the query one")
        return who

    def agent_with_own_token(request: Request) -> str:
        who = agent_current(request)
        if who == "*":
            raise HTTPException(403, "To receive tasks the agent needs its own token")
        return who

    return agent_current, agent_with_own_token
