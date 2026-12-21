"""White's memory in the Obsidian vault.

- "Note this down: ..."          -> 80-White/Notes/YYYY-MM-DD.md (one note per day).
- "Bot diary: I did..."          -> 80-White/Daily/<Project>.md (one section per day).
- "Where did I leave off with X?" -> the latest diary entries of X.
- "Search my notes for..."       -> FTS5 index of the whole vault; returns short
  fragments, never whole files (little context = few tokens).
- Weekly summary                 -> 80-White/Weekly/YYYY-Wss.md every Sunday.

White only WRITES in its own folder (80-White). In Docker the vault is mounted
read-only and only that folder is writable, so even if the code failed it could
not touch the rest of the notes. It never deletes notes.
"""

from __future__ import annotations

import re
import sqlite3
import threading
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

IGNORE = {".obsidian", ".trash", ".git"}
TAM_FRAGMENT = 700           # characters per index fragment
STOP_WORDS = {
    "the", "a", "an", "of", "and", "or", "in", "on", "at", "to", "for", "with", "by", "from", "about",
    "that", "this", "my", "your", "is", "are", "was", "i", "do", "have", "did", "what", "something",
}


def without_accents(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in text if not unicodedata.combining(c))


def key_project(name: str) -> str:
    """"the Trading Bot" and "trading bot" end up the same: "trading bot"."""
    words = re.findall(r"[a-z0-9]+", without_accents(name))
    return " ".join(p for p in words if p not in STOP_WORDS)


def name_file(name: str) -> str:
    """Safe file name: no slashes or odd characters."""
    clean = re.sub(r"[^\w\s.-]", "", name, flags=re.UNICODE).strip()
    clean = re.sub(r"\s+", " ", clean)[:60]
    return (clean[:1].upper() + clean[1:]) or "Untitled"


def chunk(text: str) -> list[tuple[str, str]]:
    """Splits a note into (section title, fragment) pieces of bounded size."""
    # The YAML metadata at the top ("---" ... "---") adds nothing to the search.
    text = re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.DOTALL)
    chunks, title, current = [], "", []

    def close():
        block = "\n".join(current).strip()
        while block:
            chunks.append((title, block[:TAM_FRAGMENT]))
            block = block[TAM_FRAGMENT:]

    for line in text.splitlines():
        if line.startswith("#"):
            close()
            current = []
            title = line.lstrip("#").strip()
        else:
            current.append(line)
    close()
    return chunks


class Index:
    """Full-text search index (SQLite FTS5) of the vault."""

    def __init__(self, root: Path, path_bd: Path):
        self.root = root
        self._lock = threading.Lock()
        path_bd.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path_bd, check_same_thread=False)
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS files (path TEXT PRIMARY KEY, mtime REAL NOT NULL);
            CREATE VIRTUAL TABLE IF NOT EXISTS fragments USING fts5(
                path UNINDEXED, title, text, tokenize='unicode61 remove_diacritics 2');
        """)

    def _notes(self):
        for path in self.root.rglob("*.md"):
            if not IGNORE.intersection(path.relative_to(self.root).parts):
                yield path

    def update(self) -> int:
        """Reindexes only what has changed. Returns how many notes were read."""
        with self._lock:
            known = dict(self.conn.execute("SELECT path, mtime FROM files"))
            seen, read_items = set(), 0
            for path in self._notes():
                rel = str(path.relative_to(self.root))
                seen.add(rel)
                mtime = path.stat().st_mtime
                if known.get(rel) == mtime:
                    continue
                try:
                    text = path.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                self.conn.execute("DELETE FROM fragments WHERE path = ?", (rel,))
                self.conn.executemany(
                    "INSERT INTO fragments (path, title, text) VALUES (?, ?, ?)",
                    [(rel, t or path.stem, f) for t, f in chunk(text)] or [(rel, path.stem, "")])
                self.conn.execute("INSERT OR REPLACE INTO files VALUES (?, ?)", (rel, mtime))
                read_items += 1
            for rel in set(known) - seen:  # notes that are no longer in the vault
                self.conn.execute("DELETE FROM fragments WHERE path = ?", (rel,))
                self.conn.execute("DELETE FROM files WHERE path = ?", (rel,))
            self.conn.commit()
            return read_items

    def search(self, query: str, n: int = 5) -> list[dict]:
        words = [p for p in re.findall(r"\w+", without_accents(query)) if p not in STOP_WORDS and len(p) > 1]
        if not words:
            return []
        # Each word in quotes (no injected FTS syntax) and as a prefix.
        expression = " OR ".join(f'"{p}"*' for p in words[:12])
        self.update()
        with self._lock:
            rows = self.conn.execute(
                "SELECT path, title, snippet(fragments, 2, '[', ']', '…', 18) "
                "FROM fragments WHERE fragments MATCH ? ORDER BY bm25(fragments, 0, 3, 1) LIMIT ?",
                (expression, n)).fetchall()
        return [{"note": r[0][:-3], "section": r[1], "fragment": r[2].strip()} for r in rows]

    def close(self):
        self.conn.close()


class Vault:
    def __init__(self, root: Path, folder: str, dir_data: Path, zone: str, clock=None):
        self.root = root
        self.own = root / folder
        self.folder = folder
        self.zone = ZoneInfo(zone)
        self.clock = clock or (lambda: datetime.now(self.zone))
        self.index = Index(root, dir_data / "index_vault.sqlite3")
        self._lock = threading.Lock()

    # ---------- writing (only in its own folder) ----------

    def _write(self, path: Path, header: str, text: str) -> Path:
        """Appends to the file; creates it with its header if it does not exist."""
        path = path.resolve()
        if not path.is_relative_to(self.own.resolve()):  # extra defence
            raise PermissionError("I only write in my own folder of the vault")
        with self._lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            new = not path.exists()
            with path.open("a", encoding="utf-8") as f:
                if new:
                    f.write(header)
                f.write(text)
        return path

    def rewrite(self, relative: str, text: str) -> bool:
        """Replaces a generated note (e.g. the catalogue). Only writes if it changes."""
        path = (self.own / relative).resolve()
        if not path.is_relative_to(self.own.resolve()):
            raise PermissionError("I only write in my own folder of the vault")
        with self._lock:
            if path.exists() and path.read_text(encoding="utf-8") == text:
                return False
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        return True

    def jot(self, text: str, channel: str = "") -> str:
        now = self.clock()
        day = now.strftime("%Y-%m-%d")
        path = self._write(
            self.own / "Notes" / f"{day}.md",
            f"# Notes for {day}\n\nTaken by White. Week: [[{self._week(now)}]]\n\n",
            f"- {now:%H:%M} {text.strip()}{f' _({channel})_' if channel else ''}\n",
        )
        return str(path.relative_to(self.root))

    def projects(self) -> dict[str, Path]:
        """normalised key -> diary file."""
        folder = self.own / "Daily"
        if not folder.is_dir():
            return {}
        return {key_project(p.stem): p for p in folder.glob("*.md")}

    def search_project(self, name: str) -> Path | None:
        key = key_project(name)
        if not key:
            return None
        projects = self.projects()
        if key in projects:
            return projects[key]
        # "the bot" finds "Trading bot" if it is the only one starting that way.
        similar = [p for k, p in projects.items() if k.startswith(key) or key in k.split()]
        return similar[0] if len(similar) == 1 else None

    def note_daily(self, project: str, text: str) -> str:
        now = self.clock()
        path = self.search_project(project) or self.own / "Daily" / f"{name_file(project)}.md"
        day = now.strftime("%Y-%m-%d")
        content = path.read_text(encoding="utf-8") if path.exists() else ""
        title_day = f"## {day}"
        header_day = "" if title_day in content else f"\n{title_day}\n\n"
        self._write(path, f"# Diary: {path.stem}\n\nWhat I tell White about this project.\n",
                       f"{header_day}- {now:%H:%M} {text.strip()}\n")
        return path.stem

    # ---------- reading ----------

    def latest_inputs(self, project: str, days: int = 2) -> tuple[str, list[tuple[str, list[str]]]] | None:
        """(name, [(date, [entries])]) of the latest days with entries."""
        path = self.search_project(project)
        if not path:
            return None
        blocks, current = [], None
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("## "):
                current = (line[3:].strip(), [])
                blocks.append(current)
            elif current and line.startswith("- "):
                current[1].append(line[2:].strip())
        return path.stem, [b for b in blocks if b[1]][-days:]

    # ---------- weekly summary ----------

    @staticmethod
    def _week(date: datetime) -> str:
        year, week, _ = date.isocalendar()
        return f"{year}-W{week:02d}"

    def inputs_week(self, monday: datetime) -> dict[str, list[str]]:
        """Diary entries between the given Monday and the following Sunday."""
        days = {(monday + timedelta(days=i)).strftime("%Y-%m-%d") for i in range(7)}
        res = {}
        for _, path in sorted(self.projects().items()):
            date, lines = None, []
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.startswith("## "):
                    date = line[3:].strip()
                elif date in days and line.startswith("- "):
                    lines.append(f"{date}: {line[2:].strip()}")
            if lines:
                res[path.stem] = lines
        return res

    def notes_week(self, monday: datetime) -> int:
        total = 0
        for i in range(7):
            path = self.own / "Notes" / f"{(monday + timedelta(days=i)):%Y-%m-%d}.md"
            if path.exists():
                total += sum(1 for l in path.read_text(encoding="utf-8").splitlines() if l.startswith("- "))
        return total

    def write_weekly(self, content_fn, date: datetime | None = None, force: bool = False) -> str | None:
        """Creates the summary for the week of `date` if it does not exist yet."""
        date = date or self.clock()
        week = self._week(date)
        path = self.own / "Weekly" / f"{week}.md"
        if path.exists() and not force:
            return None
        monday = (date - timedelta(days=date.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
        text = content_fn(week, monday)
        if force and path.exists():
            text = f"\n---\n_Updated on {self.clock():%Y-%m-%d %H:%M}_\n\n{text}"
        self._write(path, "", text)
        return str(path.relative_to(self.root))
