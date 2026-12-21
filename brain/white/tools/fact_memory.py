"""What White learns about the user: "remember that...", "what do you know about me?", "forget that"."""

from .base import Result, tool

WITHOUT_MEMORY = Result("The fact memory is not active.", ok=False)


@tool("remember", 'Remembers something about the user for good ("remember that my sister is called Ana"). '
             "Sensitive things (passwords, banks...) are only saved with the user's express permission.",
             parameters={"text": {"type": "string", "description": "The fact, in one sentence."},
                         "permission": {"type": "boolean",
                                     "description": 'true only if the user said "with permission" for something sensitive.'}},
             required=["text"], control=True)
def remember(ctx, params) -> Result:
    if not ctx.facts:
        return WITHOUT_MEMORY
    ok, msg = ctx.facts.remember(str(params["text"]), ctx.channel, bool(params.get("permission")))
    return Result(msg, ok=ok)


@tool("known_facts", 'Says what White has learned about the user ("what do you know about me?").')
def known_facts(ctx, params) -> Result:
    if not ctx.facts:
        return WITHOUT_MEMORY
    return Result(ctx.facts.summary())


@tool("forget_fact", 'Forgets what White remembered about the user ("forget the thing about Ana"). '
             "Without text, forgets the last fact.",
             parameters={"what": {"type": "string", "description": "Word or phrase of the fact to forget."}},
             control=True)
def forget_fact(ctx, params) -> Result:
    if not ctx.facts:
        return WITHOUT_MEMORY
    n, texts = ctx.facts.forget(str(params.get("what") or ""))
    if not n:
        return Result("I found nothing to forget.", ok=False)
    return Result(f"Forgotten ({n}): " + "; ".join(texts))
