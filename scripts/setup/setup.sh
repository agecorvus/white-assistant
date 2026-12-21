#!/usr/bin/env bash
# First-time setup: creates the .env with fresh tokens and the data folders. Safe to repeat.
#
# Usage:  sudo bash scripts/setup/setup.sh
#
# It never overwrites an existing .env and starts nothing. The tokens are written to the .env
# without being shown; read WHITE_TOKEN from there when the panel asks for it.
set -euo pipefail
cd "$(dirname "$0")/../.."

if [[ -f .env ]]; then
  echo ".env already exists: leaving it as it is."
else
  cp .env.example .env
  chmod 600 .env
  python3 - <<'PY'
import re, secrets
path = ".env"
text = open(path, encoding="utf-8").read()
for name in ("WHITE_TOKEN", "AGENT_TOKEN"):
    text = re.sub(rf"(?m)^{name}=$", f"{name}={secrets.token_urlsafe(48)}", text)
with open(path, "w", encoding="utf-8") as f:
    f.write(text)
PY
  echo ".env created with new tokens (permissions 600)."
fi

value() { awk -F= -v k="$1" '$1==k{sub(/^[^=]*=/, ""); print; exit}' .env; }
data="$(value WHITE_DIR_DATA)";     data="${data:-./data}"
vault="$(value WHITE_DIR_VAULT)";   vault="${vault:-./vault}"
models="$(value WHITE_DIR_MODELS)"; models="${models:-./models}"

# The container runs as an unprivileged user (568, "apps" on TrueNAS): it must own what it writes to.
uid="$(value WHITE_UID)"; uid="${uid:-568}"
mkdir -p "$data/logs" "$vault/80-White" "$models"/{voice,whisper,encyclopedia,models3d,usb}
gid="$(value WHITE_GID)"; gid="${gid:-568}"
chown -R "$uid:$gid" "$data" "$vault/80-White"
chmod 750 "$data"
echo "Folders ready: $data, $vault/80-White, $models"

cat <<'TXT'

Next:
  1. Open .env and set at least WHITE_IP_LISTEN, WHITE_URL_PANEL and MACHINES.
  2. Optional: sudo bash scripts/setup/put_key.sh   (API key, typed without being shown)
  3. sudo docker compose up -d --build
TXT
