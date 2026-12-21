"""Local database (SQLite).

A single file in the data directory. SQLite is enough for a single user,
needs no server and is backed up with a plain filesystem snapshot.
"""

from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

SCHEMA = """
-- One row per call to a paid AI API.
CREATE TABLE IF NOT EXISTS usage_api (
    id             INTEGER PRIMARY KEY,
    ts             TEXT NOT NULL,  -- ISO date and time, local timezone
    day            TEXT NOT NULL,  -- YYYY-MM-DD
    month          TEXT NOT NULL,  -- YYYY-MM
    provider       TEXT NOT NULL,  -- claude | gemini | gpt
    model          TEXT NOT NULL,
    tokens_in      INTEGER NOT NULL,
    tokens_out     INTEGER NOT NULL,
    cost_usd       REAL NOT NULL,
    reason         TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS usage_api_month ON usage_api (provider, month);
CREATE INDEX IF NOT EXISTS usage_api_day ON usage_api (provider, day);

CREATE TABLE IF NOT EXISTS distribution_ais (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    ts             TEXT NOT NULL, kind TEXT NOT NULL, ai TEXT NOT NULL, model TEXT DEFAULT '',
    cost           REAL DEFAULT 0, ok INTEGER DEFAULT 1, reason TEXT DEFAULT '', attempts TEXT DEFAULT '[]'
);

-- Log of executed actions: what, when and who asked for it.
CREATE TABLE IF NOT EXISTS actions (
    id             INTEGER PRIMARY KEY,
    ts             TEXT NOT NULL,
    who            TEXT NOT NULL,  -- user or system
    channel        TEXT NOT NULL,  -- panel | telegram | voice | api | system
    action         TEXT NOT NULL,
    parameters     TEXT NOT NULL DEFAULT '{}',
    result         TEXT NOT NULL DEFAULT '',
    ok             INTEGER NOT NULL DEFAULT 1
);

-- Sensitive actions waiting for a "yes" from the user.
CREATE TABLE IF NOT EXISTS pending_items (
    id             INTEGER PRIMARY KEY,
    ts             TEXT NOT NULL,
    expires        TEXT NOT NULL,
    tool           TEXT NOT NULL,
    parameters     TEXT NOT NULL DEFAULT '{}',
    summary        TEXT NOT NULL,  -- sentence shown when asking for confirmation
    who            TEXT NOT NULL,
    channel        TEXT NOT NULL,
    status         TEXT NOT NULL DEFAULT 'pending',  -- pending|running|done|failed|cancelled|expired
    result         TEXT NOT NULL DEFAULT ''
);

-- Recent conversation, shared by every device (PC, phone, voice).
-- Text only: Claude gets the last few turns, not an endless history.
CREATE TABLE IF NOT EXISTS conversation (
    id             INTEGER PRIMARY KEY,
    ts             TEXT NOT NULL,
    role           TEXT NOT NULL,  -- user | white
    channel        TEXT NOT NULL,
    text           TEXT NOT NULL,
    via            TEXT NOT NULL DEFAULT ''
);

-- Latest report from each status agent (one per machine).
CREATE TABLE IF NOT EXISTS reports_agents (
    machine        TEXT PRIMARY KEY,
    ts             TEXT NOT NULL,
    data           TEXT NOT NULL,  -- JSON exactly as the agent sent it
    alerts         TEXT NOT NULL DEFAULT '[]'  -- JSON with the computed alerts
);

-- Workshop parts catalogue (full datasheet as JSON). See circuits/store.py.
CREATE TABLE IF NOT EXISTS parts (
    kind           TEXT PRIMARY KEY,  -- identifier: "esp32", "hc_sr04"...
    name           TEXT NOT NULL,
    category       TEXT NOT NULL DEFAULT '',
    verified       INTEGER NOT NULL DEFAULT 1,
    origin         TEXT NOT NULL,  -- seed | user | internet
    data           TEXT NOT NULL,  -- Model.a_dict() as JSON
    created        TEXT NOT NULL,
    updated        TEXT NOT NULL
);

-- Agent registry: who each one is and its own token
-- (only the SHA-256 fingerprint). See fleet.py.
CREATE TABLE IF NOT EXISTS agents_log (
    machine        TEXT PRIMARY KEY,
    token_hash     TEXT NOT NULL DEFAULT '',
    system         TEXT NOT NULL DEFAULT '',
    capacities     TEXT NOT NULL DEFAULT '[]',  -- actions the agent allows
    version        TEXT NOT NULL DEFAULT '',
    ip             TEXT NOT NULL DEFAULT '',
    terminal       INTEGER NOT NULL DEFAULT 0,  -- 1 = the user authorises the remote terminal
    registered     TEXT NOT NULL,
    seen           TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS agents_log_token ON agents_log (token_hash);

-- Tasks handed to the agents (allow list in fleet.ACTIONS).
CREATE TABLE IF NOT EXISTS agent_tasks (
    id             INTEGER PRIMARY KEY,
    machine        TEXT NOT NULL,
    action         TEXT NOT NULL,
    params         TEXT NOT NULL DEFAULT '{}',
    trial          INTEGER NOT NULL DEFAULT 0,  -- 1 = trial mode: says what it would do, does nothing
    status         TEXT NOT NULL,  -- pending | delivered | done | failed | expired
    who            TEXT NOT NULL DEFAULT '',
    channel        TEXT NOT NULL DEFAULT '',
    created        TEXT NOT NULL,
    delivered      TEXT,
    finished       TEXT,
    ok             INTEGER,
    output         TEXT
);
CREATE INDEX IF NOT EXISTS agent_tasks_machine ON agent_tasks (machine, status);

-- Loose settings changed while running (temporary alert silence...).
CREATE TABLE IF NOT EXISTS settings (
    key            TEXT PRIMARY KEY,
    value          TEXT NOT NULL DEFAULT ''
);

-- Machine tools that already passed their first trial run (core.confirm).
CREATE TABLE IF NOT EXISTS tools_premiered (
    name           TEXT PRIMARY KEY,
    ts             TEXT NOT NULL
);

-- How to revert the latest reversible actions ("undo that", undo.py).
CREATE TABLE IF NOT EXISTS undo (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    ts             TEXT NOT NULL,
    tool           TEXT NOT NULL,
    kind           TEXT NOT NULL,
    data           TEXT NOT NULL,
    summary        TEXT NOT NULL,
    who            TEXT NOT NULL,
    status         TEXT NOT NULL DEFAULT 'available'
);

-- Multi-step commands with Claude: steps done and whether they were cut short (long_tasks.py).
CREATE TABLE IF NOT EXISTS long_tasks (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    ts             TEXT NOT NULL,
    updated        TEXT NOT NULL,
    text           TEXT NOT NULL,
    who            TEXT NOT NULL,
    channel        TEXT NOT NULL,
    steps          TEXT NOT NULL,
    status         TEXT NOT NULL,
    reason         TEXT NOT NULL DEFAULT ''
);

-- Queue of jobs with steps: status, time and spending limits, resuming (job_queue.py).
-- States: pending, in_course, finished, cancelled, interrupted.
CREATE TABLE IF NOT EXISTS jobs (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    ts             TEXT NOT NULL,
    updated        TEXT NOT NULL,
    text           TEXT NOT NULL,
    who            TEXT NOT NULL,
    channel        TEXT NOT NULL,
    steps          TEXT NOT NULL,
    status         TEXT NOT NULL,
    step_current   INTEGER NOT NULL DEFAULT 0,
    limit_seg      INTEGER NOT NULL DEFAULT 600,
    limit_spending REAL NOT NULL DEFAULT 1.0,
    spending       REAL NOT NULL DEFAULT 0,
    reason         TEXT NOT NULL DEFAULT '',
    simulation     INTEGER NOT NULL DEFAULT 1
);

-- Alerts already seen, so each one interrupts only once (alerts.py).
CREATE TABLE IF NOT EXISTS alerts_seen (
    key            TEXT PRIMARY KEY,
    first          TEXT NOT NULL,
    last           TEXT NOT NULL,
    notified       INTEGER NOT NULL DEFAULT 0
);

-- Self-repair attempts, capped at 3 per problem and hour (self_repair.py).
CREATE TABLE IF NOT EXISTS repairs (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    key            TEXT NOT NULL,
    ts             TEXT NOT NULL,
    action         TEXT NOT NULL,
    goal           TEXT NOT NULL DEFAULT '',
    ok             INTEGER NOT NULL DEFAULT 0,
    simulated      INTEGER NOT NULL DEFAULT 1,
    detail         TEXT NOT NULL DEFAULT ''
);

-- Reminders by time, by context or when a machine comes online (reminders.py).
-- Never deleted: removing one leaves it with status 'taken_off'.
CREATE TABLE IF NOT EXISTS reminders (
    id             INTEGER PRIMARY KEY,
    text           TEXT NOT NULL,
    kind           TEXT NOT NULL,  -- hour | context | machine
    at             TEXT NOT NULL DEFAULT '',  -- ISO, only for time reminders
    context        TEXT NOT NULL DEFAULT '',  -- the sentence as spoken ("open the Arduino project")
    words          TEXT NOT NULL DEFAULT '',  -- keywords separated by spaces
    machine        TEXT NOT NULL DEFAULT '',
    status         TEXT NOT NULL DEFAULT 'pending',  -- pending | notified | taken_off
    created        TEXT NOT NULL,
    triggered      TEXT NOT NULL DEFAULT '',
    reason         TEXT NOT NULL DEFAULT '',  -- what made it fire
    channel        TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS reminders_status ON reminders (status, kind);

-- Devices on the home network, seen in the agents' ARP table (devices.py).
-- Never deleted: a phone that leaves and comes back is the same phone.
CREATE TABLE IF NOT EXISTS devices (
    mac            TEXT PRIMARY KEY,
    ip             TEXT NOT NULL,
    name           TEXT NOT NULL DEFAULT '',
    known          INTEGER NOT NULL DEFAULT 0,  -- 1 = the user said what it is (or it is in MACHINES)
    initial        INTEGER NOT NULL DEFAULT 0,  -- 1 = showed up during the learning period
    first          TEXT NOT NULL,
    last           TEXT NOT NULL,
    seen_by        TEXT NOT NULL DEFAULT ''  -- agent that saw it last
);

-- Facts White learns about the user ("remember that..."), fact_memory.py.
-- Never deleted: "forget this" marks them as forgotten.
CREATE TABLE IF NOT EXISTS memory (
    id             INTEGER PRIMARY KEY,
    text           TEXT NOT NULL,
    sensitive      INTEGER NOT NULL DEFAULT 0,  -- 1 = the user allowed keeping something sensitive
    status         TEXT NOT NULL DEFAULT 'enabled',  -- enabled / forgotten
    created        TEXT NOT NULL,
    channel        TEXT NOT NULL DEFAULT ''
);
"""


class BaseData:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.executescript(SCHEMA)
        self._migrate()

    # Columns added after the first version of each table: (table, column, definition).
    _COLUMNS_NEW = (
        ("actions", "command", "TEXT NOT NULL DEFAULT ''"),
        ("actions", "status", "TEXT NOT NULL DEFAULT 'ok'"),
        ("actions", "reversible", "INTEGER NOT NULL DEFAULT 0"),
        ("actions", "id_undo", "TEXT NOT NULL DEFAULT ''"),
        ("actions", "ai", "TEXT NOT NULL DEFAULT 'none'"),
        ("actions", "cost", "REAL NOT NULL DEFAULT 0"),
    )

    def _migrate(self) -> None:
        for table, column, definition in self._COLUMNS_NEW:
            existing = {f[1] for f in self._conn.execute(f"PRAGMA table_info({table})")}
            if column not in existing:
                self._conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
                if (table, column) == ("actions", "status"):  # old rows: ok=0 meant failure
                    self._conn.execute("UPDATE actions SET status = CASE WHEN ok = 0 THEN 'failure' ELSE 'ok' END")
        self._conn.commit()

    @contextmanager
    def cursor(self) -> Iterator[sqlite3.Cursor]:
        """Cursor with a transaction; only one thread writes at a time."""
        with self._lock:
            cur = self._conn.cursor()
            try:
                yield cur
                self._conn.commit()
            except Exception:
                self._conn.rollback()
                raise
            finally:
                cur.close()

    def close(self) -> None:
        self._conn.close()
