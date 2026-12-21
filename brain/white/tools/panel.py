"""Panel web."""

from .base import Result, tool


@tool("open_panel",
             "Opens White's panel in a full-screen window on the main PC.")
def open_panel(ctx, params) -> Result:
    # The desktop app does it on the PC. Without it, the address is given.
    return Result(
        f"The panel is at {ctx.cfg.url_panel}. To open it as a full-screen "
        "application use the desktop app (Settings -> Install on the PC) "
        "or the shortcut in agents/pc.",
        {"url": ctx.cfg.url_panel},
    )
