#!/usr/bin/env python3
"""Worker for the on-demand 3D model generator (CadQuery).

The brain leaves jobs in <data>/cad/queue/<id>.py (CadQuery code written by the AI). This script,
run every minute by cron on the host, executes them INSIDE an isolated container (image
white-cad:local: no network, read-only except the output folder, 1 GB and 90 s) and leaves:
  - converted/Generated/<id>.glb  (metres, Y up; the panel scales it)
  - <data>/cad/done/<id>.json     ({"ok": true|false, "message": "..."})

Usage: sudo python3 scripts/library3d/cad_worker.py   (needs docker)
Set WHITE_DATA and WHITE_MODELS3D if your folders are not under /srv/white.
"""
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

DATA = pathlib.Path(os.environ.get("WHITE_DATA", "/srv/white/data")) / "cad"
OUTPUT = pathlib.Path(os.environ.get("WHITE_MODELS3D", "/srv/white/models3d")) / "converted" / "Generated"

# Inside the container: runs the code, takes `result` and exports to GLB (mm -> m, Z up -> Y up).
RUNNER = r'''
import sys, cadquery as cq, trimesh, numpy as np
src = open("/in/job.py").read()
ns = {"cq": cq, "cadquery": cq}
exec(compile(src, "job.py", "exec"), ns)
res = ns.get("result")
if res is None:
    raise SystemExit("The code must leave the model in a variable called `result`.")
if isinstance(res, cq.Assembly):
    res = res.toCompound()
elif hasattr(res, "val"):
    res = cq.Compound.makeCompound([o for o in res.vals() if hasattr(o, "wrapped")]) if len(res.vals()) > 1 else res.val()
verts, tris = res.tessellate(0.05, 0.2)
if not tris:
    raise SystemExit("The model is empty.")
v = np.array([[p.x, p.y, p.z] for p in verts]) / 1000.0
v = v[:, [0, 2, 1]] * np.array([1, 1, -1])
m = trimesh.Trimesh(v, np.array(tris), process=True)
m.apply_translation(-np.array([m.bounds[:, 0].mean(), m.bounds[0, 1], m.bounds[:, 2].mean()]))
m.visual.vertex_colors = [150, 190, 220, 255]
m.export("/out/model.glb")
print(len(m.faces), "faces")
'''


def process(job: pathlib.Path) -> None:
    id_ = job.stem
    done = DATA / "done" / f"{id_}.json"
    with tempfile.TemporaryDirectory() as t:
        inside, out = pathlib.Path(t, "in"), pathlib.Path(t, "out")
        inside.mkdir()
        out.mkdir()
        out.chmod(0o777)
        shutil.copy(job, inside / "job.py")
        (inside / "runner.py").write_text(RUNNER)
        try:
            r = subprocess.run(
                ["docker", "run", "--rm", "--network", "none", "--read-only", "--memory", "1g", "--cpus", "2",
                 "--user", "65534", "-e", "HOME=/tmp", "--tmpfs", "/tmp", "-v", f"{inside}:/in:ro", "-v", f"{out}:/out",
                 "white-cad:local", "python", "/in/runner.py"],
                capture_output=True, text=True, timeout=90)
            ok = r.returncode == 0 and (out / "model.glb").exists()
            lines = (r.stdout if ok else (r.stderr or r.stdout)).strip().splitlines()
            message = lines[-1] if lines else ""
            if ok:
                OUTPUT.mkdir(parents=True, exist_ok=True)
                shutil.copy(out / "model.glb", OUTPUT / f"{id_}.glb")
        except subprocess.TimeoutExpired:
            ok, message = False, "It took more than 90 s: simplify the model."
    done.write_text(json.dumps({"ok": ok, "message": message[-300:]}, ensure_ascii=False))
    job.unlink()


def main() -> int:
    for d in ("queue", "done"):
        (DATA / d).mkdir(parents=True, exist_ok=True)
    for job in sorted((DATA / "queue").glob("*.py")):
        process(job)
    return 0


if __name__ == "__main__":
    sys.exit(main())
