#!/usr/bin/env bash
# Copies the logins of ONE Bitwarden folder into White's strongbox.
# White never connects to your Bitwarden: you decide what goes in by moving it to that folder.
#
# Once, beforehand:
#   1. In Bitwarden, create a folder called "White" and move there only what you want to hand over.
#   2. bitwarden.com > Settings > Security > Keys > "API key": note client_id and client_secret.
#   3. sudo bash scripts/setup/strongbox.sh init   (if you have not done it yet)
#
# Usage (on the server, from the repository folder):
#   sudo bash scripts/setup/import_bitwarden.sh            # folder "White"
#   sudo bash scripts/setup/import_bitwarden.sh "Other"    # another folder
#
# It asks for client_id, client_secret and your master password with hidden typing. Nothing is
# kept: neither the master password nor the API key touch the disk, the history or "ps". The
# passwords go through pipes to the box and are never printed. The Bitwarden CLI runs in a
# temporary container (node:22-alpine) that is deleted at the end.
set -euo pipefail

folder="${1:-White}"
container="white-brain"

docker inspect -f '{{.State.Running}}' "$container" 2>/dev/null | grep -q true \
  || { echo "The $container container is not running." >&2; exit 1; }
command -v jq >/dev/null || { echo "jq is missing on this machine." >&2; exit 1; }

read -rsp "Bitwarden client_id (hidden): " BW_CLIENTID; echo
read -rsp "Bitwarden client_secret (hidden): " BW_CLIENTSECRET; echo
read -rsp "Bitwarden master password (hidden): " BW_PASSWORD; echo
# Pasting often adds spaces or line breaks: remove them.
BW_CLIENTID="${BW_CLIENTID//[[:space:]]/}"; BW_CLIENTSECRET="${BW_CLIENTSECRET//[[:space:]]/}"
BW_PASSWORD="${BW_PASSWORD%$'\r'}"
[[ "$BW_CLIENTID" == user.* ]] || echo "Warning: client_id should start with \"user.\"." >&2
[[ -n "$BW_CLIENTSECRET" && -n "$BW_PASSWORD" ]] || { echo "client_secret or master password missing: run it again." >&2; exit 1; }
export BW_CLIENTID BW_CLIENTSECRET BW_PASSWORD

echo "Reading the folder \"$folder\"... (the first time it downloads the CLI)"
items="$(docker run --rm -e BW_CLIENTID -e BW_CLIENTSECRET -e BW_PASSWORD -e FOLDER="$folder" node:22-alpine sh -c '
  set -e
  npm i -g @bitwarden/cli >/dev/null 2>&1 && apk add --no-cache jq >/dev/null 2>&1
  bw login --apikey --passwordenv BW_PASSWORD </dev/null 2>&1 | sed "s/^/  [login] /" >&2 || true
  S="$(bw unlock --passwordenv BW_PASSWORD --raw </dev/null 2>&1)" || true
  case "$S" in
    ""|*" "*) echo "  [unlock] ${S:-no answer}" >&2
              echo "Bitwarden could not be unlocked (see the messages above)." >&2; exit 4;;
  esac
  bw sync --session "$S" >/dev/null
  ID="$(bw list folders --session "$S" | jq -r --arg f "$FOLDER" "map(select((.name|ascii_downcase)==(\$f|ascii_downcase)))[0].id // empty")"
  [ -n "$ID" ] || { echo "There is no folder \"$FOLDER\" in Bitwarden." >&2; bw logout >/dev/null 2>&1 || true; exit 3; }
  bw list items --folderid "$ID" --session "$S" \
    | jq -c ".[] | select(.type==1) | {n:.name, u:(.login.username // \"\"), p:(.login.password // \"\")}"
  bw logout >/dev/null 2>&1 || true
')"
unset BW_CLIENTID BW_CLIENTSECRET BW_PASSWORD

[[ -n "$items" ]] || { echo "The folder \"$folder\" has no logins."; exit 0; }

saved=0
while IFS= read -r line; do
  # The box only accepts a-z 0-9 - _ . in names: lower case, no accents, no spaces.
  name="$(jq -r .n <<<"$line" | iconv -f UTF-8 -t ASCII//TRANSLIT 2>/dev/null | tr 'A-Z ' 'a-z-' | tr -cd 'a-z0-9._-' | sed 's/^[^a-z0-9]*//' | cut -c1-40)"
  user="$(jq -r .u <<<"$line")"
  [[ -n "$name" ]] || continue
  if jq -r .p <<<"$line" | tr -d '\n' | docker exec -i "$container" python -m white.strongbox save "$name" --user "$user" --purpose "Imported from Bitwarden"; then
    saved=$((saved+1))
  else
    echo "  Not saved: \"$(jq -r .n <<<"$line")\" (no password; perhaps only a passkey or a note)." >&2
  fi
done <<<"$items"
unset items line
echo "Done: $saved entries in the box. See them with: sudo bash scripts/setup/strongbox.sh list"
