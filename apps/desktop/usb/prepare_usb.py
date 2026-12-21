#!/usr/bin/env python3
"""Builds the folder of the portable White (USB stick for Windows) without needing Windows.

Run it on any machine with Python and pip:
    python prepare_usb.py --app apps/desktop --output /tmp/white-usb

It does:
1. The official "embeddable" Python for Windows (64 bit) from python.org, in `python/`.
2. The dependencies as Windows wheels (`pip download --platform win_amd64`), unpacked into
   `python/Lib/site-packages` (nothing is compiled or installed).
3. The desktop app in `app/`, White.bat and the README at the root, and an empty `data/`.
4. cloudflared.exe (to get in from outside through Cloudflare Access), unless you skip it.
5. A zip with everything: unzip it onto the stick.

There is no secret in it: the token is added (encrypted) the first time White.bat is opened.
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

PYTHON = "3.12.8"
URL_PYTHON = f"https://www.python.org/ftp/python/{PYTHON}/python-{PYTHON}-embed-amd64.zip"
URL_CLOUDFLARED = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe"
DEPENDENCIES = ["cryptography>=42", "sounddevice>=0.4.6", "numpy>=1.26",
                # What pywebview needs on Windows (pywebview goes apart, without dependencies: one of
                # them, proxy_tools, only exists as source code and is copied by hand).
                "bottle", "typing_extensions", "pythonnet>=3"]
EAR = ["faster-whisper>=1.0"]
EXTENSIONS_APP = {".py", ".js", ".html", ".css", ".md", ".example", ".svg", ".txt"}


def lower(url: str, target: Path) -> Path:
    print("Downloading", url)
    with urllib.request.urlopen(url, timeout=300) as r, open(target, "wb") as f:
        shutil.copyfileobj(r, f)
    print(f"  {target.stat().st_size / 1e6:.1f} MB, sha256 {hashlib.sha256(target.read_bytes()).hexdigest()[:16]}…")
    return target


def wheels(packages: list[str], folder: Path) -> list[Path]:
    windows = ["--only-binary=:all:", "--platform", "win_amd64", "--python-version", "3.12", "--implementation", "cp"]
    pip = [sys.executable, "-m", "pip", "download", "--quiet", "-d", str(folder)]
    subprocess.run(pip + windows + packages, check=True)
    subprocess.run(pip + windows + ["--no-deps", "pywebview>=5.0"], check=True)
    # proxy_tools: pure Python without a wheel; download the source and copy its module.
    source = folder / "source"
    source.mkdir(exist_ok=True)
    import json
    with urllib.request.urlopen("https://pypi.org/pypi/proxy_tools/json", timeout=60) as r:
        info = json.load(r)
    sdist = next(u for u in info["urls"] if u["packagetype"] == "sdist")
    target = lower(sdist["url"], source / sdist["filename"])
    if hashlib.sha256(target.read_bytes()).hexdigest() != sdist["digests"]["sha256"]:
        raise SystemExit("proxy_tools: the sha256 sum does not match PyPI's")
    return sorted(folder.glob("*.whl")) + sorted(source.glob("proxy_tools-*.tar.gz"))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", type=Path, required=True)
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--without-ear", action="store_true", help="without faster-whisper (about 150 MB less)")
    ap.add_argument("--without-cloudflared", action="store_true")
    a = ap.parse_args()

    base = a.output / "White"
    if base.exists():
        shutil.rmtree(base)
    (base / "data").mkdir(parents=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        # 1. Portable Python.
        with zipfile.ZipFile(lower(URL_PYTHON, tmp / "python.zip")) as z:
            z.extractall(base / "python")
        pth = next((base / "python").glob("python3*._pth"))
        pth.write_text(pth.read_text().replace("#import site", "import site") + "Lib\\site-packages\n..\\app\n")
        # 2. Dependencies (Windows wheels, unpacked as they are).
        sp = base / "python" / "Lib" / "site-packages"
        sp.mkdir(parents=True)
        listing = wheels(DEPENDENCIES + ([] if a.without_ear else EAR), tmp / "wheels")
        for w in listing:
            if w.name.endswith(".tar.gz"):
                import tarfile
                with tarfile.open(w) as t:
                    for m in t.getmembers():
                        portions = Path(m.name).parts
                        if m.isfile() and "proxy_tools" in portions[1:-1] and m.name.endswith(".py"):
                            target = sp / Path(*portions[portions.index("proxy_tools", 1):])
                            target.parent.mkdir(parents=True, exist_ok=True)
                            target.write_bytes(t.extractfile(m).read())
                continue
            with zipfile.ZipFile(w) as z:
                z.extractall(sp)
        print(f"{len(listing)} wheels:", ", ".join(w.name.split("-")[0] for w in listing))
    # 3. The app and the launcher.
    for f in sorted(a.app.rglob("*")):
        rel = f.relative_to(a.app)
        if (f.is_file() and f.suffix in EXTENSIONS_APP and rel.parts[0] != "usb"
                and not any(p.startswith(".") or p == "__pycache__" for p in rel.parts) and not f.name.startswith("test_")):
            (base / "app" / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, base / "app" / rel)
    bat = (a.app / "usb" / "White.bat").read_text(encoding="utf-8").replace("\r\n", "\n")
    (base / "White.bat").write_bytes(bat.replace("\n", "\r\n").encode("utf-8"))  # Windows line endings
    shutil.copy2(a.app / "usb" / "README_USB.md", base / "README.md")
    # 4. cloudflared (away from home).
    if not a.without_cloudflared:
        lower(URL_CLOUDFLARED, base / "cloudflared.exe")
    # 5. Zip.
    zipf = a.output / "White-USB.zip"
    if zipf.exists():
        zipf.unlink()
    shutil.make_archive(str(zipf.with_suffix("")), "zip", a.output, "White")
    total = sum(f.stat().st_size for f in base.rglob("*") if f.is_file())
    print(f"Ready: {base} ({total / 1e6:.0f} MB) and {zipf} ({zipf.stat().st_size / 1e6:.0f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
