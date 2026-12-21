#!/usr/bin/env bash
# Downloads White's 3D library, already converted, from the GitHub releases of the project.
#
#   bash library3d/download.sh                      everything
#   bash library3d/download.sh starter              only the small set in this repository (no download)
#   bash library3d/download.sh NASA-3D-Resources    one library (or several)
#
# Libraries: kicad-packages3D  FreeCAD-library  NASA-3D-Resources  PX4-drones
# Target:    WHITE_DIR_MODELS (default ./models), folder models3d/
# Every file is checked against SHA256SUMS. Repeating it only downloads what changed.
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
target="${WHITE_DIR_MODELS:-$here/../models}/models3d"
release="${WHITE_LIBRARY_URL:-https://github.com/agecorvus/white-assistant/releases/download/library3d-v1}"
for tool in curl unzip sha256sum; do
  command -v "$tool" >/dev/null || { echo "Please install '$tool' first."; exit 1; }
done
mkdir -p "$target"

if [[ "${1:-}" == "starter" ]]; then
  cp -r "$here/starter/." "$target/"
  echo "Starter set copied to $target"
  exit 0
fi

sums="$(curl -fsSL "$release/SHA256SUMS")"
wanted=("$@")
(( ${#wanted[@]} )) || wanted=(PX4-drones FreeCAD-library kicad-packages3D NASA-3D-Resources)

for library in "${wanted[@]}"; do
  lines="$(grep "  $library-[0-9]*\.zip$" <<< "$sums" || true)"
  [[ -n "$lines" ]] || { echo "There is no library called '$library'"; exit 1; }
  while read -r sum file; do
    mark="$target/.$file.sha256"
    if [[ -f "$mark" && "$(cat "$mark")" == "$sum" ]]; then echo "$file is up to date"; continue; fi
    echo "Downloading $file"
    curl -fL --retry 3 -C - -o "$target/$file.part" "$release/$file"
    if ! echo "$sum  $target/$file.part" | sha256sum -c --quiet; then
      rm -f "$target/$file.part"
      echo "$file arrived damaged. Run this again."; exit 1
    fi
    unzip -qo "$target/$file.part" -d "$target"
    rm -f "$target/$file.part"
    echo "$sum" > "$mark"
  done <<< "$lines"
done
echo "Done. The library is in $target. White indexes it the next time it starts."
