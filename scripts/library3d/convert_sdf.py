"""Converts SDF models (Gazebo/PX4) with .dae/.stl meshes to GLB, with one named node per part.

Usage (inside a python image with: pip install trimesh lxml pycollada numpy scipy):
  python convert_sdf.py <models_folder> <output_folder> [model ...]
The jinja templates of the SDF are stripped (their values are ignored): only poses, scales and meshes count.
"""
import math
import os
import re
import sys

import numpy as np
import trimesh
from lxml import etree


def clean(txt):
    txt = re.sub(r"\{#.*?#\}", "", txt, flags=re.S)
    txt = re.sub(r"\{%.*?%\}", "", txt, flags=re.S)
    txt = re.sub(r"\{\{.*?\}\}", "0", txt, flags=re.S)
    return txt


def matrix(pose):
    v = [float(x) for x in (pose or "0 0 0 0 0 0").split()[:6]]
    v += [0.0] * (6 - len(v))
    m = trimesh.transformations.euler_matrix(v[3], v[4], v[5], "sxyz")
    m[:3, 3] = v[:3]
    return m


def text(el, path):
    r = el.find(path)
    return r.text.strip() if r is not None and r.text else None


def load(root, uri):
    path = uri.split("://", 1)[-1]
    path = os.path.join(root, path)
    if not os.path.exists(path):
        return None
    esc = trimesh.load(path, force="scene")
    return esc


def convert(root_models, name, output):
    d = os.path.join(root_models, name)
    sdf = next((f for f in os.listdir(d) if f.endswith((".sdf", ".sdf.jinja"))), None)
    if not sdf:
        return None
    tree = etree.fromstring(clean(open(os.path.join(d, sdf), encoding="utf-8").read()).encode(),
                             etree.XMLParser(recover=True))
    scene = trimesh.Scene()
    parts = {}
    n = 0
    for link in tree.iter("link"):
        lname = (link.get("name") or "part").strip("/").replace("/", "_")
        mlink = matrix(text(link, "pose"))
        for vis in link.findall("visual"):
            mesh = vis.find("geometry/mesh")
            if mesh is None:
                continue
            uri = text(mesh, "uri")
            esc = load(root_models, uri) if uri else None
            if esc is None or not len(esc.geometry):
                continue
            s = [float(x) for x in (text(mesh, "scale") or "1 1 1").split()]
            sc = np.diag(s + [1.0])
            m = mlink @ matrix(text(vis, "pose")) @ sc
            # trimesh already applies the up axis of the .dae; Gazebo's SDF uses Z up
            node = f"{lname}_{vis.get('name','v')}".replace(" ", "_")
            geo = esc.to_geometry() if hasattr(esc, "to_geometry") else esc.dump(concatenate=True)
            scene.add_geometry(geo, node_name=node, transform=m)
            # Loose part (one per different mesh), centred on its own origin, to mount it by hand.
            stem = os.path.splitext(os.path.basename(uri))[0]
            if stem not in parts:
                g2 = geo.copy()
                g2.apply_transform(matrix(text(vis, "pose")) @ sc)
                g2.apply_translation(-g2.bounds.mean(axis=0))
                g2.apply_transform(trimesh.transformations.rotation_matrix(-math.pi / 2, [1, 0, 0]))
                parts[stem] = g2
            n += 1
    if not n:
        # Jinja templates that pick the mesh with variables (propellers...): no reliable poses, but the
        # meshes/ folder has the parts. The body is the largest mesh; the others are loose parts.
        folder = os.path.join(d, "meshes")
        body = None
        if os.path.isdir(folder):
            for f in sorted(os.listdir(folder)):
                if not f.lower().endswith((".dae", ".stl")):
                    continue
                esc = trimesh.load(os.path.join(folder, f), force="scene")
                if not len(esc.geometry):
                    continue
                geo = esc.to_geometry() if hasattr(esc, "to_geometry") else esc.dump(concatenate=True)
                g2 = geo.copy()
                g2.apply_translation(-g2.bounds.mean(axis=0))
                g2.apply_transform(trimesh.transformations.rotation_matrix(-math.pi / 2, [1, 0, 0]))
                parts[os.path.splitext(f)[0]] = g2
                size = float(max(geo.extents))
                if body is None or size > body[0]:
                    body = (size, name + "_body", geo)
        if body is None:
            return None
        scene.add_geometry(body[2], node_name=body[1])
        n = 1
    os.makedirs(output, exist_ok=True)
    out = os.path.join(output, name + ".glb")
    # Z up (Gazebo) -> Y up (glTF)
    scene.apply_transform(trimesh.transformations.rotation_matrix(-math.pi / 2, [1, 0, 0]))
    scene.export(out)
    dp = os.path.join(output, "parts", name)
    os.makedirs(dp, exist_ok=True)
    for stem, g in parts.items():
        trimesh.Scene(g).export(os.path.join(dp, stem + ".glb"))
    return out, n, len(parts)


if __name__ == "__main__":
    root, output = sys.argv[1], sys.argv[2]
    names = sys.argv[3:] or sorted(os.listdir(root))
    for nom in names:
        try:
            r = convert(root, nom, output)
            print(nom, "->", r if r else "no meshes")
        except Exception as e:
            print(nom, "FAILURE", type(e).__name__, str(e)[:100])
