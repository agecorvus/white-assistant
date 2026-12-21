"""Learning memory: loose facts about the user ("remember that...").

- Stored in the `memory` table and copied to `80-White/memory/facts.md` so the
  user can see them (and Obsidian can read them).
- Nothing sensitive (passwords, keys, tokens, bank accounts, cards, IDs...) is
  stored without explicit permission: it is refused, explaining how to give it
  ("remember with permission that..."). Real passwords go to the strongbox.
- "Forget this" does not delete the row: it marks it as forgotten and removes
  the visible copy.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime
from zoneinfo import ZoneInfo

# Words that give away something sensitive. Compared in lower case.
_SENSITIVE = re.compile(
    r"password|passcode|passphrase|key code|token|pin\b|iban|credit card|debit card|cvv|passport|"
    r"social security|bank account|api[ _-]?key|secret|\b[a-z0-9]{32,}\b|\b(?:\d[ -]?){13,19}\b",
)


def _flat(text: str) -> str:
    without = unicodedata.normalize("NFD", text.lower())
    return "".join(c for c in without if unicodedata.category(c) != "Mn")


def is_sensitive(text: str) -> bool:
    return bool(_SENSITIVE.search(_flat(text)))


class MemoryFacts:
    def __init__(self, db, vault=None, zone: str = "Europe/Madrid", clock=None):
        self.db = db
        self.vault = vault
        self.zone = zone
        self.clock = clock or (lambda: datetime.now(ZoneInfo(zone)))

    def _now(self) -> str:
        return self.clock().isoformat(timespec="seconds")

    def remember(self, text: str, channel: str = "", permission: bool = False) -> tuple[bool, str]:
        """Stores a fact. Returns (stored, message)."""
        text = " ".join(text.split())[:500]
        if not text:
            return False, "You haven't told me what to remember."
        sensitive = is_sensitive(text)
        if sensitive and not permission:
            return False, ("That looks sensitive (password, key, bank details...), so I'm not storing it. "
                           "Passwords go in the strongbox. If you really want me to remember it, "
                           'say "remember with permission that...".')
        with self.db.cursor() as c:
            ya = c.execute("SELECT id FROM memory WHERE status='enabled' AND text=?", (text,)).fetchone()
            if ya:
                return True, "I already knew that."
            c.execute("INSERT INTO memory (text, sensitive, created, channel) VALUES (?,?,?,?)",
                      (text, int(sensitive), self._now(), channel))
        self._copy()
        return True, "Vale, lo recuerdo."

    def list_all(self) -> list[dict]:
        with self.db.cursor() as c:
            rows = c.execute("SELECT id, text, sensitive, created FROM memory "
                              "WHERE status='enabled' ORDER BY id").fetchall()
        return [dict(f) for f in rows]

    def forget(self, what: str = "") -> tuple[int, list[str]]:
        """Forgets the facts containing the text; without text, the last one. Returns (how many, texts)."""
        active = self.list_all()
        if not active:
            return 0, []
        key = _flat(what).strip()
        chosen_ones = [h for h in active if key and key in _flat(h["text"])] if key else active[-1:]
        if not chosen_ones:
            return 0, []
        with self.db.cursor() as c:
            for h in chosen_ones:
                c.execute("UPDATE memory SET status='forgotten' WHERE id=?", (h["id"],))
        self._copy()
        return len(chosen_ones), [h["text"] for h in chosen_ones]

    def summary(self) -> str:
        facts = self.list_all()
        if not facts:
            return "You haven't asked me to remember anything yet."
        return "This is what I know about you:\n" + "\n".join(f"- {h['text']}" for h in facts)

    def _copy(self) -> None:
        """Readable copy in the vault (80-White only). Without a vault, nothing happens."""
        if not self.vault:
            return
        lines = ["# What White remembers about you", "",
                  'Generated automatically. To forget something, tell White "forget ...".', ""]
        lines += [f"- {h['text']}" + (" 🔒" if h["sensitive"] else "") for h in self.list_all()]
        try:
            self.vault.rewrite("memory/facts.md", "\n".join(lines) + "\n")
        except Exception:
            pass  # the copy is an extra: the truth is in the database
