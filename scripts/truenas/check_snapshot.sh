#!/usr/bin/env bash
# Proves that a ZFS snapshot can be restored, WITHOUT touching the real data.
#
# Usage:  bash scripts/truenas/check_snapshot.sh [dataset] [snapshot]
#   dataset   default: tank/white
#   snapshot  default: the most recent one
#
# It copies the snapshot to a temporary folder, runs integrity_check on every SQLite database,
# lists what has changed since and deletes the temporary folder. No rollback, no clones.
set -euo pipefail

ds="${1:-tank/white}"
mountpoint="$(sudo zfs get -H -o value mountpoint "$ds")"
snap="${2:-$(sudo zfs list -H -t snapshot -o name -s creation -d 1 "$ds" | tail -1 | cut -d@ -f2)}"
origin="$mountpoint/.zfs/snapshot/$snap"

if [[ -z "$snap" ]] || ! sudo test -d "$origin"; then
  echo "ERROR: cannot find the snapshot $ds@$snap in $origin" >&2
  exit 1
fi
echo "Snapshot: $ds@$snap"

tmp="$(mktemp -d /tmp/white-snapshot.XXXXXX)"
trap 'sudo rm -rf "$tmp"' EXIT

# The models can take tens of GB: they are left out of the copy.
sudo tar -C "$origin" --exclude=./models -cf - . | sudo tar -C "$tmp" -xf -
echo "Files restored to a temporary folder: $(sudo find "$tmp" -type f | wc -l)"

failures=0
while IFS= read -r -d '' db; do
  result="$(sudo python3 -I -c "import sqlite3,sys;c=sqlite3.connect('file:'+sys.argv[1]+'?mode=ro',uri=True);print(c.execute('pragma integrity_check').fetchone()[0])" "$db" 2>&1 || true)"
  echo "  SQLite ${db#"$tmp"/}: $result"
  [[ "$result" == "ok" ]] || failures=1
done < <(sudo find "$tmp" -type f \( -name '*.db' -o -name '*.sqlite' -o -name '*.sqlite3' \) -print0)

echo "Differences with the live data (for information):"
sudo diff -rq -x models "$tmp" "$mountpoint" 2>/dev/null | grep -v '/.zfs' | head -15 || true

if (( failures )); then
  echo "RESULT: FAILED (a database did not pass the check)" >&2
  exit 1
fi
echo "RESULT: OK, the snapshot can be read and restored"
