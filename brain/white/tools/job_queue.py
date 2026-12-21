"""Job queue tools: queue, cancel and list.

Every new job is born as a simulation: its steps touch nothing real until the user
expressly activates it.
"""
from .base import Result, tool

WITHOUT_QUEUE = Result("The job queue is not active.", ok=False)


@tool(
    "enqueue_job",
    "Queues a job with several steps (stored in the database, it can be "
    "resumed and cancelled). It always starts as a simulation.",
    parameters={
        "text": {"type": "string", "description": "What the job does, in one sentence."},
        "steps": {
            "type": "array",
            "description": 'List of steps: each one with "tool" and "params".',
            "items": {"type": "object"},
        },
        "limit_seg": {"type": "number", "description": "Maximum time in seconds (600 by default)."},
        "limit_spending": {"type": "number", "description": "Maximum spending in dollars (1 by default)."},
    },
    required=["text", "steps"],
    control=True,
)
def enqueue_job(ctx, params) -> Result:
    if not ctx.jobs:
        return WITHOUT_QUEUE
    try:
        id_ = ctx.jobs.enqueue(
            str(params.get("text", "")).strip() or "unnamed job",
            list(params.get("steps") or []),
            getattr(ctx, "who", "") or "",
            getattr(ctx, "channel", "") or "",
            float(params.get("limit_seg") or 600),
            float(params.get("limit_spending") or 1.0),
            simulation=True,
        )
    except ValueError as e:
        return Result(f"I could not queue the job: {e}", ok=False)
    return Result(f"Job #{id_} queued (as a simulation).", data={"id": id_})


@tool(
    "cancel_job",
    "Cancels a queued job (the last active one if no number is given).",
    parameters={"id": {"type": "integer", "description": "Number of the job (optional)."}},
    control=True,
)
def cancel_job(ctx, params) -> Result:
    if not ctx.jobs:
        return WITHOUT_QUEUE
    id_ = params.get("id")
    ok, msg = ctx.jobs.cancel(int(id_) if id_ else None)
    return Result(msg, ok=ok)


@tool("list_jobs", "Says which jobs are in the queue and how they are going.")
def list_jobs(ctx, params) -> Result:
    if not ctx.jobs:
        return WITHOUT_QUEUE
    return Result(ctx.jobs.text_status())
