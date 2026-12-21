"""Monitores: dónde va la ventana mini y en qué monitor se abre cada ventana nueva.

Funciones puras (sin pywebview) para poder probarlas en el TrueNAS. Una pantalla es
un dict {x, y, ancho, alto}; la primera de la lista es la principal.

Hoy «libre» quiere decir «un monitor donde no está la ventana mini ni otra ventana
de White». Más adelante, `ocupados` podrá llegar también del vigía de pantalla
(qué monitor tiene la ventana activa del usuario), sin cambiar el resto.
"""

from __future__ import annotations


def screen(x=0, y=0, width=1920, height=1080) -> dict:
    return {"x": int(x), "y": int(y), "width": int(width), "height": int(height)}


def monitor_of(px: int, py: int, screens: list[dict]) -> int:
    """Índice del monitor que contiene el punto (o el más cercano)."""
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
    """El monitor donde abrir una ventana nueva.

    1. El preferido (de escritorio.ini), si existe.
    2. El primero que no esté ocupado (por la mini o por otra ventana de White).
    3. Si todos lo están, el menos ocupado; con un solo monitor, ese.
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
    """«Llévalo al otro monitor»: el siguiente, dando la vuelta."""
    return (current + 1) % len(screens) if screens else 0


def sides(screens: list[dict]) -> tuple[int, int]:
    """(monitor de la izquierda, monitor de la derecha) según su posición. Con uno solo, (0, 0)."""
    if not screens:
        return 0, 0
    command = sorted(range(len(screens)), key=lambda i: (screens[i]["x"], screens[i]["y"]))
    return command[0], command[-1]


def half(p: dict, side: str) -> tuple[int, int, int, int]:
    """Medio monitor (para dos talleres en una sola pantalla): (x, y, ancho, alto)."""
    width = p["width"] // 2
    x = p["x"] + (width if side == "der" else 0)
    return x, p["y"], width, p["height"] - 48


def rect_centered(p: dict, fraction: float = 0.85) -> tuple[int, int, int, int]:
    """Ventana centrada en el monitor, a una fracción de su tamaño: (x, y, ancho, alto)."""
    width, height = int(p["width"] * fraction), int(p["height"] * fraction)
    return p["x"] + (p["width"] - width) // 2, p["y"] + (p["height"] - height) // 2, width, height


def corner_mini(p: dict, width: int, height: int, margin: int = 24, bar: int = 56) -> tuple[int, int]:
    """Abajo a la derecha del monitor, sin tapar la barra de tareas."""
    return p["x"] + p["width"] - width - margin, p["y"] + p["height"] - height - margin - bar
