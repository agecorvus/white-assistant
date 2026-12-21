#!/usr/bin/env bash
# Copies the models listed in library3d/starter.txt from a full library to library3d/starter/.
# Usage: bash scripts/library3d/copy_starter.sh <folder with converted libraries>
set -euo pipefail
from="${1:?folder with the converted libraries}"
repo="$(cd "$(dirname "$0")/../.." && pwd)"
grep -v '^#' "$repo/library3d/starter.txt" | while IFS= read -r model; do
  [[ -n "$model" ]] || continue
  mkdir -p "$repo/library3d/starter/converted/$(dirname "$model")"
  cp "$from/$model" "$repo/library3d/starter/converted/$model"
done
du -sh "$repo/library3d/starter"
