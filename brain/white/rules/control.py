"""Confirming, undoing, unfinished work, the job queue and White's own state."""

from __future__ import annotations

from .base import Answer, Context, only_admin, rule, use


def _yes(ctx: Context, _m) -> Answer:
    p = ctx.white.pending_items.last_opened()
    if not p:
        return Answer("There is nothing waiting for confirmation.", "yes")
    res = ctx.white.confirm(p["id"], ctx.who, ctx.channel)
    fresh = res.data.get("pending")  # after a dry run, the real action waits for another "yes"
    return Answer(res.text, "yes", pending_items=[fresh] if fresh else [], data=res.data)


def _no(ctx: Context, _m) -> Answer:
    p = ctx.white.pending_items.last_opened()
    if not p:
        return Answer("There is nothing pending to cancel.", "no")
    return Answer(ctx.white.cancel(p["id"], ctx.who, ctx.channel).text, "no")


def _half_done(ctx: Context, _m) -> Answer:
    from ..long_tasks import text_status
    t = ctx.white.long_tasks.interrupted()
    if not t:
        return Answer("Nothing was left half done.", "half_done")
    return Answer(text_status(t), "half_done", data={"task_long": t})


def _forget_task(ctx: Context, _m) -> Answer:
    refusal = only_admin(ctx, "forget_task")
    if refusal:
        return refusal
    t = ctx.white.long_tasks.abandon()
    if not t:
        return Answer("Nothing was left half done.", "forget_task")
    ctx.white.log.note("abandon_task", ctx.who, ctx.channel, {"task": t["id"]}, t["text"][:200])
    return Answer(f"Forgotten: \"{t['text'][:80]}\". What was done stays as it is.", "forget_task")


def _cancel_job(ctx: Context, m) -> Answer:
    """"cancel the job" (the last active one) or "cancel job 3"."""
    refusal = only_admin(ctx, "cancel_job")
    if refusal:
        return refusal
    n = m["n"] or ""
    ctx.white.log.note("cancel_job", ctx.who, ctx.channel, {"id": n}, ctx.original)
    return use(ctx, "cancel_job", "cancel_job", {"id": int(n)} if n else {})


def _resume_job(ctx: Context, m) -> Answer:
    """"resume job 3": queues an interrupted job again."""
    refusal = only_admin(ctx, "resume_job")
    if refusal:
        return refusal
    queue = getattr(ctx.white, "jobs", None)
    if queue is None:
        return Answer("The job queue is not active.", "resume_job")
    ctx.white.log.note("resume_job", ctx.who, ctx.channel, {"id": m["n"]}, ctx.original)
    _ok, message = queue.resume(int(m["n"]))
    return Answer(message, "resume_job")


def _status(name: str, status: str):
    return lambda ctx, _m: use(ctx, "change_status", name, {"status": status})


TASKS = [
    rule("half_done", r"^what (was|is|did you leave|were you) (left )?(half done|halfway|unfinished|in the middle of)$"
                      r"|^is (there )?anything (left )?(half done|unfinished)$|^where did you (leave off|stop)$", _half_done),
    rule("forget_task", r"^(forget|drop|abandon|discard) (about )?(that task|the (last |previous )?task|"
                        r"what you were doing)$", _forget_task),
    rule("undo", r"^(undo|revert)( that| it| this| the last (action|thing|one))?$|^go back$", "undo_last"),
]

JOBS = [
    rule("cancel_job", r"^(cancel|stop|abort) (the |that |this )?job( (no |number )?(?P<n>\d+))?$", _cancel_job),
    rule("resume_job", r"^resume (the )?job (no |number )?(?P<n>\d+)$", _resume_job),
    rule("list_jobs", r"^(what|which) jobs (are there|do i have|are running)$|^(list|show)( me)?( the| my)? jobs$"
                      r"|^how are the jobs( going)?$", "list_jobs"),
]

CONFIRM = [
    rule("yes", r"^(yes|yeah|yep|confirm|confirmed|go ahead|do it|ok|okay|sure)$", _yes),
    rule("no", r"^(no|nope|cancel|never mind|nevermind|forget it|leave it|dont)$", _no),
]

# White's own states (states.py).
STATES = [
    rule("status_turn_off", r"^(turn yourself off|switch yourself off|shut yourself down|power off mode)( completely)?$",
         "turn_off_white"),
    rule("status_turn_on", r"^(turn yourself on|switch yourself on|power on mode)$", _status("status_turn_on", "on")),
    rule("status_wake", r"^(wake up|turn yourself on|awake mode|normal mode|(leave|exit) (night|sleep|idle) mode)$",
         _status("status_wake", "on")),
    rule("status_idle", r"^((night|sleep|idle) mode|go to sleep|(enter|go into) (night|sleep|idle) mode)$",
         _status("status_idle", "idle")),
]

SELF_EDIT = [
    rule("code_undo", r"^undo (the last change (of|to) your code|your last change)$", "undo_last_change"),
    rule("code_approve", r"^approved (?P<id>\d{14})$",
         lambda ctx, m: use(ctx, "approve_change", "code_approve", {"id": m["id"], "word": "approved"})),
]
