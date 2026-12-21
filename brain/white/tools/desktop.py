"""Desktop application (apps/desktop): opening windows on the user's PC.

The brain opens nothing by itself: it returns `data["window"]` and whoever listens draws
it. The desktop application opens its own window (on the free monitor); without it the
web panel changes tab.
"""

from .base import Result, tool

# Panel views (tabs) and sections of the "assistant" view (ids of panel/index.html).
VIEWS = {
    "workshop": ("workshop", "", "the 3D workshop"),
    "asistente": ("asistente", "", "the panel"),
    "chat": ("asistente", "", "the panel"),
    "log": ("log", "", "the log"),
    "settings": ("settings", "", "the settings"),
    "tasks": ("asistente", "tasks", "the tasks"),
    "reminders": ("asistente", "reminders", "the reminders"),
    "machines": ("asistente", "machines", "the machines"),
    "network": ("asistente", "network", "the network"),
    "devices": ("asistente", "devices", "the network devices"),
    "pending_items": ("asistente", "pending_items", "what is pending"),
    "spending": ("asistente", "spending", "the spending"),
}


@tool(
    "open_window",
    "Opens on the user's PC a window of White's desktop application, on the free "
    "monitor: a panel view (workshop, tasks, reminders, machines, network, log, settings) or an "
    "application by its name (the desktop application knows which ones there are). It never opens browser tabs.",
    parameters={
        "what": {"type": "string", "description": 'panel view (workshop, tasks...) or "app"'},
        "name": {"type": "string", "description": "name of the application if what=app"},
    },
    required=["what"],
)
def open_window(ctx, params) -> Result:
    what = str(params.get("what", "")).strip().lower()
    if what == "app":
        name = str(params.get("name", "")).strip()
        if not name:
            return Result("Which application do you want me to open?", ok=False)
        return Result(f"Abro {name}.", {"window": {"app": name, "monitor": "free"}})
    if what not in VIEWS:
        return Result(f"I don't know how to open \"{what}\". I can open: " + ", ".join(sorted(VIEWS)) + ".", ok=False)
    view, section, title = VIEWS[what]
    return Result(f"Opening {title} on the other monitor.",
                     {"window": {"view": view, "section": section, "title": title, "monitor": "free"}})
