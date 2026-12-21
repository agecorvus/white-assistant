#!/usr/bin/env bash
# Decompresses the Draco GLB files of the 3D library (see decompress_draco.mjs). Safe to repeat.
# Usage: sudo bash scripts/library3d/decompress_draco.sh [./models/models3d]
set -euo pipefail
ROOT="$(realpath "${1:-./models/models3d}")"
HERE="$(cd "$(dirname "$0")" && pwd)"
docker run --rm --cpus 2 --memory 3g -v "$ROOT:/m" -v "$HERE/decompress_draco.mjs:/app/d.mjs:ro" \
  -w /app node:22-alpine sh -c \
  "npm i -s --no-fund --no-audit @gltf-transform/core@4 @gltf-transform/extensions@4 draco3dgltf@1 >/dev/null && node d.mjs /m"
