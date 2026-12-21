#!/usr/bin/env bash
# Prepares a TrueNAS SCALE server for White. Safe to repeat; deletes and changes nothing existing.
#
# Usage:  DATASET=tank/white bash scripts/truenas/prepare_dataset.sh
#
#   1. Snapshot of the pool's root dataset.
#   2. Creates the dataset if it does not exist.
#   3. Creates data/ and data/logs, owned by "apps" (568), permissions 750.
#   4. Makes sure a daily snapshot task covers the dataset; if none does, it creates one.
set -euo pipefail

DATASET="${DATASET:-tank/white}"
MOUNT="/mnt/$DATASET"
UID_APPS=568
cd "$(dirname "$0")"

echo "== 1. Snapshot"
bash ./snapshot_before.sh "${DATASET%%/*}"

echo "== 2. Dataset $DATASET"
if sudo zfs list -H -o name "$DATASET" >/dev/null 2>&1; then
  echo "Already there"
else
  sudo midclt call pool.dataset.create "{\"name\": \"$DATASET\", \"comments\": \"White: brain data\"}" >/dev/null
  echo "Created"
fi

echo "== 3. Folders"
sudo install -d -o "$UID_APPS" -g "$UID_APPS" -m 750 "$MOUNT/data" "$MOUNT/data/logs"

echo "== 4. Daily snapshot task"
# Is it covered by its own task or by a recursive one on a parent dataset?
covered=$(sudo midclt call pool.snapshottask.query '[["enabled", "=", true]]' | DS="$DATASET" python3 -c '
import json, os, sys
ds = os.environ["DS"]
for t in json.load(sys.stdin):
    parent = t["dataset"]
    if parent == ds or (t["recursive"] and ds.startswith(parent + "/") and ds not in t["exclude"]):
        print(parent); break
')
if [[ -n "$covered" ]]; then
  echo "Already covered by the task on \"$covered\""
else
  sudo midclt call pool.snapshottask.create "{
    \"dataset\": \"$DATASET\", \"recursive\": true,
    \"lifetime_value\": 2, \"lifetime_unit\": \"WEEK\",
    \"naming_schema\": \"auto-%Y-%m-%d_%H-%M\",
    \"schedule\": {\"minute\": \"15\", \"hour\": \"0\", \"dom\": \"*\", \"month\": \"*\", \"dow\": \"*\"}
  }" >/dev/null
  echo "Created (daily at 00:15, kept for 2 weeks)"
fi

echo "Done. In the .env: WHITE_DIR_DATA=$MOUNT/data and WHITE_ZFS_DATASET=$DATASET"
