"""Which backups are kept: the last DAILY days plus one for each of the WEEKLY weeks before."""

from __future__ import annotations

from pathlib import Path

from .common import PATTERN, checksum_file, date_of

DAILY = 14
WEEKLY = 8


def choose_keep(backups: list[Path]) -> set[Path]:
    by_day = {date_of(b): b for b in sorted(b for b in backups if date_of(b))}   # last one of each day
    if not by_day:
        return set()
    days = sorted(by_day, reverse=True)
    keep = {by_day[d] for d in days[:DAILY]}
    weeks: dict = {}
    for d in days[DAILY:]:
        weeks.setdefault(d.isocalendar()[:2], by_day[d])   # the most recent of the ISO week
    keep.update(weeks[w] for w in sorted(weeks, reverse=True)[:WEEKLY])
    return keep


def prune(paths: dict, apply: bool = False) -> list[Path]:
    """Deletes what is out of the retention (only with apply). Returns the affected backups."""
    affected: list[Path] = []
    for place in ("backups", "vault"):
        folder = paths.get(place)
        if not folder or not folder.is_dir():
            continue
        backups = sorted(folder.glob(PATTERN))
        keep = choose_keep(backups)
        affected += [b for b in backups if b not in keep and date_of(b)]
    for b in affected if apply else ():
        b.unlink()
        checksum_file(b).unlink(missing_ok=True)
    print(f"{'Deleted' if apply else 'Would be deleted (dry run; use --apply)'}: {len(affected)} backups.")
    for b in affected:
        print(f"  {b}")
    return affected
