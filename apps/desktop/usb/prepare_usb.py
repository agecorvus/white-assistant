"""Prepara la carpeta del White portátil (USB para Windows) sin tocar Windows.

Se ejecuta en el TrueNAS (dentro de un contenedor con Python y pip):
    python preparar_usb.py --app apps/escritorio --salida /srv/white/usb

Hace:
1. Python «embeddable» oficial de python.org para Windows (64 bits) en `python/`.
2. Las dependencias como ruedas de Windows (`pip download --platform win_amd64`),
   descomprimidas en `python/Lib/site-packages` (nada se compila ni se instala).
3. La app de escritorio en `app/`, White.bat y el LÉEME en la raíz, `datos/` vacía.
4. cloudflared.exe (para entrar desde fuera por Cloudflare Access), si se pide.
5. Un zip con todo: se descomprime en el USB y listo.

No lleva ningún secreto: el token se pone (cifrado) la primera vez que se abre White.bat.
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
                # Lo que pide pywebview en Windows (pywebview va aparte, sin dependencias: una
                # de ellas, proxy_tools, solo existe como código fuente y se copia a mano).
                "bottle", "typing_extensions", "pythonnet>=3"]
EAR = ["faster-whisper>=1.0"]
EXTENSIONS_APP = {".py", ".js", ".html", ".css", ".md", ".example", ".svg", ".txt"}


def lower(url: str, target: Path) -> Path:
    print("Bajando", url)
    with urllib.request.urlopen(url, timeout=300) as r, open(target, "wb") as f:
        shutil.copyfileobj(r, f)
    print(f"  {target.stat().st_size / 1e6:.1f} MB, sha256 {hashlib.sha256(target.read_bytes()).hexdigest()[:16]}…")
    return target


def wheels(packages: list[str], folder: Path) -> list[Path]:
    windows = ["--only-binary=:all:", "--platform", "win_amd64", "--python-version", "3.12", "--implementation", "cp"]
    pip = [sys.executable, "-m", "pip", "download", "--quiet", "-d", str(folder)]
    subprocess.run(pip + windows + packages, check=True)
    subprocess.run(pip + windows + ["--no-deps", "pywebview>=5.0"], check=True)
    # proxy_tools: Python puro sin rueda; se baja el código fuente y se copia su módulo.
    source = folder / "source"
    source.mkdir(exist_ok=True)
    import json
    with urllib.request.urlopen("https://pypi.org/pypi/proxy_tools/json", timeout=60) as r:
        info = json.load(r)
    sdist = next(u for u in info["urls"] if u["packagetype"] == "sdist")
    target = lower(sdist["url"], source / sdist["filename"])
    if hashlib.sha256(target.read_bytes()).hexdigest() != sdist["digests"]["sha256"]:
        raise SystemExit("proxy_tools: la suma sha256 no coincide con la de PyPI")
    return sorted(folder.glob("*.whl")) + sorted(source.glob("proxy_tools-*.tar.gz"))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--app", type=Path, required=True)
    ap.add_argument("--output", type=Path, required=True)
    ap.add_argument("--without-ear", action="store_true", help="sin faster-whisper (unos 150 MB menos)")
    ap.add_argument("--without-cloudflared", action="store_true")
    a = ap.parse_args()

    base = a.output / "White"
    if base.exists():
        shutil.rmtree(base)
    (base / "data").mkdir(parents=True)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        # 1. Python portátil.
        with zipfile.ZipFile(lower(URL_PYTHON, tmp / "python.zip")) as z:
            z.extractall(base / "python")
        pth = next((base / "python").glob("python3*._pth"))
        pth.write_text(pth.read_text().replace("#import site", "import site") + "Lib\\site-packages\n..\\app\n")
        # 2. Dependencias (ruedas de Windows, descomprimidas tal cual).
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
        print(f"{len(listing)} ruedas:", ", ".join(w.name.split("-")[0] for w in listing))
    # 3. La app y el lanzador.
    for f in sorted(a.app.rglob("*")):
        rel = f.relative_to(a.app)
        if (f.is_file() and f.suffix in EXTENSIONS_APP and rel.parts[0] != "usb"
                and not any(p.startswith(".") or p == "__pycache__" for p in rel.parts) and not f.name.startswith("test_")):
            (base / "app" / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, base / "app" / rel)
    bat = (a.app / "usb" / "White.bat").read_text(encoding="utf-8").replace("\r\n", "\n")
    (base / "White.bat").write_bytes(bat.replace("\n", "\r\n").encode("utf-8"))  # CRLF de Windows
    shutil.copy2(a.app / "usb" / "README_USB.md", base / "LÉEME.md")
    # 4. cloudflared (fuera de casa).
    if not a.without_cloudflared:
        lower(URL_CLOUDFLARED, base / "cloudflared.exe")
    # 5. Zip.
    zipf = a.output / "White-USB.zip"
    if zipf.exists():
        zipf.unlink()
    shutil.make_archive(str(zipf.with_suffix("")), "zip", a.output, "White")
    total = sum(f.stat().st_size for f in base.rglob("*") if f.is_file())
    print(f"Listo: {base} ({total / 1e6:.0f} MB) y {zipf} ({zipf.stat().st_size / 1e6:.0f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
