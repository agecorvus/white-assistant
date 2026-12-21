#!/usr/bin/env python3
"""Packs the converted 3D library into the zip files of a GitHub release.

    python3 build_release.py /models3d --out /tmp/release

Every zip holds `converted/<library>/...` (GLB made by our converters), when needed
`sources/<library>/...` (original GLB, STL and OBJ files that White shows as they are),
the licences and an ATTRIBUTION.txt. It is unpacked straight into `models/models3d/`.
It also writes `index.csv`, with one row per model, and `SHA256SUMS`.
"""
import argparse
import csv
import hashlib
import re
import zipfile
from pathlib import Path

LICENSES = Path(__file__).resolve().parents[2] / "library3d" / "licenses"
MAX_BYTES = 1_900_000_000      # GitHub accepts release files of up to 2 GB
FIXED_DATE = (2026, 1, 1, 0, 0, 0)

LIBRARIES = {
    "kicad-packages3D": {
        "title": "KiCad 3D packages",
        "url": "https://gitlab.com/kicad/libraries/kicad-packages3D",
        "license": "CC-BY-SA 4.0 with the KiCad design exception",
        "author": "The KiCad Library Team and contributors",
        "files": ["KICAD-LICENSE.md"],
    },
    "FreeCAD-library": {
        "title": "FreeCAD parts library",
        "url": "https://github.com/FreeCAD/FreeCAD-library",
        "license": "CC-BY 3.0 (some folders carry their own licence, see OTHER-LICENSES.txt)",
        "author": "Each part belongs to its own author, named in the git history of the source",
        "files": ["FREECAD-LICENSE-Assets.txt"],
    },
    "NASA-3D-Resources": {
        "title": "NASA 3D Resources",
        "url": "https://github.com/nasa/NASA-3D-Resources",
        "license": "Free and without copyright, under the NASA media usage guidelines",
        "author": "NASA and the contributors listed in the source README",
        "files": ["NASA-USAGE.md"],
    },
    "PX4-drones": {
        "title": "PX4 drone models",
        "url": "https://github.com/PX4/PX4-SITL_gazebo-classic",
        "license": "BSD 3-Clause; Apache 2.0 for believer and techpod",
        "author": "The PX4 Development Team and contributors",
        "files": ["BSD-3-Clause.txt", "Apache-2.0.txt"],
    },
}
VISIBLE = {".glb", ".gltf", ".stl", ".obj"}
RENAMED = {"piezas": "parts"}   # folder names of older conversions


def commit(source: Path) -> str:
    """Commit of the source repository the models were converted from (without needing git)."""
    git = source / ".git"
    try:
        head = (git / "HEAD").read_text().strip()
        if not head.startswith("ref: "):
            return head
        ref = head.removeprefix("ref: ")
        if (git / ref).is_file():
            return (git / ref).read_text().strip()
        for line in (git / "packed-refs").read_text().splitlines():
            if line.endswith(ref):
                return line.split()[0]
    except OSError:
        pass
    return "unknown"


def attribution(info: dict, source_commit: str) -> str:
    return (f"{info['title']}\n\nSource:  {info['url']}\nCommit:  {source_commit}\n"
            f"Authors: {info['author']}\nLicence: {info['license']}\n\n"
            "Changes: the original files (STEP, SDF, STL, OBJ, GLB...) were converted to binary glTF\n"
            "(.glb) or decompressed for the White Assistant 3D library. The shapes were not redesigned.\n"
            "This is an unofficial copy: the authors do not endorse it.\n")


def own_licenses(source: Path) -> str:
    """Licences found inside the subfolders of a source, joined in one text."""
    parts = []
    for path in sorted(source.rglob("*")):
        if (path.is_file() and path.parent != source and ".git" not in path.parts
                and re.match(r"(licen[sc]e|copying)", path.name, re.I)):
            text = path.read_text(encoding="utf-8", errors="replace")
            parts.append(f"===== {path.relative_to(source)} =====\n{text}\n")
    return "\n".join(parts)


class Pack:
    """Writes the files of a library, opening a new zip when one gets too big."""

    def __init__(self, out: Path, name: str, extras: dict[str, str]):
        self.out, self.name, self.extras = out, name, extras
        self.paths: list[Path] = []
        self.zip = None
        self._open()

    def _open(self):
        self.close()
        self.paths.append(self.out / f"{self.name}-{len(self.paths) + 1}.zip")
        self.zip = zipfile.ZipFile(self.paths[-1], "w", zipfile.ZIP_DEFLATED, compresslevel=6)
        for name, text in self.extras.items():
            self._write(f"converted/{self.name}/{name}", text.encode())

    def _write(self, name: str, data: bytes):
        entry = zipfile.ZipInfo(name, FIXED_DATE)
        entry.compress_type = zipfile.ZIP_DEFLATED
        entry.external_attr = 0o644 << 16
        self.zip.writestr(entry, data)

    def add(self, name: str, data: bytes) -> str:
        if self.zip.fp.tell() + len(data) > MAX_BYTES:
            self._open()
        self._write(name, data)
        return self.paths[-1].name

    def close(self):
        if self.zip:
            self.zip.close()


def models(base: Path, source: Path, name: str):
    """(path inside the zip, file) of every model: converted ones first, then originals."""
    converted = set()
    for path in sorted(base.rglob("*.glb")):
        relative = path.relative_to(base)
        converted.add(str(relative.with_suffix("")))
        yield "/".join(["converted", name, *(RENAMED.get(p, p) for p in relative.parts)]), path
    if name == "PX4-drones":
        return      # the originals are loose meshes, already inside the converted models
    for path in sorted(source.rglob("*")):
        relative = path.relative_to(source)
        if (path.suffix.lower() in VISIBLE and ".git" not in relative.parts and path.is_file()
                and str(relative.with_suffix("")) not in converted):
            yield "/".join(["sources", name, *relative.parts]), path


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("root", type=Path, help="folder with converted/ and the sources")
    parser.add_argument("--sources", default="sources", help="name of the folder with the source repositories")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--only", action="append", help="pack only this library (can be repeated)")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    rows, zips = [], []
    for name, info in LIBRARIES.items():
        if args.only and name not in args.only:
            continue
        base, source = args.root / "converted" / name, args.root / args.sources / name
        if not base.is_dir():
            print(f"{name}: not found, skipped")
            continue
        extras = {"ATTRIBUTION.txt": attribution(info, commit(source))}
        for file in info["files"]:
            extras[file] = (LICENSES / file).read_text(encoding="utf-8")
        if others := own_licenses(source):
            extras["OTHER-LICENSES.txt"] = others
        pack, count = Pack(args.out, name, extras), 0
        for relative, path in models(base, source, name):
            data = path.read_bytes()
            if len(data) < 100 or data.startswith(b"version https://git-lfs"):
                print(f"  not a model, skipped: {relative}")
                continue
            rows.append([name, relative, len(data), pack.add(relative, data)])
            count += 1
        pack.close()
        zips += pack.paths
        print(f"{name}: {count} models in {len(pack.paths)} zip(s)", flush=True)

    with open(args.out / "index.csv", "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["library", "path", "bytes", "zip"])
        writer.writerows(rows)
    with open(args.out / "SHA256SUMS", "w") as file:
        for path in zips:
            with open(path, "rb") as data:
                file.write(f"{hashlib.file_digest(data, 'sha256').hexdigest()}  {path.name}\n")
    print(f"{len(rows)} models packed in {args.out}")


if __name__ == "__main__":
    main()
