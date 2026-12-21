"""Workshop projects stored in the Obsidian vault.

Each project is a folder in `80-White/Workshop projects/<Name>/`:

    <Name>.md             readable note: screenshot, parts, connections, verdict and code
    capture.png           last screenshot of the 3D workshop (if the panel sends one)
    versions/YYYYMMDD-HHMMSS.json   every save, complete (history)
    versions/YYYYMMDD-HHMMSS.png    its screenshot

Nothing is ever deleted: saving again adds a version and rebuilds the note. The
verdict and the code are worked out by the brain (it does not trust what the
panel sends), with the usual simulator and generator.
"""

from __future__ import annotations

import base64
import json
import re
import threading
from datetime import datetime
from pathlib import Path

from . import circuits
from .memory import key_project, name_file

FOLDER = "Workshop projects"
MAX_PARTS = 60
MAX_WIRES = 200
MAX_CAPTURE = 3 * 1024 * 1024  # bytes of the PNG image
RE_VERSION = re.compile(r"^\d{8}-\d{6}$")


class ErrorProject(ValueError):
    pass


def _number(v, default=0.0) -> float:
    try:
        n = float(v)
    except (TypeError, ValueError):
        return default
    return n if abs(n) < 1000 else default


def clean_assembly(m: dict) -> dict:
    """Panel assembly -> fixed shape, with catalogue parts and sane numbers.

    Input: {"parts": {id: {"kind", "pos": [x,y,z], "rotation": rad, "scale": n}}, "wires": [[a, b, color?]]}
    (it also accepts {id: "kind"}, the short form used by the simulator).
    """
    if not isinstance(m, dict):
        raise ErrorProject("The assembly must be an object")
    parts_in = m.get("parts") or {}
    if not isinstance(parts_in, dict) or not parts_in:
        raise ErrorProject("The assembly is empty: add a part before saving it")
    if len(parts_in) > MAX_PARTS:
        raise ErrorProject(f"Too many parts (maximum {MAX_PARTS})")
    parts = {}
    for id_, p in parts_in.items():
        if not re.fullmatch(r"[a-z0-9_]{1,50}", str(id_)):
            raise ErrorProject(f"Odd part identifier: {id_}")
        p = {"kind": p} if isinstance(p, str) else (p or {})
        kind = p.get("kind")
        if kind not in circuits.MODELS:
            raise ErrorProject(f"I don't know the part \"{kind}\"")
        pos = p.get("pos") or [0, 0, 0]
        pos = [round(_number(v), 3) for v in (list(pos) + [0, 0, 0])[:3]]
        parts[id_] = {"kind": kind, "pos": pos, "turn": round(_number(p.get("turn")), 4),
                       "scale": round(min(3.0, max(0.5, _number(p.get("scale"), 1.0))), 3)}
    wires = []
    for c in (m.get("wires") or [])[:MAX_WIRES]:
        if not isinstance(c, (list, tuple)) or len(c) < 2:
            raise ErrorProject('Each wire is two pins "part.pin"')
        a, b = str(c[0]), str(c[1])
        for ref in (a, b):
            if ref.split(".")[0] not in parts:
                raise ErrorProject(f"The wire goes to a part that is not there: {ref}")
        color = str(c[2]) if len(c) > 2 and re.fullmatch(r"#[0-9a-fA-F]{6}", str(c[2])) else "#00e5ff"
        wires.append([a, b, color])
    return {"parts": parts, "wires": wires}


def for_simulation(m: dict) -> tuple[dict, list[tuple[str, str]]]:
    return {i: p["kind"] for i, p in m["parts"].items()}, [(a, b) for a, b, *_ in m["wires"]]


class Projects:
    def __init__(self, own: Path, clock=datetime.now):
        """`own` is White's folder in the vault (80-White)."""
        self.own = own
        self.root = own / FOLDER
        self.clock = clock
        self._lock = threading.Lock()

    # ---------- paths ----------

    def _folders(self) -> dict[str, Path]:
        if not self.root.is_dir():
            return {}
        return {d.name: d for d in self.root.iterdir() if d.is_dir() and (d / "versions").is_dir()}

    def search(self, name: str) -> str | None:
        """Folder name of a project from the way the user says it."""
        folders = self._folders()
        if name in folders:
            return name
        key = key_project(name)
        if not key:
            return None
        by_key = {key_project(n): n for n in folders}
        if key in by_key:
            return by_key[key]
        similar = [n for k, n in by_key.items() if k.startswith(key) or key in k]
        return similar[0] if len(similar) == 1 else None

    def _inside(self, path: Path) -> Path:
        path = path.resolve()
        if not path.is_relative_to(self.own.resolve()):  # extra defence
            raise PermissionError("I only write in my own folder of the vault")
        return path

    # ---------- reading ----------

    def versions(self, folder: str) -> list[dict]:
        d = self._folders().get(folder)
        if not d:
            return []
        output = []
        for f in sorted((d / "versions").glob("*.json"), reverse=True):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            output.append({"version": f.stem, "date": data.get("date", ""), "note": data.get("note", ""),
                           "status": data.get("verdict", {}).get("status", ""),
                           "capture": (d / "versions" / f"{f.stem}.png").exists()})
        return output

    def list_all(self) -> list[dict]:
        listing = []
        for name in self._folders():
            v = self.versions(name)
            if v:
                listing.append({"name": name, "updated": v[0]["date"], "versions": len(v),
                              "status": v[0]["status"]})
        return sorted(listing, key=lambda p: p["updated"], reverse=True)

    def load(self, folder: str, version: str | None = None) -> dict:
        d = self._folders().get(folder)
        if not d:
            raise KeyError(f"I don't have the project \"{folder}\"")
        if version:
            if not RE_VERSION.fullmatch(version):
                raise KeyError("Oddly formatted version")
            f = d / "versions" / f"{version}.json"
        else:
            fs = sorted((d / "versions").glob("*.json"))
            f = fs[-1] if fs else d / "nothing"
        if not f.exists():
            raise KeyError("That version does not exist")
        data = json.loads(f.read_text(encoding="utf-8"))
        data["version"] = f.stem
        data["versions"] = self.versions(folder)
        return data

    def capture(self, folder: str, version: str | None = None) -> Path | None:
        d = self._folders().get(folder)
        if not d:
            return None
        if version and RE_VERSION.fullmatch(version):
            f = d / "versions" / f"{version}.png"
        else:
            f = d / "capture.png"
        return f if f.exists() else None

    # ---------- writing ----------

    def save(self, name: str, assembly: dict, capture_b64: str = "", note: str = "") -> dict:
        """Saves a new version and rebuilds the note. Returns folder, version and verdict."""
        # No leading dots: Obsidian hides ".something" folders.
        name = name_file((name or "").strip()).lstrip(". ")
        if not name or name == "Untitled":
            raise ErrorProject("Give the project a name")
        m = clean_assembly(assembly)
        parts, wires = for_simulation(m)
        try:
            verdict = circuits.validate(parts, wires)
        except circuits.ErrorAssembly as exc:  # a pin that does not exist, etc.
            raise ErrorProject(str(exc)) from exc
        try:
            code = circuits.generate_code(parts, wires)
        except circuits.ErrorAssembly as exc:
            code = {"code": "", "notes": [str(exc)], "board": ""}
        png = b""
        if capture_b64:
            data = capture_b64.split(",", 1)[-1]  # removes "data:image/png;base64,"
            try:
                png = base64.b64decode(data, validate=True)
            except ValueError as exc:
                raise ErrorProject("The screenshot is not a valid image") from exc
            if len(png) > MAX_CAPTURE or not png.startswith(b"\x89PNG"):
                raise ErrorProject("The screenshot must be a PNG smaller than 3 MB")

        with self._lock:
            folder = self.search(name) or name
            d = self._inside(self.root / folder)
            (d / "versions").mkdir(parents=True, exist_ok=True)
            now = self.clock()
            version = now.strftime("%Y%m%d-%H%M%S")
            while (d / "versions" / f"{version}.json").exists():  # two saves in the same second
                version = version[:-2] + f"{int(version[-2:]) + 1:02d}"
            log = {"name": folder, "date": now.isoformat(timespec="seconds"),
                        "note": (note or "").strip()[:500], "assembly": m,
                        "verdict": {k: verdict.get(k) for k in ("status", "problems", "currents")},
                        "code": code}
            (d / "versions" / f"{version}.json").write_text(
                json.dumps(log, ensure_ascii=False, indent=1), encoding="utf-8")
            if png:
                (d / "versions" / f"{version}.png").write_bytes(png)
                (d / "capture.png").write_bytes(png)
            (d / f"{folder}.md").write_text(self._note(folder, log, bool(png) or (d / "capture.png").exists()),
                                             encoding="utf-8")
        return {"name": folder, "version": version, "status": verdict["status"],
                "path": str(Path(FOLDER) / folder / f"{folder}.md")}

    def _note(self, folder: str, r: dict, has_capture: bool) -> str:
        """Obsidian note, readable by hand. Rebuilt whole on every save."""
        m, v, c = r["assembly"], r["verdict"], r["code"]
        history = self.versions(folder)
        lines = [
            "---", "type: workshop-project", f"updated: {r['date']}", f"status: {v['status']}",
            f"versions: {len(history)}", "---", "", f"# {folder}", "",
            "A project from White's 3D workshop. To open it in the panel: \"open the project "
            f'{folder}". This note is rebuilt on every save; the full history is in `versions/`.', "",
        ]
        if has_capture:
            lines += ["![[capture.png]]", ""]
        icons = {"works": "✔", "works with warnings": "⚠", "does not work": "✖"}
        lines += [f"**Verdict:** {icons.get(v['status'], '')} {v['status']}", ""]
        if r["note"]:
            lines += [f"> {r['note']}", ""]
        lines += ["## Parts", "", "| Id | Part | Verified |", "|---|---|---|"]
        for id_, p in m["parts"].items():
            mod = circuits.MODELS.get(p["kind"])
            lines.append(f"| {id_} | {mod.name if mod else p['kind']} | {'yes' if mod and mod.verified else 'no'} |")
        lines += ["", "## Connections", ""]
        lines += [f"- `{a}` -> `{b}`" for a, b, *_ in m["wires"]] or ["- (no wires)"]
        if v.get("problems"):
            lines += ["", "## Simulation", ""]
            lines += [f"- [{p['level']}] {p['message']}" for p in v["problems"]]
        if c.get("code"):
            lines += ["", f"## Code ({c.get('board', '')})", "", "```cpp", c["code"].rstrip(), "```"]
        elif c.get("notes"):
            lines += ["", "## Code", "", *[f"- {n}" for n in c["notes"]]]
        lines += ["", "## History", ""]
        lines += [f"- {h['version']}: {h['status']}{' — ' + h['note'] if h['note'] else ''}" for h in history]
        return "\n".join(lines) + "\n"
