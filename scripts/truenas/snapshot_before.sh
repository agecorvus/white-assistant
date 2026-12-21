#!/usr/bin/env bash
# ZFS snapshot before any change. Safe to repeat.
#
# Usage:  bash scripts/truenas/snapshot_before.sh [-r] dataset [dataset...]
#   -r   recursive (child datasets too)
#
# The name is <dataset>@white-pre-YYYYMMDD-HHMM. To undo a change, copy files back from
# <mountpoint>/.zfs/snapshot/white-pre-.../ or "zfs rollback" (which discards everything after it).
set -euo pipefail

recursive=""
if [[ "${1:-}" == "-r" ]]; then recursive="-r"; shift; fi
[[ $# -gt 0 ]] || { echo "Usage: $0 [-r] dataset [dataset...]" >&2; exit 2; }

name="white-pre-$(date +%Y%m%d-%H%M)"
for ds in "$@"; do
  sudo zfs list -H -o name "$ds" >/dev/null 2>&1 || { echo "ERROR: the dataset \"$ds\" does not exist" >&2; exit 1; }
  if sudo zfs list -H -t snapshot -o name "$ds@$name" >/dev/null 2>&1; then
    echo "$ds@$name already exists (nothing to do)"
    continue
  fi
  sudo zfs snapshot $recursive "$ds@$name"
  echo "Snapshot created: $ds@$name ${recursive:+(recursive)}"
done
