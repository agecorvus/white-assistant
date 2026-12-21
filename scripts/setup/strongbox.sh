#!/usr/bin/env bash
# White's encrypted strongbox (brain/white/strongbox.py). This is the only way in for secrets:
# typed hidden, never through the chat, the shell history or "ps".
#
# Usage (on the server, from the repository folder):
#   sudo bash scripts/setup/strongbox.sh init                      # creates STRONGBOX_KEY in the .env (once)
#   sudo bash scripts/setup/strongbox.sh save router --user admin --purpose "Read the router's devices"
#   sudo bash scripts/setup/strongbox.sh list
#   sudo bash scripts/setup/strongbox.sh remove router
#
# "init" only writes to the .env; White reads it when it restarts. The other commands go to the
# white-brain container, which holds the key.
#
# WARNING: without STRONGBOX_KEY the box cannot be opened. Keep a copy of the .env somewhere else.
set -euo pipefail

env_file="$(cd "$(dirname "$0")/../.." && pwd)/.env"
container="white-brain"
command="${1:-}"
[[ $# -gt 0 ]] && shift

usage() { sed -n '5,9p' "$0" | sed 's/^# *//'; exit 2; }

in_container() {
  if ! docker inspect -f '{{.State.Running}}' "$container" 2>/dev/null | grep -q true; then
    echo "The $container container is not running." >&2
    exit 1
  fi
  docker exec -i "$container" python -m white.strongbox "$@"
}

case "$command" in
  init)
    [[ -f "$env_file" ]] || { echo "Cannot find $env_file" >&2; exit 1; }
    if grep -qE '^STRONGBOX_KEY=.+' "$env_file"; then
      echo "STRONGBOX_KEY is already in the .env: not changing it (the box would not open with another key)."
      exit 0
    fi
    # The key is generated and written inside Python: it never reaches the screen.
    python3 - "$env_file" <<'PY'
import base64, re, secrets, sys
path = sys.argv[1]
line = "STRONGBOX_KEY=" + base64.b64encode(secrets.token_bytes(32)).decode()
text = open(path, encoding="utf-8").read()
if re.search(r"(?m)^STRONGBOX_KEY=", text):
    text = re.sub(r"(?m)^STRONGBOX_KEY=.*$", lambda _m: line, text)
else:
    text = text.rstrip("\n") + "\n\n# White's strongbox (scripts/setup/strongbox.sh). It does not open without this.\n" + line + "\n"
with open(path, "w", encoding="utf-8") as f:   # same file: keeps the owner
    f.write(text)
PY
    chmod 600 "$env_file"
    echo "STRONGBOX_KEY created in $env_file (not shown)."
    echo "White will use it after restarting. Keep a copy of the .env outside this server."
    ;;
  save)
    [[ $# -ge 1 ]] || usage
    read -rsp "Type or paste the secret for \"$1\" and press Enter (it will not be shown): " secret
    echo
    read -rsp "Once more, to check: " again
    echo
    [[ -n "$secret" ]] || { echo "Nothing was typed. Not saved." >&2; exit 1; }
    if [[ "$secret" != "$again" ]]; then
      unset secret again
      echo "They do not match. Not saved." >&2; exit 1
    fi
    unset again
    # Through standard input: it does not show up in "ps" or in the history.
    printf '%s' "$secret" | in_container save "$@"
    unset secret
    ;;
  list)
    in_container list
    ;;
  remove)
    [[ $# -eq 1 ]] || usage
    read -rp "Remove \"$1\" from the strongbox? It cannot be undone. Type \"yes\": " answer
    [[ "$answer" == "yes" ]] || { echo "Nothing removed."; exit 0; }
    in_container remove "$1"
    ;;
  *)
    usage
    ;;
esac
