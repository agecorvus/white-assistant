"""Memory tools: notes, project diary, search and weekly summary.

Writing notes counts as "control" (it changes something): it is recorded in the action
log and not allowed in query mode. Reading and searching are.
"""

from datetime import timedelta

from ..config import PROVIDERS
from .base import Result, tool

WITHOUT_VAULT = Result("The Obsidian vault is not connected (WHITE_VAULT is missing).", ok=False)


@tool("jot_note", "Saves a short note in the user's Obsidian vault (\"note this down...\").",
             parameters={"text": {"type": "string", "description": "What must be noted, as is."}},
             required=["text"], control=True)
def jot_note(ctx, params) -> Result:
    if not ctx.vault:
        return WITHOUT_VAULT
    text = str(params["text"]).strip()
    if not text:
        return Result("You did not tell me what to note down.", ok=False)
    path = ctx.vault.jot(text[:2000], ctx.channel)
    return Result("Jotted.", {"note": path})


@tool("note_daily",
             "Adds an entry to a project's diary (\"today on the bot I did...\").",
             parameters={"project": {"type": "string", "description": "Short name of the project."},
                         "text": {"type": "string", "description": "What was done or decided."}},
             required=["project", "text"], control=True)
def note_daily(ctx, params) -> Result:
    if not ctx.vault:
        return WITHOUT_VAULT
    project, text = str(params["project"]).strip(), str(params["text"]).strip()
    if not project or not text:
        return Result("I need the project and what you did.", ok=False)
    name = ctx.vault.note_daily(project[:60], text[:2000])
    return Result(f'Noted in the diary of "{name}".', {"project": name})


@tool("where_was_i",
             "Says where the user was in a project, reading the last entries of its diary.",
             parameters={"project": {"type": "string"}}, required=["project"])
def where_was_i(ctx, params) -> Result:
    if not ctx.vault:
        return WITHOUT_VAULT
    project = str(params["project"]).strip()
    res = ctx.vault.latest_inputs(project)
    if res is None:
        # Without a diary: the whole vault is searched.
        chunks = ctx.vault.index.search(project, 3)
        if not chunks:
            return Result(f'I have no diary or notes about "{project}".', ok=False)
        lines = [f"· {t['note']}: {t['fragment']}" for t in chunks]
        return Result(f'I have no diary of "{project}", but your notes mention it:\n' + "\n".join(lines),
                         {"fragments": chunks})
    name, blocks = res
    if not blocks:
        return Result(f'The diary of "{name}" is empty.')
    lines = [f"{date}: " + " · ".join(inputs) for date, inputs in blocks]
    return Result(f'With "{name}" you had got to:\n' + "\n".join(lines), {"project": name})


@tool("search_notes",
             "Searches the Obsidian vault and returns short fragments (not whole notes).",
             parameters={"query": {"type": "string", "description": "Keywords."}},
             required=["query"])
def search_notes(ctx, params) -> Result:
    if not ctx.vault:
        return WITHOUT_VAULT
    chunks = ctx.vault.index.search(str(params["query"]), 5)
    if not chunks:
        return Result("I find nothing about that in your notes.")
    lines = [f"· {t['note']} › {t['section']}: {t['fragment']}" for t in chunks]
    return Result("He encontrado:\n" + "\n".join(lines), {"fragments": chunks})


def content_weekly(vault, spending):
    """Function that builds the text of a week's summary (no AI)."""
    def build(week, monday):
        sunday = monday + timedelta(days=6)
        since, until = f"{monday:%Y-%m-%d}", f"{sunday:%Y-%m-%d}"
        portions = [f"# Week {week}\n", f"From {since} to {until}. Written by White, no AI.\n"]
        daily = vault.inputs_week(monday)
        portions.append("\n## Progress in projects\n")
        if daily:
            for project, lines in daily.items():
                portions.append(f"\n### [[{project}]]\n" + "".join(f"- {l}\n" for l in lines))
        else:
            portions.append("\nYou have not told me about any progress this week.\n")
        portions.append(f"\n## Notes\n\n{vault.notes_week(monday)} notes taken.\n")
        used = spending.between(since, until)
        portions.append("\n## API spending\n\n")
        for p in PROVIDERS:
            u = used.get(p, {"usd": 0.0, "tokens": 0})
            portions.append(f"- {p}: {u['usd']:.2f} $ ({u['tokens']} tokens)\n")
        portions.append("\n## Plan for next week\n\n- \n")
        return "".join(portions)
    return build


@tool("weekly_summary",
             "Writes (or updates) this week's summary in the vault: progress, notes and API spending.",
             control=True)
def weekly_summary(ctx, params) -> Result:
    if not ctx.vault:
        return WITHOUT_VAULT
    path = ctx.vault.write_weekly(content_weekly(ctx.vault, ctx.spending), force=True)
    return Result(f"Weekly summary written to {path}.", {"note": path})
