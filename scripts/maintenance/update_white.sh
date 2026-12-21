#!/usr/bin/env bash
# Updates White safely, going back on its own if the new version does not answer.
#
# Usage (on the server, from the repository folder):
#   sudo bash scripts/maintenance/update_white.sh          # update to the code in this folder
#   sudo bash scripts/maintenance/update_white.sh --try    # only checks; changes nothing
#   sudo bash scripts/maintenance/update_white.sh --back   # return to the previous image
#
# Steps:
#   1. ZFS snapshot of the data (only if WHITE_ZFS_DATASET is set in the .env).
#   2. Encrypted backup, decrypted again to prove that it works.
#   3. The running image is kept as white-brain:previous.
#   4. The new image is built. The tests run during the build: if they fail, nothing changes.
#   5. The containers are recreated.
#   6. Check: /health on both ports and one real order that needs no AI. If it fails, back to :previous.
set -euo pipefail

cd "$(dirname "$0")/../.."
REPO="$(pwd)"
IMAGE="white-brain"

value() { awk -F= -v k="$1" '$1==k{sub(/^[^=]*=/, ""); print; exit}' .env 2>/dev/null || true; }
IP="$(value WHITE_IP_LISTEN)";          IP="${IP:-127.0.0.1}"
[[ "$IP" == "0.0.0.0" ]] && IP="127.0.0.1"
PORT="$(value WHITE_PORT)";             PORT="${PORT:-8700}"
PORT_QUERY="$(value WHITE_PORT_QUERY)"; PORT_QUERY="${PORT_QUERY:-8701}"
DATA="$(value WHITE_DIR_DATA)";         DATA="${DATA:-./data}"
DATASET="$(value WHITE_ZFS_DATASET)"
LOG="$DATA/updates.log"

mode="${1:-update}"
case "$mode" in
  --try) mode="try" ;;
  --back) mode="back" ;;
  update) ;;
  *) echo "Usage: $0 [--try|--back]" >&2; exit 2 ;;
esac

step() { echo; echo "== $*"; }
note() { echo "$(date -Iseconds) $*" >> "$LOG"; }

# Checks that White really answers. Returns 0 if all is well.
check() {
  python3 - "$IP" "$PORT" "$PORT_QUERY" "$REPO/.env" <<'PY'
import json, sys, time, urllib.request

ip, port, port_query, env = sys.argv[1:5]
token = next((l.split("=", 1)[1].strip() for l in open(env, encoding="utf-8") if l.startswith("WHITE_TOKEN=")), "")
headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


def healthy(p):
    try:
        with urllib.request.urlopen(f"http://{ip}:{p}/health", timeout=4) as r:
            return json.loads(r.read()).get("ok") is True
    except Exception:
        return False


limit = time.time() + 90
while time.time() < limit and not (healthy(port) and healthy(port_query)):
    time.sleep(3)
if not (healthy(port) and healthy(port_query)):
    sys.exit("  /health does not answer on both ports")
order = json.dumps({"text": "how much have I spent this month?", "channel": "api"}).encode()
try:
    with urllib.request.urlopen(urllib.request.Request(f"http://{ip}:{port}/api/message", method="POST",
                                                       data=order, headers=headers), timeout=15) as r:
        via = json.loads(r.read()).get("via")
except Exception as exc:
    sys.exit(f"  the test order fails: {type(exc).__name__}")
if via != "rule:spending":
    sys.exit(f"  the test order gets an odd answer (via={via})")
print(f"  good: /health on {port} and {port_query}, and an order without AI")
PY
}

snapshot() {
  if [[ -n "$DATASET" ]]; then bash scripts/truenas/snapshot_before.sh "$DATASET"
  else echo "  WHITE_ZFS_DATASET is not set: skipping the ZFS snapshot"; fi
}

go_back() {
  if ! docker image inspect "$IMAGE:previous" >/dev/null 2>&1; then
    echo "There is no $IMAGE:previous image: cannot go back alone. Use the backup." >&2
    return 1
  fi
  step "Going back to the previous image"
  docker tag "$IMAGE:previous" "$IMAGE:local"
  docker compose up -d --no-build --force-recreate
  if check; then
    note "BACK to :previous, good"
    echo "White is as it was before."
  else
    note "BACK to :previous, FAILS"
    echo "Not even the previous image answers. Look at: sudo docker compose logs --tail 50" >&2
    return 1
  fi
}

commit="$(git -c safe.directory="$REPO" log --format='%h %s' -1 2>/dev/null || echo 'no git')"

if [[ "$mode" == "try" ]]; then
  step "Trial: nothing is changed"
  failures=0
  for program in docker python3 openssl; do
    command -v "$program" >/dev/null || { echo "  \"$program\" is missing"; failures=1; }
  done
  if [[ -f .env ]]; then echo "  .env present"; else echo "  .env is missing"; failures=1; fi
  if docker compose config -q; then echo "  docker-compose.yml is valid"; else failures=1; fi
  if docker image inspect "$IMAGE:previous" >/dev/null 2>&1; then echo "  there is a :previous image to go back to"
  else echo "  no :previous image yet (the first update creates it)"; fi
  echo "  would deploy: $commit"
  step "White right now"
  check || echo "  (White does not answer at the moment)"
  exit "$failures"
fi

if [[ "$mode" == "back" ]]; then
  snapshot
  go_back
  exit $?
fi

step "1. Snapshot of the data"
snapshot

step "2. Encrypted backup"
python3 scripts/maintenance/backup_white.py create
python3 scripts/maintenance/backup_white.py check last

step "3. Keep the running image"
if docker image inspect "$IMAGE:local" >/dev/null 2>&1; then
  docker tag "$IMAGE:local" "$IMAGE:previous"
  echo "  $IMAGE:local -> $IMAGE:previous"
fi

step "4. Build the new image (with tests)"
if ! docker compose build; then
  note "BUILD FAILED for $commit; White stays as it was"
  echo "The build (or its tests) failed. Nothing that is running has changed." >&2
  docker tag "$IMAGE:previous" "$IMAGE:local" 2>/dev/null || true
  exit 1
fi

step "5. Recreate the containers"
docker compose up -d --no-build --force-recreate

step "6. Check"
if check; then
  note "UPDATED to $commit"
  echo; echo "White updated to: $commit"
else
  note "UPDATE to $commit fails the check; going back"
  echo "The new version does not pass the check." >&2
  go_back
  exit 1
fi
