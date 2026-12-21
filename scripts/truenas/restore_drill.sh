#!/usr/bin/env bash
# Restore drill: clones a snapshot to a temporary dataset, checks the database and destroys
# the clone (only the clone). The real dataset is never touched.
#
# Usage:  bash scripts/truenas/restore_drill.sh [snapshot]         (only shows the plan)
#         bash scripts/truenas/restore_drill.sh [snapshot] --run   (creates and removes the clone)
set -euo pipefail

DS="${DATASET:-tank/white}"
CLONE="$DS-restore-drill"
snap="${1:-}"; [[ "$snap" == "--run" ]] && snap=""
run=""; [[ $# -gt 0 && "${*: -1}" == "--run" ]] && run=1
[[ -z "$snap" ]] && snap="$(sudo zfs list -H -t snapshot -o name -s creation -d 1 "$DS" | tail -1)"
[[ "$snap" == "$DS@"* ]] || { echo "ERROR: the snapshot must belong to $DS" >&2; exit 1; }
sudo zfs list -H -t snapshot -o name "$snap" >/dev/null

echo "Plan: clone $snap -> $CLONE, check the database, destroy the clone."
[[ -n "$run" ]] || { echo "(plan only; add --run to do it)"; exit 0; }

if sudo zfs list -H -o name "$CLONE" >/dev/null 2>&1; then
  echo "ERROR: $CLONE already exists; leaving it alone" >&2; exit 1
fi
sudo zfs clone -o readonly=on "$snap" "$CLONE"
trap 'sudo zfs destroy "$CLONE" && echo "Clone $CLONE destroyed."' EXIT
db="$(sudo zfs get -H -o value mountpoint "$CLONE")/data/white.sqlite3"
sudo test -f "$db" || { echo "ERROR: $db is not in the clone" >&2; exit 1; }
result="$(sudo python3 -c "import sqlite3,sys; c=sqlite3.connect('file:'+sys.argv[1]+'?mode=ro&immutable=1',uri=True); print(c.execute('PRAGMA integrity_check').fetchone()[0])" "$db")"
echo "Database integrity in the clone: $result"
[[ "$result" == "ok" ]] || { echo "FAILED: the database in the snapshot is damaged" >&2; exit 1; }
echo "Restore proven: the snapshot is good."
