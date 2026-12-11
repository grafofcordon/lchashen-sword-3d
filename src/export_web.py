#!/usr/bin/env python3
"""
Export web-ready GLB models of the Lchashen-type sword subtypes A, B, C.

Each GLB holds two meshes with glTF 2.0 PBR (metallic-roughness) materials:

    bronze       warm golden tin-bronze   #B88A44  metallic 0.92  roughness 0.26
    wood_inlay   dark aged oak            #3E2716  metallic 0.00  roughness 0.78

Units are metres and the frame is glTF's Y-up: the sword stands on its point,
blade axis = +Y, origin at the crown of the U-recess (the "guard"), blade
width along X and thickness along Z.  This is what three.js and
<model-viewer> (WebXR / Scene Viewer / Quick Look) expect, so AR shows the
sword at its true 52 cm length.

Also writes assets/specs.json (dimensions, mass, balance, triangle counts)
for the viewer's museum placard.

    python src/export_web.py                 # A, B, C -> assets/
    python src/export_web.py --subtype C --tolerance 0.05
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

import numpy as np
import trimesh
from build123d import export_stl

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_sword as gs  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent

BRONZE_HEX, WOOD_HEX = "#B88A44", "#3E2716"
BRONZE_DENSITY = 8.8   # g/cm³, 8–12 % Sn tin-bronze (paper p. 9)
OAK_DENSITY = 0.75     # g/cm³, seasoned oak


def srgb_hex_to_linear(hex_color: str) -> list[float]:
    """glTF baseColorFactor is *linear*; convert the sRGB design colour so the
    rendered colour matches the hex value."""
    c = np.array([int(hex_color[i:i + 2], 16) for i in (1, 3, 5)]) / 255.0
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return [round(float(v), 5) for v in lin] + [1.0]


def material(name: str, hex_color: str, metallic: float, roughness: float):
    return trimesh.visual.material.PBRMaterial(
        name=name,
        baseColorFactor=srgb_hex_to_linear(hex_color),
        metallicFactor=metallic,
        roughnessFactor=roughness,
        doubleSided=False,
    )


def tessellate(shape, tol: float, ang: float) -> trimesh.Trimesh:
    """B-rep -> closed triangle mesh (STL path + sliver repair), used for the
    exact mass / volume / centre-of-mass integrals."""
    # OCC's mesher occasionally drops a trimmed patch at one particular
    # tolerance; nudge the tolerance until the repaired mesh is closed.
    for k in (1.0, 1.25, 0.8, 1.5, 2.0):
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "m.stl"
            export_stl(shape, str(f), tolerance=tol * k, angular_tolerance=ang)
            m = trimesh.load_mesh(str(f))
        if not m.is_watertight:
            m = gs.repair_mesh(m)
        if m.is_watertight and m.volume > 0:
            return m
    raise RuntimeError("could not obtain a watertight mesh")


def occ_render_mesh(shape, tol: float, ang: float, crown_z: float) -> trimesh.Trimesh:
    """Render mesh with *exact* surface normals taken from the B-rep.

    Each B-rep face is triangulated by OCC and its nodal normals are
    evaluated on the true surface (not averaged from triangles), so long thin
    triangles from booleans no longer cause lumpy shading, while face
    boundaries (ribs, band edges, grooves) stay crisp because vertices are
    not shared across faces.  Returned in the glTF frame (m, Y-up)."""
    from OCP.BRep import BRep_Tool
    from OCP.BRepLib import BRepLib_ToolTriangulatedShape
    from OCP.BRepMesh import BRepMesh_IncrementalMesh
    from OCP.TopAbs import TopAbs_REVERSED
    from OCP.TopLoc import TopLoc_Location

    BRepMesh_IncrementalMesh(shape.wrapped, tol, False, ang, True)
    Vs, Ns, Fs, off = [], [], [], 0
    for f in shape.faces():
        loc = TopLoc_Location()
        tri = BRep_Tool.Triangulation_s(f.wrapped, loc)
        if tri is None or tri.NbTriangles() == 0:
            continue
        BRepLib_ToolTriangulatedShape.ComputeNormals_s(f.wrapped, tri)
        trsf = loc.Transformation()
        n = tri.NbNodes()
        P = np.empty((n, 3))
        N = np.empty((n, 3))
        for i in range(1, n + 1):
            pt = tri.Node(i).Transformed(trsf)
            d = tri.Normal(i)
            P[i - 1] = (pt.X(), pt.Y(), pt.Z())
            N[i - 1] = (d.X(), d.Y(), d.Z())
        T = np.array([tri.Triangle(i).Get() for i in range(1, tri.NbTriangles() + 1)]) - 1
        if f.wrapped.Orientation() == TopAbs_REVERSED:
            T = T[:, ::-1]
            N = -N
        # safety: the nodal normals must agree with the triangle winding
        fn = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
        if np.einsum("ij,ij->i", fn, N[T].mean(1)).sum() < 0:
            N = -N
        Vs.append(P); Ns.append(N); Fs.append(T + off)
        off += n
    V, N, F = np.vstack(Vs), np.vstack(Ns), np.vstack(Fs)
    # mm, Z-up, tip at z=0  ->  m, Y-up, origin at the guard crown
    V = V - [0, 0, crown_z]
    R = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], dtype=float)
    V = (V @ R.T) * 0.001
    N = N @ R.T
    N /= np.linalg.norm(N, axis=1, keepdims=True).clip(1e-12)
    return trimesh.Trimesh(V, F, vertex_normals=N, process=False)


def export_subtype(st: str, out_dir: Path, tol: float, ang: float) -> dict:
    p = gs.SwordParams(subtype=st)
    bronze, wood = gs.build_sword_parts(p)
    mb, mw = tessellate(bronze, tol, ang), tessellate(wood, tol, ang)
    props = gs.physical_properties(mb, p, BRONZE_DENSITY)
    wood_g = mw.volume / 1000.0 * OAK_DENSITY

    scene = trimesh.Scene()
    for name, solid, mat in (
        ("bronze", bronze, material("TinBronze", BRONZE_HEX, 0.92, 0.26)),
        ("wood_inlay", wood, material("AgedOak", WOOD_HEX, 0.0, 0.78)),
    ):
        g = occ_render_mesh(solid, tol, ang, p.crown_z)
        g.visual = trimesh.visual.TextureVisuals(material=mat)
        scene.add_geometry(g, node_name=name, geom_name=name)

    out = out_dir / f"lchashen_sword_{st}.glb"
    out.write_bytes(trimesh.exchange.gltf.export_glb(scene, include_normals=True))
    size_mb = out.stat().st_size / 1e6

    # round-trip check: the file must re-load with both meshes intact
    back = trimesh.load(str(out))
    assert set(back.geometry) >= {"bronze", "wood_inlay"}, back.geometry.keys()

    info = {
        "file": f"assets/{out.name}",
        "size_mb": round(size_mb, 2),
        "triangles": {k: int(len(scene.geometry[k].faces)) for k in ("bronze", "wood_inlay")},
        "watertight": {"bronze": bool(mb.is_watertight), "wood_inlay": bool(mw.is_watertight)},
        "length_mm": round(float(mb.extents[2]), 1),
        "max_width_mm": round(float(mb.extents[0]), 1),
        "blade_length_mm": p.blade_length,
        "hilt_length_mm": p.hilt_length,
        "guard_width_mm": p.guard_width,
        "pommel_diameter_mm": p.pommel_diameter,
        "bronze_volume_cm3": round(props["volume_cm3"], 2),
        "bronze_mass_g": round(props["mass_g"], 0),
        "wood_volume_cm3": round(mw.volume / 1000.0, 2),
        "wood_mass_g": round(wood_g, 1),
        "balance_below_guard_mm": round(props["pob_from_guard_mm"], 1),
        "com_from_tip_mm": round(props["com"][2], 1),
    }
    print(f"  {st}: {out.name}  {size_mb:.2f} MB  "
          f"bronze {info['triangles']['bronze']} tris / oak {info['triangles']['wood_inlay']} tris, "
          f"{info['bronze_mass_g']:.0f} g bronze + {wood_g:.1f} g oak, "
          f"balance {info['balance_below_guard_mm']} mm below guard")
    return info


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--subtype", choices=["A", "B", "C", "all"], default="all")
    ap.add_argument("--out", type=Path, default=ROOT / "assets")
    ap.add_argument("--tolerance", type=float, default=0.03, help="chord tolerance, mm")
    ap.add_argument("--angular", type=float, default=0.2, help="angular tolerance, rad")
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)

    spec_path = a.out / "specs.json"
    specs = json.loads(spec_path.read_text()) if spec_path.exists() else {}
    specs.setdefault("materials", {
        "bronze": {"hex": BRONZE_HEX, "metallic": 0.92, "roughness": 0.26,
                   "density_g_cm3": BRONZE_DENSITY},
        "wood_inlay": {"hex": WOOD_HEX, "metallic": 0.0, "roughness": 0.78,
                       "density_g_cm3": OAK_DENSITY},
    })
    specs.setdefault("subtypes", {})
    for st in (["A", "B", "C"] if a.subtype == "all" else [a.subtype]):
        info = export_subtype(st, a.out, a.tolerance, a.angular)
        if info["size_mb"] >= 10:
            raise SystemExit(f"{info['file']} is {info['size_mb']} MB (limit 10 MB): "
                             "raise --tolerance")
        specs["subtypes"][st] = info
    spec_path.write_text(json.dumps(specs, indent=2))
    print(f"specs -> {spec_path}")


if __name__ == "__main__":
    main()
