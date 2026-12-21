# 3D library

Thousands of free 3D models, already converted so that a browser (or White's workshop) can open
them: electronic components, motors, screws and bearings, drones, satellites and rovers.

![Some of the models in the library](preview.jpg)

## What there is

| Library | Models | Zip | What it has | Licence | Source |
|---|---|---|---|---|---|
| `kicad-packages3D` | 7,258 | 1.5 GB | Chips, connectors, resistors, displays, relays, sensors | CC-BY-SA 4.0 with design exception | [KiCad](https://gitlab.com/kicad/libraries/kicad-packages3D) |
| `FreeCAD-library` | 3,073 | 750 MB | Motors, servos, boards, bearings, pulleys, profiles, screws, furniture | CC-BY 3.0, each part by its own author | [FreeCAD](https://github.com/FreeCAD/FreeCAD-library) |
| `NASA-3D-Resources` | 599 | 1.6 GB | Satellites, rovers, rockets, space stations, tools | Free of copyright, NASA usage guidelines | [NASA](https://github.com/nasa/NASA-3D-Resources) |
| `PX4-drones` | 85 | 27 MB | Drones and planes, whole and in separate parts | BSD-3 and Apache 2.0 | [PX4](https://github.com/PX4/PX4-SITL_gazebo-classic) |

- **[`starter/`](starter/)**: a small selection of 39 models, inside this repository, to try things out.
- **The complete library**: it is too big for git, so it is in the
  [`library3d-v1` release](https://github.com/agecorvus/white-assistant/releases/tag/library3d-v1) as zip files.
  In total: **11,015 models**, about 3.9 GB to download. `index.csv`, in the same release, lists every model and the zip it is in.

## Download it

You need `curl`, `unzip` and several GB of free space. From the root of the repository:

```bash
bash library3d/download.sh
```

Only one library, or only the small selection:

```bash
bash library3d/download.sh PX4-drones
bash library3d/download.sh starter
```

The models go to `models/models3d/` (or to `WHITE_DIR_MODELS`, the same variable used in `.env`).
Restart White and they appear in the search box of the workshop. You can also open the release in a
browser, download a zip and use the models in Blender, three.js or any program that reads glTF.

## Units and orientation

| Library | Units | Up |
|---|---|---|
| KiCad and FreeCAD, `.glb` | metres | Z |
| FreeCAD, original `.stl` | millimetres | Z |
| PX4 | metres | Y |
| NASA | they vary from model to model | Y (`.glb`), Z (`.stl`) |

White corrects all this by itself when it loads a model.

## Convert it yourself

[`scripts/library3d/`](../scripts/library3d/) has everything used to make it:

| Script | What it does |
|---|---|
| `download_library.sh` | Downloads the original repositories (tens of GB) |
| `convert_step.py`, `cad_worker.py` | STEP files to GLB, keeping the colours |
| `convert_sdf.py` | Assembles the PX4 models from their loose meshes |
| `decompress_draco.sh` | Removes Draco compression, so no extra decoder is needed |
| `copy_starter.sh` | Fills `starter/` from the list in `starter.txt` |
| `build_release.py` | Packs everything into the zip files of the release |

## Licences

**The MIT licence of White does not cover these models.** Each library keeps its own, in
[`licenses/`](licenses/), and every zip has its licence and an `ATTRIBUTION.txt` with the exact
commit of the source. If you share them:

- **KiCad**: name the source and share your version of the library under CC-BY-SA 4.0. Using the
  models inside your own design does not oblige you to anything.
- **FreeCAD**: name the author of each part. You can find them in the git history of the source.
- **NASA**: name NASA as the source, and do not suggest that it endorses you or use its logos.
- **PX4**: keep the copyright notice and the licence.

The only change made to the models was converting their format. This is an unofficial copy, and
none of these projects endorses it. If you are the author of a model and want it corrected or
removed, open an issue.
