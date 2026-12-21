#!/usr/bin/env bash
# Looks for things that resemble a key or a password in text folders. It only says WHERE (file and
# line) and never prints the value.
# Usage: bash scripts/maintenance/scan_secrets.sh [folder ...]   (default: the repository)
set -u
cd "$(dirname "$0")/../.."
folders=("$@"); [ ${#folders[@]} -eq 0 ] && folders=(.)
pattern='(sk-ant-[A-Za-z0-9_-]{20,}|AIza[0-9A-Za-z_-]{30,}|ghp_[A-Za-z0-9]{30,}|xox[baprs]-[A-Za-z0-9-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|(password|passwd|token|secret|api_?key)[A-Za-z_]*[ ]*[:=][ ]*["'"'"'][A-Za-z0-9/+_.-]{16,}["'"'"'])'
found=0
while IFS=: read -r file line _; do
  echo "possible secret: $file:$line"; found=$((found+1))
done < <(grep -rInE --exclude-dir=.git --exclude-dir=vendor --exclude-dir=node_modules --exclude='*.example' \
          --exclude='.env' --exclude='*.glb' --exclude='*.lock' -e "$pattern" "${folders[@]}" 2>/dev/null)
echo "Done. Possible secrets: $found (there may be false positives; no value is shown)."
[ "$found" -eq 0 ]
