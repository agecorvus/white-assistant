"""Two workshops at once: one per monitor (or per half), sharing parts (mixin of `App`)."""

from __future__ import annotations

import monitors

SIDES = ("workshop-left", "workshop-right")
KEYS_WORKSHOP = ("part", "exploded", "several", "alternatives", "simulation")


class Workshops:
    def _workshop_side(self, side: str, only_one: bool = True) -> dict:
        """Opens the workshop on the monitor of that side (or on its half if there is only one)."""
        screens = self._screens()
        left, right = monitors.sides(screens)
        index = left if side == "left" else right
        rect = monitors.half(screens[index], side) if left == right else None
        key = f"workshop-{side}"
        r = self._window(key, f"White · {side.capitalize()} workshop",
                         self.proxy.url_input(f"/?view=workshop&window={key}"), monitor=index, rect=rect)
        if r.get("ok") and not r.get("text") and only_one:
            r["text"] = f"{side.capitalize()} workshop open."
        return r

    def two_workshops(self) -> dict:
        a = self._workshop_side("left", False)
        b = self._workshop_side("right", False)
        if not (a.get("ok") and b.get("ok")):
            return {"ok": False, "text": a.get("text") or b.get("text") or "I couldn't open the workshops."}
        where = "one on each half of the screen" if len(self._screens()) < 2 else "one on each monitor"
        return {"ok": True, "text": f'Two workshops, {where}. Say "pass it to the other workshop" to move the selected part.'}

    def spotlight(self, window: str) -> dict:
        """A window says the user is working in it: orders go to that one."""
        if window in self.windows:
            self.last = window
        return {"ok": True}

    def pass_on_parts(self, everything: bool = False) -> dict:
        """Sends the selected part of the workshop in use to the other one (or, when merging,
        brings every part of the other one here)."""
        if not all(k in self.windows for k in SIDES):
            return {"ok": False, "text": 'I need both workshops open: say "open two workshops".'}
        origin = self.last if self.last in SIDES else SIDES[0]
        target = SIDES[1] if origin == SIDES[0] else SIDES[0]
        if everything:
            origin, target = target, origin
        self.proxy.to_mailbox(origin, {"kind": "send", "to": target, "everything": everything})
        side = target.removeprefix("workshop-")
        return {"ok": True, "text": f"Everything goes to the {side} workshop." if everything else f"To the {side} workshop."}

    def _to_workshop(self, data: dict) -> None:
        """Parts and exploded views asked for from the mini window go to the workshop in use."""
        command = {k: data[k] for k in KEYS_WORKSHOP if data.get(k)}
        if not command:
            return
        key = self.last if self.last and self.last.startswith("workshop") and self.last in self.windows else None
        if key is None:
            key = next((k for k in ("workshop", *SIDES) if k in self.windows), None)
        if key is None:
            key = SIDES[0]
            self._workshop_side("left")
        self.proxy.to_mailbox(key, {"kind": "command_workshop", "data": command})
