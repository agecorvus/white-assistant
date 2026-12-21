"""Monitors: where the small window goes and on which monitor each new window opens.

Pure functions (no pywebview) so that they can be tested anywhere. A screen is a dict
{x, y, width, height}; the first one in the list is the main one.

A "free" monitor is one without the small window or another White window.
"""

from __future__ import annotations


def screen(x=0, y=0, width=1920, height=1080) -> dict:
    return {"x": int(x), "y": int(y), "width": int(width), "height": int(height)}


def monitor_of(px: int, py: int, screens: list[dict]) -> int:
    """Index of the monitor that contains the point (or the closest one)."""
    best, distance = 0, None
    for i, p in enumerate(screens):
        if p["x"] <= px < p["x"] + p["width"] and p["y"] <= py < p["y"] + p["height"]:
            return i
        cx, cy = p["x"] + p["width"] / 2, p["y"] + p["height"] / 2
        d = (cx - px) ** 2 + (cy - py) ** 2
        if distance is None or d < distance:
            best, distance = i, d
    return best


def choose_free(screens: list[dict], busy: list[int], preferred: int | None = None) -> int:
    """The monitor on which to open a new window.

    1. The preferred one (from desktop.ini), if it exists.
    2. The first one that isn't busy (with the small window or another White window).
    3. If all are, the least busy; with a single monitor, that one.
    """
    if not screens:
        return 0
    if preferred is not None and 0 <= preferred < len(screens):
        return preferred
    for i in range(len(screens)):
        if i not in busy:
            return i
    return min(range(len(screens)), key=lambda i: (busy.count(i), i))


def other_monitor(current: int, screens: list[dict]) -> int:
    """"Move it to the other monitor": the next one, wrapping around."""
    return (current + 1) % len(screens) if screens else 0


def sides(screens: list[dict]) -> tuple[int, int]:
    """(left monitor, right monitor) by position. With a single one, (0, 0)."""
    if not screens:
        return 0, 0
    order = sorted(range(len(screens)), key=lambda i: (screens[i]["x"], screens[i]["y"]))
    return order[0], order[-1]


def half(p: dict, side: str) -> tuple[int, int, int, int]:
    """Half a monitor (for two workshops on one screen): (x, y, width, height)."""
    width = p["width"] // 2
    x = p["x"] + (width if side == "right" else 0)
    return x, p["y"], width, p["height"] - 48


def rect_centered(p: dict, fraction: float = 0.85) -> tuple[int, int, int, int]:
    """A window centred on the monitor, at a fraction of its size: (x, y, width, height)."""
    width, height = int(p["width"] * fraction), int(p["height"] * fraction)
    return p["x"] + (p["width"] - width) // 2, p["y"] + (p["height"] - height) // 2, width, height


def corner_mini(p: dict, width: int, height: int, margin: int = 24, bar: int = 56) -> tuple[int, int]:
    """Bottom right of the monitor, without covering the taskbar."""
    return p["x"] + p["width"] - width - margin, p["y"] + p["height"] - height - margin - bar
