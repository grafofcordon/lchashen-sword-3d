#!/usr/bin/env python3
"""
Export web-ready GLB models of the Lchashen-type sword subtypes A, B, C.

Each GLB holds two meshes with textured glTF 2.0 PBR (metallic-roughness)
materials generated procedurally by src/textures.py:

    bronze       2048² baseColor / metallicRoughness / normal atlas:
                 cast micro-pitting, longitudinal polishing scratches,
                 smoother cold-hammered bevels, punched herringbone,
                 dark bronze-brown patina (#33281C, #3B3A2C) in the recesses,
                 muted coppery burnish (#9C7444-#B08652) on ribs, edges, rims,
                 plus a per-vertex cavity term (COLOR_0) that darkens every
                 crevice of the hilt.
    wood_inlay   1024² matte aged-oak baseColor / roughness / normal (#2E1B0F).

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
import io
import json
import struct
import sys
import tempfile
from pathlib import Path

import numpy as np
import trimesh
from build123d import export_stl
from PIL import Image
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
import generate_sword as gs  # noqa: E402
import textures as tx  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent

BRONZE_HEX, WOOD_HEX = tx.BRONZE, tx.OAK
BRONZE_DENSITY = 8.8   # g/cm³, 8–12 % Sn tin-bronze (paper p. 9)
OAK_DENSITY = 0.75     # g/cm³, seasoned oak


OAK_MAPS = None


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


def occ_render_mesh(shape, tol: float, ang: float):
    """Render mesh with *exact* surface normals taken from the B-rep.

    Each B-rep face is triangulated by OCC and its nodal normals are
    evaluated on the true surface (not averaged from triangles), so long thin
    triangles from booleans no longer cause lumpy shading, while face
    boundaries (ribs, band edges, grooves) stay crisp because vertices are
    not shared across faces.  Returned as (V, N, F) in the CAD frame
    (mm, Z-up, tip at z = 0)."""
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
    N /= np.linalg.norm(N, axis=1, keepdims=True).clip(1e-12)
    return V, N, F


def to_gltf_frame(V, N, crown_z):
    """mm, Z-up, tip at z=0  ->  m, Y-up, origin at the guard crown."""
    R = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], dtype=float)
    return ((V - [0, 0, crown_z]) @ R.T) * 0.001, N @ R.T


def bronze_uvs(V, N, F):
    """Per-triangle projection into the bands of the bronze atlas (see
    textures.py).  Each triangle goes to the band of the axis its normal is
    closest to; vertices on a band boundary are duplicated.  Returns
    (V, N, F, uv, src) where src indexes the input vertices."""
    fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]])
    fn /= np.linalg.norm(fn, axis=1, keepdims=True).clip(1e-12)
    ax, ay, az = np.abs(fn).T
    cen = V[F].mean(1)
    cls = np.zeros(len(F), np.int8)                       # 0 front
    side = (ax > ay * 1.1) & (ax >= az)
    cap = (az > ay * 1.1) & (az > ax)
    inward = side & (fn[:, 0] * cen[:, 0] < 0)            # walls facing the blade axis
    cls[side] = 1
    cls[cap & (fn[:, 2] > 0)] = 2                         # facing the pommel end
    cls[cap & (fn[:, 2] < 0)] = 4                         # facing the point
    in_u = (cen[:, 2] > 386) & (cen[:, 2] < 433)          # zone of the U-shaped recess
    cls[(cap & (fn[:, 2] < 0) & in_u) | (inward & in_u)] = 3
    key = V.shape[0] * cls[:, None].astype(np.int64) + F    # (class, vertex) pairs
    uniq, inv = np.unique(key.ravel(), return_inverse=True)
    src = uniq % V.shape[0]
    vcls = uniq // V.shape[0]
    P, Nn = V[src], N[src]
    x, y, z = P.T
    ua = np.where(vcls == 1, tx.SIDE_U + y * np.sign(x + 1e-9), x)
    za = z.copy()
    za = np.where(vcls == 2, tx.CAP_UP + y, za)
    za = np.where(vcls == 3, tx.CAP_U + y, za)
    za = np.where(vcls == 4, tx.CAP_DN + y, za)
    return P, Nn, inv.reshape(-1, 3), tx.bronze_uv(ua, za), src


def wood_uvs(V, N):
    """Box projection for the oak (grain along the length, 40 mm tile)."""
    side = np.abs(N[:, 0]) > np.abs(N[:, 1])
    a = np.where(side, V[:, 1], V[:, 0])
    return np.column_stack([a, -V[:, 2]]) / tx.WOOD_TILE_MM


def cavity(V, N, mesh: trimesh.Trimesh, radius=2.2, n_samples=400_000, seed=3):
    """Per-vertex concavity in [0, 1]: the fraction of the surface within
    `radius` mm that rises above the vertex's tangent plane.  Flat or convex
    surfaces score 0, the bottoms of grooves and inside corners score high.
    Sampled on the closed (welded) mesh so it is independent of B-rep face
    splits."""
    pts, _ = trimesh.sample.sample_surface_even(mesh, n_samples, seed=seed)
    tree = cKDTree(pts)
    out = np.zeros(len(V))
    for s in range(0, len(V), 20000):
        v, n = V[s:s + 20000], N[s:s + 20000]
        idx = tree.query_ball_point(v + n * 0.05, radius)
        for k, ii in enumerate(idx):
            if len(ii) < 4:
                continue
            d = pts[ii] - v[k]
            h = d @ n[k]
            dist = np.linalg.norm(d, axis=1).clip(1e-6)
            above = np.clip(h / dist - 0.12, 0, None)   # elevation of the neighbourhood
            out[s + k] = above.mean()
    return np.clip(out * 2.4, 0, 1) ** 0.8


# --------------------------------------------------------------------------- #
# Minimal glTF 2.0 binary writer (textures, normals, UVs, vertex colours)
# --------------------------------------------------------------------------- #
class GLB:
    def __init__(self):
        self.bin = bytearray()
        self.j = {"asset": {"version": "2.0", "generator": "lchashen-sword-3d export_web.py"},
                  "scene": 0, "scenes": [{"nodes": []}], "nodes": [], "meshes": [],
                  "materials": [], "textures": [], "images": [], "samplers": [
                      {"magFilter": 9729, "minFilter": 9987, "wrapS": 10497, "wrapT": 10497},
                      {"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071}],
                  "accessors": [], "bufferViews": [], "buffers": []}

    def _view(self, data: bytes, target=None) -> int:
        while len(self.bin) % 4:
            self.bin.append(0)
        bv = {"buffer": 0, "byteOffset": len(self.bin), "byteLength": len(data)}
        if target:
            bv["target"] = target
        self.bin += data
        self.j["bufferViews"].append(bv)
        return len(self.j["bufferViews"]) - 1

    def _accessor(self, a: np.ndarray, ctype: int, typ: str, target, normalized=False, minmax=False):
        acc = {"bufferView": self._view(a.tobytes(), target), "componentType": ctype,
               "count": int(a.shape[0]), "type": typ}
        if normalized:
            acc["normalized"] = True
        if minmax:
            acc["min"] = [float(v) for v in a.min(0)]
            acc["max"] = [float(v) for v in a.max(0)]
        self.j["accessors"].append(acc)
        return len(self.j["accessors"]) - 1

    def texture(self, img: np.ndarray, fmt="JPEG", quality=90, clamp=False) -> int:
        buf = io.BytesIO()
        Image.fromarray(img).save(buf, fmt, quality=quality, optimize=True,
                                  **({"subsampling": 0} if fmt == "JPEG" and quality >= 92 else {}))
        mime = "image/jpeg" if fmt == "JPEG" else "image/png"
        self.j["images"].append({"bufferView": self._view(buf.getvalue()), "mimeType": mime})
        self.j["textures"].append({"sampler": 1 if clamp else 0,
                                   "source": len(self.j["images"]) - 1})
        return len(self.j["textures"]) - 1

    def material(self, m: dict) -> int:
        self.j["materials"].append(m)
        return len(self.j["materials"]) - 1

    def mesh(self, name, V, N, F, uv, mat, color=None):
        attrs = {"POSITION": self._accessor(V.astype(np.float32), 5126, "VEC3", 34962, minmax=True),
                 "NORMAL": self._accessor(N.astype(np.float32), 5126, "VEC3", 34962),
                 "TEXCOORD_0": self._accessor(uv.astype(np.float32), 5126, "VEC2", 34962)}
        if color is not None:
            c = (np.clip(color, 0, 1) * 65535 + 0.5).astype(np.uint16)
            attrs["COLOR_0"] = self._accessor(c, 5123, "VEC3", 34962, normalized=True)
        it = np.uint16 if len(V) < 65536 else np.uint32
        idx = self._accessor(F.astype(it).reshape(-1), 5123 if it is np.uint16 else 5125,
                             "SCALAR", 34963)
        self.j["meshes"].append({"name": name, "primitives": [
            {"attributes": attrs, "indices": idx, "material": mat, "mode": 4}]})
        self.j["nodes"].append({"name": name, "mesh": len(self.j["meshes"]) - 1})
        self.j["scenes"][0]["nodes"].append(len(self.j["nodes"]) - 1)

    def bytes(self) -> bytes:
        while len(self.bin) % 4:
            self.bin.append(0)
        self.j["buffers"] = [{"byteLength": len(self.bin)}]
        js = json.dumps(self.j, separators=(",", ":")).encode()
        js += b" " * (-len(js) % 4)
        total = 12 + 8 + len(js) + 8 + len(self.bin)
        return (struct.pack("<III", 0x46546C67, 2, total)
                + struct.pack("<II", len(js), 0x4E4F534A) + js
                + struct.pack("<II", len(self.bin), 0x004E4942) + bytes(self.bin))


def export_subtype(st: str, out_dir: Path, tol: float, ang: float) -> dict:
    p = gs.SwordParams(subtype=st)
    bronze, wood = gs.build_sword_parts(p)
    mb, mw = tessellate(bronze, tol, ang), tessellate(wood, tol, ang)
    props = gs.physical_properties(mb, p, BRONZE_DENSITY)
    wood_g = mw.volume / 1000.0 * OAK_DENSITY

    print(f"  {st}: textures ...", flush=True)
    b_col, b_mr, b_nrm = tx.bronze_maps(p, gs)
    w_col, w_mr, w_nrm = OAK_MAPS

    glb = GLB()
    m_bronze = glb.material({
        "name": "TinBronze",
        "pbrMetallicRoughness": {
            "baseColorTexture": {"index": glb.texture(b_col, quality=90, clamp=True)},
            "metallicRoughnessTexture": {"index": glb.texture(b_mr, quality=88, clamp=True)},
            "metallicFactor": 1.0, "roughnessFactor": 1.0},
        "normalTexture": {"index": glb.texture(b_nrm, quality=92, clamp=True), "scale": 1.0}})
    m_wood = glb.material({
        "name": "AgedOak",
        "pbrMetallicRoughness": {
            "baseColorTexture": {"index": glb.texture(w_col, quality=90)},
            "metallicRoughnessTexture": {"index": glb.texture(w_mr, quality=88)},
            "metallicFactor": 0.0, "roughnessFactor": 1.0},
        "normalTexture": {"index": glb.texture(w_nrm, quality=92), "scale": 0.8}})

    tris = {}
    for name, solid, closed in (("bronze", bronze, mb), ("wood_inlay", wood, mw)):
        V, N, F = occ_render_mesh(solid, tol, ang)
        if name == "bronze":
            print(f"  {st}: cavity term ...", flush=True)
            cav = cavity(V, N, closed)
            V, N, F, uv, src = bronze_uvs(V, N, F)
            cav = cav[src]
            # vertex colour multiplies the atlas: crevices drift to dark patina
            pat = np.array(tx.hex_lin(tx.PATINA)) / np.array(tx.hex_lin(tx.BRONZE))
            color = 1.0 + (np.clip(pat, 0, 1) * 0.9 - 1.0) * cav[:, None]
        else:
            color, uv = None, wood_uvs(V, N)
        Vg, Ng = to_gltf_frame(V, N, p.crown_z)
        glb.mesh(name, Vg, Ng, F, uv, m_bronze if name == "bronze" else m_wood, color)
        tris[name] = int(len(F))

    out = out_dir / f"lchashen_sword_{st}.glb"
    out.write_bytes(glb.bytes())
    size_mb = out.stat().st_size / 1e6

    # round-trip check: the file must re-load with both meshes intact
    back = trimesh.load(str(out))
    assert set(back.geometry) >= {"bronze", "wood_inlay"}, back.geometry.keys()

    info = {
        "file": f"assets/{out.name}",
        "size_mb": round(size_mb, 2),
        "triangles": tris,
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
    global OAK_MAPS
    OAK_MAPS = tx.oak_maps()

    spec_path = a.out / "specs.json"
    specs = json.loads(spec_path.read_text()) if spec_path.exists() else {}
    specs["materials"] = {
        "bronze": {"hex": BRONZE_HEX, "burnished_hex": [tx.BURNISHED_LO, tx.BURNISHED],
                   "burnished_roughness": [0.32, 0.38], "patina_hex": [tx.PATINA, tx.MINERAL],
                   "textures": "2048x2048 baseColor / metallicRoughness / normal",
                   "density_g_cm3": BRONZE_DENSITY},
        "wood_inlay": {"hex": WOOD_HEX, "textures": "1024x1024 baseColor / roughness / normal",
                       "density_g_cm3": OAK_DENSITY},
    }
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
