"""Encrypted backups (everything in temporary folders)."""

import sqlite3
from datetime import date, datetime, timedelta, timezone

import pytest

from backup import create as creation
from backup.common import ErrorBackup, default_paths
from backup.create import create
from backup.restore import check, restore
from backup.retention import choose_keep, prune

NOW = datetime(2026, 12, 5, 19, 0, tzinfo=timezone.utc)


@pytest.fixture
def paths(tmp_path):
    data = tmp_path / "data"
    (data / "logs").mkdir(parents=True)
    db = sqlite3.connect(data / "white.sqlite3")
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("CREATE TABLE parts (kind TEXT)")
    db.executemany("INSERT INTO parts VALUES (?)", [("led",), ("dht22",)])
    db.commit()   # left open, like White running with WAL
    (data / "logs" / "actions.jsonl").write_text('{"action": "start"}\n')
    env = tmp_path / "repo.env"
    env.write_text("WHITE_TOKEN=" + "t" * 40 + "\nANTHROPIC_API_KEY=made-up-key\n")
    yield {"data": data, "backups": tmp_path / "backups", "agent": tmp_path / "missing.env",
           "env": env, "watchdog": tmp_path / "missing_too.env", "vault": tmp_path / "vault" / "backups"}
    db.close()


def fakes(folder, days):
    """Empty backups with a valid name (and their .sha256), one per day."""
    folder.mkdir(parents=True, exist_ok=True)
    out = []
    for i in range(days):
        p = folder / f"white-{date(2026, 1, 1) + timedelta(days=i):%Y%m%d}-030000.tar.gz.enc"
        p.write_bytes(b"x")
        (folder / (p.name + ".sha256")).write_text("x")
        out.append(p)
    return out


def test_create_and_check(paths):
    f = create(paths, NOW)
    assert f.name == "white-20261205-190000.tar.gz.enc"
    assert b"made-up-key" not in f.read_bytes()
    assert (paths["backups"] / ".key").stat().st_mode & 0o777 == 0o600
    res = check(paths)
    assert res["integrity"] == "ok" and res["rows"]["parts"] == 2 and res["files"] == 3


def test_damaged_backup_is_detected(paths):
    f = create(paths)
    data = bytearray(f.read_bytes())
    data[100] ^= 0xFF
    f.write_bytes(bytes(data))
    with pytest.raises(ErrorBackup, match="damaged"):
        check(paths, str(f))


def test_wrong_key(paths):
    create(paths)
    (paths["backups"] / ".key").write_text("another")
    with pytest.raises(ErrorBackup):
        check(paths)


def test_restore_to_a_separate_folder_overwrites_nothing(paths, tmp_path):
    create(paths)
    before = paths["env"].read_text()
    written = restore(paths, target=tmp_path / "rest")
    assert (tmp_path / "rest" / "env" / ".env").read_text() == before == paths["env"].read_text()
    assert len(written) == 3


def test_restore_in_place_requires_white_stopped(paths):
    create(paths)
    with pytest.raises(ErrorBackup, match="is running"):
        restore(paths, in_place=True, running=lambda: ["white-brain"])


def test_restore_in_place_keeps_what_was_there(paths):
    create(paths)
    paths["env"].write_text("WHITE_TOKEN=changed\n")
    restore(paths, in_place=True, running=lambda: [])
    assert "made-up-key" in paths["env"].read_text()
    aside = list(paths["env"].parent.glob("repo.env.before-restore-*"))
    assert aside and aside[0].read_text() == "WHITE_TOKEN=changed\n"
    conn = sqlite3.connect(paths["data"] / "white.sqlite3")
    assert conn.execute("SELECT COUNT(*) FROM parts").fetchone()[0] == 2
    conn.close()


def test_the_vault_gets_the_backup_but_never_the_key(paths, tmp_path, monkeypatch):
    def not_permitted(*_a, **_k):
        raise PermissionError(1, "Operation not permitted")
    monkeypatch.setattr(creation.shutil, "copystat", not_permitted)   # some ACLs behave like this
    paths["compose"] = tmp_path / "docker-compose.yml"
    paths["compose"].write_text("services: {}\n")
    f = create(paths)
    assert check(paths)["files"] == 4
    assert (paths["vault"] / f.name).read_bytes() == f.read_bytes()
    assert (paths["vault"] / (f.name + ".sha256")).is_file()
    assert not (paths["vault"] / ".key").exists()


def test_a_vault_that_cannot_be_written_breaks_nothing(paths, tmp_path):
    (tmp_path / "file").write_text("I am a file")
    paths["vault"] = tmp_path / "file" / "backups"
    assert create(paths).exists()


def test_retention_14_daily_and_8_weekly(tmp_path):
    backups = fakes(tmp_path / "b", 120)
    keep = choose_keep(backups)
    assert set(backups[-14:]) <= keep and len(keep) == 14 + 8 and backups[0] not in keep


def test_prune_is_a_dry_run_unless_applied(paths):
    backups = fakes(paths["backups"], 60)
    affected = prune(paths)
    assert affected and all(b.exists() for b in backups)
    prune(paths, apply=True)
    assert backups[-1].exists() and not affected[0].exists()
    assert sum(b.exists() for b in backups) == 60 - len(affected)
    assert not (paths["backups"] / (affected[0].name + ".sha256")).exists()


def test_differences_with_the_originals(paths):
    create(paths)
    assert check(paths)["differences"] == []
    paths["env"].write_text("WHITE_TOKEN=" + "z" * 40 + "\n")
    assert "differs" in check(paths)["differences"][0]
    paths["env"].unlink()
    assert "no longer exists" in check(paths)["differences"][0]


def test_paths_come_from_the_env(tmp_path):
    (tmp_path / ".env").write_text("# note\nWHITE_DIR_DATA=./here\nWHITE_DIR_VAULT=/v\n")
    p = default_paths(tmp_path)
    assert p["data"] == tmp_path / "here" and str(p["vault"]) == "/v/80-White/backups"
    assert p["backups"] == tmp_path / "backups"
