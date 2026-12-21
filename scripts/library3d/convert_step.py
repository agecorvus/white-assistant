"""Converts the STEP files of the 3D library to GLB (browsers cannot open STEP).

It runs in a throw-away container with cascadio (OpenCascade):
  sudo docker run --rm --cpus 2 -v /path/to/models3d:/m -v "$PWD/scripts/library3d:/s:ro" python:3.12-slim \
      sh -c "pip install -q cascadio numpy && python /s/convert_step.py /m"
- It can be resumed: it skips what already has a .glb of the current QUALITY (list in
  converted/quality_<QUALITY>.txt). Raising the quality redoes everything, writing to a temporary
  file that is swapped in at the end: the library keeps serving the old ones meanwhile.
- The originals are not touched: it writes to <root>/converted/<library>/<same path>.glb
- Failures are listed in converted/failures.txt; delete a line to retry that file.
"""

import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

# Each file in its own process: a broken STEP can bring the whole of OpenCascade down.
# Mesh quality: the angle matters most (0.5 rad left visible facets on the cylinders;
# 0.12 rad, about 7 degrees, leaves them round). About 3 times heavier, still small.
QUALITY = "v2"
ONE = ("import cascadio, sys; cascadio.step_to_glb(sys.argv[1], sys.argv[2], tol_linear=0.005, "
       "tol_angular=0.12, include_materials=True)")  # OpenCascade writes the GLB in metres (the panel turns it into cm)

root = Path(sys.argv[1])
sources, output = root / "sources", root / "converted"
output.mkdir(exist_ok=True)
steps = sorted(p for p in sources.rglob("*") if p.suffix.lower() in (".step", ".stp") and ".git" not in p.parts)
failed_before = set()
if (output / "failures.txt").exists():
    failed_before = {l.split("\t")[0] for l in (output / "failures.txt").read_text(encoding="utf-8").splitlines()}
listing_quality = output / f"quality_{QUALITY}.txt"
already_done = set(listing_quality.read_text(encoding="utf-8").splitlines()) if listing_quality.exists() else set()
pending = []
for p in steps:
    rel = str(p.relative_to(sources))
    target = (output / p.relative_to(sources)).with_suffix(".glb")
    if rel not in already_done and rel not in failed_before:
        pending.append((p, target))
print(f"{len(steps)} STEP; pending {len(pending)}; failed before {len(failed_before)}", flush=True)


def convert(par):
    p, target = par
    target.parent.mkdir(parents=True, exist_ok=True)
    temporal = target.with_name(target.name + ".tmp")
    try:
        r = subprocess.run([sys.executable, "-c", ONE, str(p), str(temporal)], capture_output=True, text=True, timeout=180)
        if r.returncode == 0 and temporal.exists() and temporal.stat().st_size > 0:
            temporal.replace(target)
            return None
        reason = (r.stderr.strip().splitlines() or ["no output"])[-1][:200]
    except subprocess.TimeoutExpired:
        reason = "over 180 s"
    temporal.unlink(missing_ok=True)
    # If there was one of the previous quality it stays: better than nothing.
    return f"{p.relative_to(sources)}\t{reason}"


done = failures = 0
start = time.time()
with open(output / "failures.txt", "a", encoding="utf-8") as f_failures, \
        open(listing_quality, "a", encoding="utf-8") as f_done, ThreadPoolExecutor(max_workers=2) as pool:
    for i, (par, failure) in enumerate(zip(pending, pool.map(convert, pending)), 1):
        if not failure:
            f_done.write(str(par[0].relative_to(sources)) + "\n")
            f_done.flush()
        if failure:
            failures += 1
            f_failures.write(failure + "\n")
            f_failures.flush()
        else:
            done += 1
        if i % 200 == 0:
            print(f"{i}/{len(pending)}, done {done}, failures {failures}, {time.time() - start:.0f} s", flush=True)
print(f"Finished: converted now {done}, failures {failures}", flush=True)
