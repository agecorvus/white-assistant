#!/usr/bin/env bash
# Downloads the free 3D model libraries used by the workshop. They are big (tens of GB).
#
# Usage: bash scripts/library3d/download_library.sh [target]   (default: ./models/models3d)
# - Safe to repeat: a library that is already there is updated; one that was cut off is retried.
# - It does not fill the disk: before each one it checks that MIN_FREE_GB (default 100) are left.
# - Each library keeps its own licence: they are listed in LICENSES.md in the target folder.
set -uo pipefail

target="${1:-./models/models3d}"
min_free="${MIN_FREE_GB:-100}"
sources="$target/sources"
mkdir -p "$sources"
log="$target/downloads.log"
licenses="$target/LICENSES.md"

# name|url|license|category
LIBRARIES=(
  "kicad-packages3D|https://gitlab.com/kicad/libraries/kicad-packages3D.git|CC-BY-SA 4.0 with design exception|electronics"
  "FreeCAD-library|https://github.com/FreeCAD/FreeCAD-library.git|CC-BY 3.0 / LGPL depending on the part|mechanics"
  "PX4-drones|https://github.com/PX4/PX4-SITL_gazebo-classic.git|BSD-3 (PX4 SITL Gazebo)|drones"
  "NASA-3D-Resources|https://github.com/nasa/NASA-3D-Resources.git|Free to use from NASA, no endorsement implied|space"
)

free_gb() { df -BG --output=avail "$target" | tail -1 | tr -dc '0-9'; }
note() { echo "$(date '+%F %T') $*" | tee -a "$log"; }

for line in "${LIBRARIES[@]}"; do
  IFS='|' read -r name url license category <<< "$line"
  if (( $(free_gb) < min_free )); then
    note "STOP: less than $min_free GB free before $name"
    exit 1
  fi
  dir="$sources/$name"
  if git -C "$dir" rev-parse HEAD >/dev/null 2>&1 && [[ -d "$dir/.git" ]]; then
    note "Updating $name"
    git -C "$dir" pull -q --depth 1 || note "WARNING: could not update $name"
  elif [[ -d "$dir" ]]; then
    note "SKIPPED $name: $dir already exists and is not a git copy (it may come from library3d/download.sh)"
    continue
  else
    note "Downloading $name ($category, $license)"
    for attempt in 1 2 3; do
      rm -rf "$dir.partial"
      if git clone -q --depth 1 "$url" "$dir.partial"; then mv "$dir.partial" "$dir"; break; fi
      note "$name: attempt $attempt failed"; sleep 30
    done
  fi
  if [[ -d "$dir" ]]; then note "OK $name: $(du -sh "$dir" | cut -f1)"; else note "FAILED $name"; fi
  [[ -f "$licenses" ]] || printf '| Library | Category | License | Source |\n|---|---|---|---|\n' > "$licenses"
  grep -q "^| $name |" "$licenses" || echo "| $name | $category | $license | $url |" >> "$licenses"
done
note "Finished. Free: $(free_gb) GB"
