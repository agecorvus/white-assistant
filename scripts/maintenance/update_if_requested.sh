#!/usr/bin/env bash
# Handles the update that White asks for after you approve one of its own changes
# (it leaves a file, data/update.requested). Meant for a root cron job, every few minutes.
#
# It only SIMULATES by default: it runs "update_white.sh --try" and writes down the result.
# With UPDATE_SIMULATE=0 it updates for real (backup, tests and automatic return included).
# If any ZFS pool has errors it touches nothing.
set -euo pipefail
cd "$(dirname "$0")/../.."
DATA="${WHITE_DIR_DATA:-./data}"
REQUEST="$DATA/update.requested"
OUTPUT="${UPDATE_OUTPUT:-$DATA/update_requested.log}"

[[ -f "$REQUEST" ]] || exit 0
note() { echo "$(date -Iseconds) $*" >> "$OUTPUT"; }
id="$(tr -cd '0-9' < "$REQUEST" | head -c 20)"

if command -v zpool >/dev/null && zpool status | grep '^errors:' | grep -qv 'No known data errors'; then
  note "proposal $id: a pool has errors; not updating (the request stays pending)"
  exit 0
fi

# The request is withdrawn first: a failure must not repeat on every cron run.
mv "$REQUEST" "$REQUEST.done"
if [[ "${UPDATE_SIMULATE:-1}" != "0" ]]; then
  note "proposal $id: SIMULATION, nothing changes"
  bash scripts/maintenance/update_white.sh --try >> "$OUTPUT" 2>&1 || note "the trial failed"
  exit 0
fi
note "proposal $id: updating"
bash scripts/maintenance/update_white.sh >> "$OUTPUT" 2>&1 || note "the update failed (see above)"
