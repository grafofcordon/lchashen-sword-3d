#!/usr/bin/env python3
"""
Parametric CAD generator for Late Bronze Age Lchashen-type swords.

Reference: Semyan, Sargsyan, Soghomonyan, Chechushkov & Vardanyan (2026),
"Late Bronze Age Swords of the Lchashen-type: Typology, Technology, and
Experimental Reconstruction of Use", Open Archaeology 12(1): 20250093.

Baseline = the Burial I sword (paper p. 3, Figs. 3-4):
    total length 520 mm, blade 430 mm, hilt 90 mm,
    guard (blade-hilt junction) 45 mm wide, pommel 36 mm diameter.
Profiles that the paper only gives as drawings/photos (blade taper, grip waist,
collar, shape of the U-recess arms) were measured from Figure 4 at
~0.89 mm/px and are documented next to each parameter below.

Subtypes (paper p. 2):
    A  open U-shaped / semicircular recess + hilt with longitudinal relief ribs
    B  widened horizontal band with geometric (zig-zag) relief at the junction,
       hilt still ribbed
    C  transitional: hilt with folded / raised borders framing recessed panels
       for wooden inlays, joined to the blade by the U-shaped recess

Coordinate system (mm): Z = sword axis (tip at z=0, pommel top at z=520),
X = blade width, Y = blade thickness.  The "guard" reference for the point of
balance is the crown of the U-recess, z = blade_length (430 mm).

Usage
    python generate_sword.py                      # subtypes A, B, C + preview
    python generate_sword.py --subtype A --split  # plus printable sections
    python generate_sword.py --help
"""
from __future__ import annotations

import argparse
import math
import sys
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
ROOT = Path(__file__).resolve().parent.parent   # repository root

from build123d import (
    Axis, Box, Cylinder, Face, Part, Pos, Rot, Spline,
    Vertex, Wire, Polyline, export_step, export_stl, extrude, fillet, loft, revolve, scale,
)

# --------------------------------------------------------------------------- #
# Parameters
# --------------------------------------------------------------------------- #


@dataclass
class SwordParams:
    """All dimensions in millimetres. Defaults = Burial I specimen."""

    subtype: str = "A"

    # --- overall (paper p. 3) ---------------------------------------------
    total_length: float = 520.0
    blade_length: float = 430.0          # tip -> crown of the U-recess
    guard_width: float = 45.0            # max width of the junction
    pommel_diameter: float = 36.0

    # --- blade plan (Fig. 4: ~32 mm at the shoulders, ~22 mm at 100 mm) ----
    blade_base_half_width: float = 16.5  # at z = blade_length
    blade_tip_half_width: float = 9.6    # linear taper extrapolated to z = 0
    point_length: float = 60.0           # length of the ogival thrusting point
    point_exponent: float = 0.75         # ogive fullness (lower = blunter)

    # --- blade section (Fig. 4 section icon, p. 4 text) ---------------------
    midrib_thickness_base: float = 7.0   # total thickness on the midrib
    midrib_thickness_tip: float = 3.2
    edge_thickness: float = 0.8          # printable "sharp" edge
    secondary_rib_pos: float = 0.42      # fraction of half-width
    fuller_pos: float = 0.22
    blade_segments: int = 16             # ruled loft segments (mesh fidelity)
    section_points: int = 36             # points per half-profile

    # --- blade-hilt junction --------------------------------------------
    junction_thickness: float = 11.0     # at the crown
    arm_tip_thickness: float = 4.5       # at the tips of the lateral arms
    arm_length: float = 52.0             # arms descend this far below crown
    junction_fillet: float = 1.2

    # --- grip (Fig. 4: waist 19.4 mm, collar 24 mm at ~460 mm) -----------
    grip_bottom_z: float = 448.0
    collar_z: float = 461.0
    grip_waist_half_width: float = 9.7
    grip_top_half_width: float = 13.5
    grip_depth_ratio: float = 0.82       # thickness / width of grip
    grip_superellipse_n: float = 2.6

    # --- pommel (mushroom, 36 mm) ---------------------------------------
    pommel_neck_z: float = 502.0
    pommel_rim_z: float = 512.0
    pommel_cross_groove: bool = True     # quartered top, Fig. 3 top views

    # --- 3D printing split ------------------------------------------------
    bed_size: float = 256.0
    bed_margin: float = 8.0
    allow_diagonal: bool = True
    pin_diameter: float = 2.0            # 1.75 mm filament or 2 mm steel pin
    pin_clearance: float = 0.2
    pin_depth: float = 12.0              # per side
    min_wall: float = 1.0

    @property
    def hilt_length(self) -> float:
        return self.total_length - self.blade_length

    @property
    def crown_z(self) -> float:
        return self.blade_length


# --------------------------------------------------------------------------- #
# Blade
# --------------------------------------------------------------------------- #


def blade_half_width(p: SwordParams, z: float) -> float:
    """Plan-view half width: linear taper with an ogival point."""
    s = min(max(z / p.blade_length, 0.0), 1.0)
    hw = p.blade_tip_half_width + (p.blade_base_half_width - p.blade_tip_half_width) * s
    if z < p.point_length:
        t = 1.0 - z / p.point_length
        hw *= max(1.0 - t * t, 0.0) ** p.point_exponent
    return hw


def blade_midrib_half_thickness(p: SwordParams, z: float) -> float:
    s = min(max(z / p.blade_length, 0.0), 1.0)
    tc = 0.5 * (p.midrib_thickness_tip + (p.midrib_thickness_base - p.midrib_thickness_tip) * s)
    if z < p.point_length:  # thin the midrib into the point as well
        t = 1.0 - z / p.point_length
        tc = max(tc * (1.0 - t * t) ** 0.45, 0.5 * p.edge_thickness + 0.05)
    return tc


def section_shape(p: SwordParams, u: np.ndarray) -> np.ndarray:
    """Relative half-thickness (0 at the edge, 1 on the midrib) of the
    multi-ribbed profile: central midrib, narrow fullers, secondary ribs and
    bevelled edges (cf. the section icon of Fig. 4)."""
    a = np.abs(u)
    lens = 0.62 * (1.0 - a ** 1.6)
    midrib = 0.38 * np.exp(-((a / 0.09) ** 2))
    ribs = 0.16 * np.exp(-(((a - p.secondary_rib_pos) / 0.06) ** 2))
    fuller = -0.10 * np.exp(-(((a - p.fuller_pos) / 0.07) ** 2))
    return np.clip(lens + midrib + ribs + fuller, 0.0, None)


def blade_half_thickness(p: SwordParams, z: float, u: np.ndarray) -> np.ndarray:
    e = 0.5 * p.edge_thickness
    return e + (blade_midrib_half_thickness(p, z) - e) * section_shape(p, u)


def blade_section_points(p: SwordParams, z: float) -> list[tuple[float, float, float]]:
    """Closed ring of points (top surface right->left, bottom left->right)."""
    n = p.section_points
    # cosine spacing -> denser sampling at the edges where curvature is high
    u = np.cos(np.linspace(0.0, math.pi, n))          # 1 -> -1
    hw = blade_half_width(p, z)
    h = blade_half_thickness(p, z, u)
    top = [(hw * ui, hi, z) for ui, hi in zip(u, h)]
    bot = [(hw * ui, -hi, z) for ui, hi in zip(u[::-1], h[::-1])]
    pts = top + bot[1:-1]
    return pts


def _blade_face(p: SwordParams, z: float, k: float = 1.0) -> Face:
    zz = min(z, p.crown_z)
    pts = [(x * k, y, z) for x, y, _ in blade_section_points(p, zz)]
    return Face(Wire([Spline(*pts, periodic=True)]))


def make_blade(p: SwordParams) -> Part:
    """Multi-ribbed blade built from three lofts that share their end faces:

    * point   (tip vertex -> point_length): smooth loft through closely and
      evenly spaced stations, giving the ogival thrusting point;
    * body    (point_length -> crown): plan width and thickness both taper
      linearly, so *ruled* lofts between stations are exact and free of the
      ripples an interpolating loft produces;
    * tang    (crown -> crown+14): buried in the junction, narrowing so it
      never pierces the junction surface (integral-casting scenario).
    """
    zp = p.point_length
    zs_point = list(np.linspace(1.0, zp, 9))
    point = loft([Vertex(0, 0, 0)] + [_blade_face(p, z) for z in zs_point])
    # several ruled segments (still exact for a linear taper): keeps each
    # B-spline face small, which OCC's mesher handles far more reliably once
    # the faces are trimmed by the junction booleans
    zb = np.linspace(zp, p.crown_z, p.blade_segments + 1)
    body = None
    for z0, z1 in zip(zb[:-1], zb[1:]):
        seg = loft([_blade_face(p, z0), _blade_face(p, z1)], ruled=True)
        body = seg if body is None else body + seg
    tang = loft([_blade_face(p, p.crown_z), _blade_face(p, p.crown_z + 6, 0.85),
                 _blade_face(p, p.crown_z + 14, 0.6)], ruled=True)
    return point + body + tang


# --------------------------------------------------------------------------- #
# Hilt helpers
# --------------------------------------------------------------------------- #


def superellipse_face(a: float, b: float, z: float, n: float, npts: int = 40,
                      cx: float = 0.0, cy: float = 0.0) -> Face:
    t = np.linspace(0, 2 * math.pi, npts, endpoint=False)
    c, s = np.cos(t), np.sin(t)
    x = a * np.sign(c) * np.abs(c) ** (2.0 / n)
    y = b * np.sign(s) * np.abs(s) ** (2.0 / n)
    pts = [(cx + xi, cy + yi, z) for xi, yi in zip(x, y)]
    return Face(Wire([Spline(*pts, periodic=True)]))


def grip_half_width(p: SwordParams, z: float) -> float:
    """Elongated grip, narrowed in the centre, flared at both ends (Fig. 4)."""
    zs = [p.grip_bottom_z - 4, p.collar_z, 470, 480, 490, 497, p.pommel_neck_z + 4]
    ws = [11.0, 10.2, p.grip_waist_half_width, p.grip_waist_half_width,
          10.8, 12.3, p.grip_top_half_width]
    return float(np.interp(z, zs, ws))


def grip_half_depth(p: SwordParams, z: float) -> float:
    return grip_half_width(p, z) * p.grip_depth_ratio


def grip_surface_y(p: SwordParams, z: float, x: float) -> float:
    """Y of the grip surface at lateral position x (superellipse)."""
    a, b, n = grip_half_width(p, z), grip_half_depth(p, z), p.grip_superellipse_n
    r = min(abs(x) / a, 1.0)
    return b * (1.0 - r ** n) ** (1.0 / n)


def rod(path: list[tuple[float, float, float]], r: float) -> Part:
    """Smooth rod through 3D points (loft of circles normal to Z)."""
    faces = []
    for x, y, z in path:
        faces.append(superellipse_face(r, r, z, 2.0, 16, x, y))
    return loft(faces)


def make_grip(p: SwordParams) -> Part:
    n = p.grip_superellipse_n
    zs = np.linspace(p.grip_bottom_z - 4, p.pommel_neck_z + 4, 9)
    return loft([superellipse_face(grip_half_width(p, z), grip_half_depth(p, z), z, n)
                 for z in zs])


def make_collar(p: SwordParams) -> Part:
    """Moulded ring between grip and junction (Fig. 4, ~24 mm wide)."""
    z0 = p.collar_z
    n = p.grip_superellipse_n
    secs = []
    for dz, grow in [(-2.6, 0.4), (-1.3, 1.5), (0.0, 2.0), (1.3, 1.5), (2.6, 0.4)]:
        a = grip_half_width(p, z0 + dz) + grow
        secs.append(superellipse_face(a, a * p.grip_depth_ratio + 0.2 * grow, z0 + dz, n))
    return loft(secs)


def make_pommel(p: SwordParams) -> Part:
    """Massive mushroom-shaped pommel merging smoothly into the grip."""
    R = p.pommel_diameter / 2.0
    z0, zr, zt = p.pommel_neck_z, p.pommel_rim_z, p.total_length
    r_neck = p.grip_top_half_width + 0.8
    outline = Spline(
        (r_neck, 0, z0), (r_neck + 1.0, 0, z0 + 4.0), (R - 3.0, 0, zr - 2.5),
        (R, 0, zr + 1.0), (R - 1.5, 0, zt - 2.6), (R * 0.55, 0, zt - 0.5), (0, 0, zt),
        tangents=[(0.05, 0, 1), (-1, 0, 0)],
    )
    prof = wire_of(Polyline((0, 0, zt), (0, 0, z0 - 2), (r_neck, 0, z0 - 2), (r_neck, 0, z0)),
                   outline)
    body = revolve(Face(prof), Axis.Z, 360)
    if p.pommel_cross_groove:
        # quartered top (Fig. 3 top views): two shallow grooves following
        # the dome = slab ∩ (pommel - pommel scaled about its base)
        base = Pos(0, 0, z0 - 2)
        inner = base * scale(Pos(0, 0, -(z0 - 2)) * body, by=0.93)
        shell = body - inner
        hz = zt + 2 - (zr + 1.5)
        groove = Box(p.pommel_diameter + 4, 2.2, hz) + Box(2.2, p.pommel_diameter + 4, hz)
        groove = Pos(0, 0, zr + 1.5 + hz / 2) * groove
        cut = shell & groove
        body = body - cut
    return body


# --------------------------------------------------------------------------- #
# Blade-hilt junction
# --------------------------------------------------------------------------- #


def wire_of(*items) -> Wire:
    """Join edges / wires (e.g. Spline + Polyline) into one wire."""
    edges = []
    for it in items:
        edges += list(it.edges())
    return Wire(edges)


def _xz_face(right_pts_outer, right_pts_inner, sharp_tip=True) -> Face:
    """Mirror-symmetric face in the XZ plane from right-half point lists.
    outer: from top centre-line point down to the arm tip;
    inner: from the arm tip up to the crown on the centre line (U-recess)."""
    def P(x, z):
        return (x, 0.0, z)
    outer_r = [P(x, z) for x, z in right_pts_outer]
    outer_l = [P(-x, z) for x, z in reversed(right_pts_outer)]
    edges = [Spline(*outer_r)]
    if right_pts_inner:
        inner_r = [P(x, z) for x, z in right_pts_inner]
        inner_l = [P(-x, z) for x, z in reversed(right_pts_inner)]
        # inner recess is one smooth U through the crown
        edges.append(Spline(*(inner_r + inner_l[1:]), tangents=None))
    edges.append(Spline(*outer_l))
    return Face(wire_of(*edges))


def junction_outline(p: SwordParams) -> Face:
    """Front-view outline of the U-shaped junction (subtypes A and C):
    flared shoulders (45 mm) with two curved lateral arms framing the base of
    the blade; the recess is open so the blade base stays visible."""
    c = p.crown_z
    G = p.guard_width / 2.0
    L = p.arm_length
    outer = [  # (x, z), from the centre top down to the arm tip
        (0.0, c + 26), (10.6, c + 24), (11.2, c + 17), (13.5, c + 9),
        (17.5, c + 1), (G, c - 13), (G - 0.3, c - 22),
        (G - 2.5, c - 34), (G - 5.0, c - 44), (G - 6.5, c - L),
    ]
    inner = [  # tip -> crown (right half); the arms overlap the blade edges
        (G - 6.5, c - L), (G - 8.6, c - 44), (G - 9.4, c - 32),
        (G - 10.6, c - 18), (G - 14.0, c - 7), (G - 18.0, c - 2.2), (0.0, c),
    ]
    # Spline needs distinct start/end: drop the duplicated centre point
    return _xz_face(outer, inner)


def band_outline(p: SwordParams) -> Face:
    """Front-view outline for subtype B: widened horizontal band."""
    c = p.crown_z
    G = p.guard_width / 2.0 + 1.0
    pts = [(0.0, c + 26), (10.6, c + 24), (11.2, c + 17), (13.5, c + 11),
           (18.5, c + 6), (G, c + 3)]
    right = [(x, 0, z) for x, z in pts]
    left = [(-x, 0, z) for x, z in reversed(pts)]
    edges = [
        Spline(*right),
        Polyline((G, 0, c + 3), (G, 0, c - 12), (-G, 0, c - 12), (-G, 0, c + 3)),
        Spline(*left),
    ]
    return Face(wire_of(*edges))


def thickness_envelope(p: SwordParams, z_lo: float, z_hi: float, band: bool) -> Part:
    """YZ profile extruded along X: full thickness at the crown, tapering
    towards the arm tips so the arms hug the blade shoulders."""
    c = p.crown_z
    T = p.junction_thickness / 2.0
    t_tip = p.arm_tip_thickness / 2.0
    if band:
        zs = [z_lo - 1, c - 13, c - 12, c + 5, c + 15, z_hi + 1]
        ts = [T + 0.6, T + 0.6, T + 0.6, T + 0.6, T - 1.0, T - 1.5]
    else:
        zs = [z_lo - 1, c - p.arm_length + 6, c - 24, c - 6, c + 5, c + 15, z_hi + 1]
        ts = [t_tip, t_tip + 0.6, T - 2.0, T, T, T - 1.0, T - 1.5]
    right = [(0.0, t, z) for z, t in zip(zs, ts)]
    left = [(0.0, -t, z) for z, t in reversed(list(zip(zs, ts)))]
    if band:  # the band needs flat faces for its ornament
        face = Face(wire_of(Polyline(*right, *left, close=True)))
    else:     # smooth taper: no creases for the fillet to trip over
        face = Face(wire_of(Spline(*right), Polyline(right[-1], left[0]),
                            Spline(*left), Polyline(left[-1], right[0])))
    # Face lies in the YZ plane -> extrude along X
    return extrude(face, amount=p.guard_width, both=True)


def make_junction(p: SwordParams) -> Part:
    band = p.subtype == "B"
    outline = band_outline(p) if band else junction_outline(p)
    slab = extrude(outline, amount=p.junction_thickness, both=True)  # along Y
    bb = slab.bounding_box()
    body = slab & thickness_envelope(p, bb.min.Z, bb.max.Z, band)
    if p.junction_fillet > 0:
        try:
            body = fillet(body.edges(), p.junction_fillet)
        except Exception:  # OCC fillets can fail on spline/BSpline edges
            try:
                body = fillet(body.edges(), p.junction_fillet * 0.5)
            except Exception:
                pass
    return body


# --------------------------------------------------------------------------- #
# Subtype ornament
# --------------------------------------------------------------------------- #


def grip_z_range(p: SwordParams) -> tuple[float, float]:
    return p.collar_z + 3.5, p.pommel_neck_z + 1.0


def make_grip_ribs(p: SwordParams) -> Part:
    """Longitudinal relief ribs: two on each broad face + one on each narrow
    edge -> cruciform / ribbed cross-section (subtypes A and B)."""
    z0, z1 = grip_z_range(p)
    zs = np.linspace(z0, z1, 7)
    r = 1.2
    parts = []
    for sx in (-1, 1):
        for sy in (-1, 1):
            path = []
            for z in zs:
                x = sx * 0.48 * grip_half_width(p, z)
                y = sy * (grip_surface_y(p, z, x) - 0.45)
                path.append((x, y, z))
            parts.append(rod(path, r))
        # edge ribs (narrow faces)
        path = [(sx * (grip_half_width(p, z) - 0.45), 0.0, z) for z in zs]
        parts.append(rod(path, r))
    out = parts[0]
    for q in parts[1:]:
        out = out + q
    return out


def make_grip_grooves(p: SwordParams) -> Part:
    """Central longitudinal groove on each broad face (relief ribs & grooves).
    The paper (p. 4) notes traces of wooden inlays preserved within the
    longitudinal grooves of the Burial I hilt, so the groove is deep enough
    (≈1.4 mm, 3.2 mm wide) to seat a wooden strip."""
    z0, z1 = grip_z_range(p)
    zs = np.linspace(z0 + 2, z1 - 2, 6)
    parts = []
    for sy in (-1, 1):
        path = [(0.0, sy * (grip_surface_y(p, z, 0.0) + 0.2), z) for z in zs]
        parts.append(rod(path, 1.6))
    return parts[0] + parts[1]


def make_inlay_pockets(p: SwordParams, inset: float = 0.0) -> tuple[Part, Part]:
    """Subtype C: recessed panels on both broad faces framed by folded,
    raised borders that would have held wooden inlays.  `inset` shrinks the
    pocket laterally/longitudinally (used to cut the wooden panel itself)."""
    z0, z1 = grip_z_range(p)
    z0 += 1.5 + inset
    z1 -= 1.0 + inset
    depth = 1.6
    cutters = []
    borders = []
    zs = np.linspace(z0, z1, 7)
    for sy in (-1, 1):
        secs = []
        for z in zs:
            a = grip_half_width(p, z) - 2.8 - inset
            yc = grip_surface_y(p, z, 0.0)
            floor = grip_surface_y(p, z, a) - depth
            h = (yc + 4.0 - floor) / 2.0
            secs.append(superellipse_face(a, h, z, 6.0, 40, 0.0, sy * (floor + h)))
        cutters.append(loft(secs))
        for sx in (-1, 1):
            path = []
            for z in zs:
                x = sx * (grip_half_width(p, z) - 2.0)
                path.append((x, sy * (grip_surface_y(p, z, x) - 0.2), z))
            borders.append(rod(path, 1.0))
    cut = cutters[0] + cutters[1]
    rim = borders[0]
    for q in borders[1:]:
        rim = rim + q
    return cut, rim


def make_band_ornament(p: SwordParams) -> Part:
    """Subtype B: zig-zag of raised triangles + border lines on the band."""
    c = p.crown_z
    T = p.junction_thickness / 2.0 + 0.6
    z_lo, z_hi = c - 10.5, c + 1.5
    G = p.guard_width / 2.0 - 1.0
    n = 6
    xs = np.linspace(-G, G, n + 1)
    parts = []
    relief = 0.8
    for sy in (-1, 1):
        y0 = sy * (T - 0.4)
        for i in range(n):
            xa, xb = xs[i], xs[i + 1]
            xm = 0.5 * (xa + xb)
            if i % 2 == 0:
                tri = [(xa + 0.6, z_lo + 1.3), (xb - 0.6, z_lo + 1.3), (xm, z_hi - 1.3)]
            else:
                tri = [(xa + 0.6, z_hi - 1.3), (xb - 0.6, z_hi - 1.3), (xm, z_lo + 1.3)]
            f = Face(wire_of(Polyline(*[(x, y0, z) for x, z in tri], close=True)))
            parts.append(extrude(f, amount=relief + 0.4, dir=(0, sy, 0)))
        for zl in (z_lo, z_hi):  # framing lines
            parts.append(Pos(0, sy * (T + 0.05), zl) * Box(2 * G, 0.9 + 0.4, 0.9))
    out = parts[0]
    for q in parts[1:]:
        out = out + q
    return out


# --------------------------------------------------------------------------- #
# Assembly
# --------------------------------------------------------------------------- #


def build_sword(p: SwordParams) -> Part:
    """Bronze body only (what is cast)."""
    return build_sword_parts(p)[0]


def build_sword_parts(p: SwordParams) -> tuple[Part, Part]:
    """(bronze, wood): the cast body and the organic inlays it holds.
    A/B: oak strips filling the central grip grooves.
    C:   oak panels filling the recesses framed by the raised borders."""
    st = p.subtype.upper()
    if st not in "ABC" or len(st) != 1:
        raise ValueError("subtype must be A, B or C")
    blade = make_blade(p)
    junction = make_junction(p)
    grip = make_grip(p)
    collar = make_collar(p)
    pommel = make_pommel(p)

    hilt = grip + collar + pommel
    if st in ("A", "B"):
        grooves = make_grip_grooves(p)
        wood = hilt & grooves                 # exactly the removed volume
        hilt = hilt - grooves
        ribs = make_grip_ribs(p)
        hilt = hilt + ribs
        wood = wood - ribs
    else:  # C
        cut, rim = make_inlay_pockets(p)
        wood_cut, _ = make_inlay_pockets(p, inset=0.35)
        wood = hilt & wood_cut                # panel clear of the borders
        hilt = hilt - cut
        hilt = hilt + rim

    sword = blade + junction + hilt
    if st == "B":
        sword = sword + make_band_ornament(p)
    sword = sword.clean()
    return sword, wood.clean()


# --------------------------------------------------------------------------- #
# Physical properties
# --------------------------------------------------------------------------- #


def physical_properties(mesh, p: SwordParams, density_g_cm3: float) -> dict:
    """Volume, mass and centre of mass from the watertight export mesh.

    The divergence-theorem integrals over a closed triangle mesh are exact for
    that mesh (chord tolerance 0.03 mm), whereas OpenCascade's GProp
    integration was found to under-estimate volumes of ruled B-spline lofts
    by up to ~40 %, so the mesh is the trusted source here."""
    if not mesh.is_watertight:
        raise ValueError("mass properties need a watertight mesh")
    vol_mm3 = float(mesh.volume)
    com = mesh.center_mass
    return {
        "volume_cm3": vol_mm3 / 1000.0,
        "mass_g": vol_mm3 / 1000.0 * density_g_cm3,
        "com": tuple(float(c) for c in com),
        "pob_from_guard_mm": p.crown_z - float(com[2]),
        "pob_from_arm_tips_mm": (p.crown_z - p.arm_length) - float(com[2]),
    }


# --------------------------------------------------------------------------- #
# 3D-print split
# --------------------------------------------------------------------------- #


def _fits(length: float, width: float, p: SwordParams) -> tuple[bool, bool]:
    usable = p.bed_size - 2 * p.bed_margin
    if length <= usable and width <= usable:
        return True, False
    if p.allow_diagonal and (length + width) / math.sqrt(2) <= usable:
        return True, True
    return False, False


def plan_cuts(p: SwordParams, n_pieces: int | None = None) -> list[float]:
    """Fewest equal-length pieces that fit the bed (diagonally if allowed)."""
    L = p.total_length
    W = p.guard_width + 2
    n = n_pieces or 1
    while n_pieces is None and not _fits(L / n, W, p)[0]:
        n += 1
    return [L * i / n for i in range(1, n)]


def pin_positions(p: SwordParams, z: float) -> list[float]:
    """X positions for alignment pins on a cut at height z.  Always the
    midrib; the secondary ribs too where the metal is thick enough."""
    r = (p.pin_diameter + p.pin_clearance) / 2.0
    if z > p.crown_z:  # hilt: solid, use two pins across the width
        return [-0.25 * p.guard_width, 0.25 * p.guard_width] if z < p.crown_z + 20 else [0.0]
    xs = [0.0]
    for u in (p.secondary_rib_pos,):
        h = float(blade_half_thickness(p, z, np.array([u]))[0])
        if h >= r + p.min_wall:
            hw = blade_half_width(p, z)
            xs += [-u * hw, u * hw]
    hc = float(blade_half_thickness(p, z, np.array([0.0]))[0])
    if hc < r + p.min_wall * 0.6:
        print(f"  ! warning: only {2*hc:.1f} mm of metal at the midrib for the pin at z={z:.0f}")
    return xs


def split_for_print(sword: Part, p: SwordParams, cuts: list[float]) -> list[tuple[Part, bool]]:
    bounds = [-1.0] + list(cuts) + [p.total_length + 1.0]
    r = (p.pin_diameter + p.pin_clearance) / 2.0
    holes = None
    for z in cuts:
        for x in pin_positions(p, z):
            h = Pos(x, 0, z) * Cylinder(r, 2 * p.pin_depth)
            holes = h if holes is None else holes + h
    pieces = []
    for z0, z1 in zip(bounds[:-1], bounds[1:]):
        box = Pos(0, 0, (z0 + z1) / 2) * Box(200, 200, z1 - z0)
        piece = sword & box
        if holes is not None:
            piece = piece - holes
        piece = piece.clean()
        # lay flat: length along X, thickness along Z, then fit the bed
        flat = Rot(0, 90, 0) * Pos(0, 0, -(z0 + z1) / 2) * piece
        flat = Rot(90, 0, 0) * flat
        bb = flat.bounding_box()
        ok, diag = _fits(bb.size.X, bb.size.Y, p)
        if diag:
            flat = Rot(0, 0, 45) * flat
        bb = flat.bounding_box()
        flat = Pos(-bb.center().X, -bb.center().Y, -bb.min.Z) * flat
        pieces.append((flat, diag))
    return pieces


# --------------------------------------------------------------------------- #
# Mesh export / checks
# --------------------------------------------------------------------------- #


def repair_mesh(m):
    """Close the slivers OCC's mesher can leave where fillets, ribs or spline
    seams meet (float32 STL collapses edges of ~1e-3 mm): weld vertices,
    drop degenerate / duplicate faces, fill tiny holes, unify normals."""
    import trimesh
    m.merge_vertices(digits_vertex=4)
    m.update_faces(m.nondegenerate_faces(height=1e-8))
    m.update_faces(m.unique_faces())
    m.remove_unreferenced_vertices()
    trimesh.repair.fill_holes(m)
    if not m.is_watertight:
        m = fan_fill_holes(m)
    trimesh.repair.fix_normals(m)
    return m


def fan_fill_holes(m, max_loop_mm: float = 3.0):
    """Close arbitrary small boundary loops (trimesh only fills 3/4-edge
    holes): each loop gets a centroid vertex and a fan of triangles whose
    winding is the reverse of the neighbouring face's boundary edge, so the
    result stays consistently oriented.  Loops wider than `max_loop_mm` are
    left alone - those would be real geometry errors, not mesher slivers."""
    import trimesh
    from trimesh.grouping import group_rows
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    F = m.faces
    directed = np.column_stack([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]]).reshape(-1, 2)
    srt = np.sort(directed, axis=1)
    single = group_rows(srt, require_count=1)
    if len(single) == 0:
        return m
    bnd = directed[single]                       # boundary edges, face winding
    nv = len(m.vertices)
    g = coo_matrix((np.ones(len(bnd)), (bnd[:, 0], bnd[:, 1])), shape=(nv, nv))
    _, lab = connected_components(g, directed=False)
    V = [m.vertices]
    new_faces = []
    for comp in np.unique(lab[bnd[:, 0]]):
        e = bnd[lab[bnd[:, 0]] == comp]
        pts = m.vertices[np.unique(e)]
        if np.ptp(pts, axis=0).max() > max_loop_mm:
            continue
        c_idx = nv + sum(len(v) for v in V[1:])
        V.append(pts.mean(0, keepdims=True))
        new_faces += [(b, a, c_idx) for a, b in e]
    if not new_faces:
        return m
    return trimesh.Trimesh(np.vstack(V), np.vstack([F, np.array(new_faces)]), process=True)


def export_and_check(shape: Part, stl: Path, step: Path | None,
                     tolerances=(0.03, 0.025, 0.04, 0.02, 0.05)) -> dict:
    """Write STEP + STL and verify the STL is a closed 2-manifold.  If the
    B-rep mesher drops a face patch, re-tessellate with another chord
    tolerance; never ship a mesh that is not watertight without saying so."""
    import trimesh
    if step is not None:
        export_step(shape, str(step))
    for i, tol in enumerate(tolerances):
        export_stl(shape, str(stl), tolerance=tol, angular_tolerance=0.15)
        m = trimesh.load_mesh(str(stl))
        raw_watertight = bool(m.is_watertight)
        if not raw_watertight:
            m = repair_mesh(m)
            m.export(str(stl))
        if m.is_watertight and m.is_winding_consistent and m.volume > 0:
            break
    return {
        "raw_watertight": raw_watertight,
        "tolerance": tol,
        "triangles": len(m.faces),
        "watertight": bool(m.is_watertight),
        "winding_consistent": bool(m.is_winding_consistent),
        "bodies": int(m.body_count),
        "extents": tuple(float(v) for v in m.extents),
        "brep_valid": bool(shape.is_valid),
    }


# --------------------------------------------------------------------------- #
# Preview
# --------------------------------------------------------------------------- #

BRONZE = np.array([0.72, 0.53, 0.30])


def _project(V, view):
    """Orthographic projection -> (screen x, screen y, depth, view vector)."""
    if view == "front":      # seen from -Y: screen = (X, Z)
        return V[:, 0], V[:, 2], V[:, 1], np.array([0.0, -1.0, 0.0])
    if view == "side":       # seen from +X: screen = (Y, Z)
        return -V[:, 1], V[:, 2], -V[:, 0], np.array([1.0, 0.0, 0.0])
    az, el = math.radians(35), math.radians(18)
    R1 = np.array([[math.cos(az), math.sin(az), 0], [-math.sin(az), math.cos(az), 0], [0, 0, 1]])
    R2 = np.array([[1, 0, 0], [0, math.cos(el), math.sin(el)], [0, -math.sin(el), math.cos(el)]])
    R = R2 @ R1
    W = V @ R.T
    return W[:, 0], W[:, 2], W[:, 1], R.T @ np.array([0.0, -1.0, 0.0])


def _shade(ax, mesh, view: str, zmin: float | None = None):
    """Gouraud-shaded orthographic render (painter's algorithm) of a mesh."""
    from matplotlib.colors import LinearSegmentedColormap
    V, F = mesh.vertices, mesh.faces
    sx, sy, depth, vdir = _project(V, view)
    keep = mesh.face_normals @ vdir > 0
    if zmin is not None:
        keep &= V[F][:, :, 2].min(1) > zmin
    F = F[keep]
    # key light up-left of the viewer + specular, computed per vertex
    up = np.array([0.0, 0.0, 1.0])
    side = np.cross(vdir, up)
    light = vdir + 0.6 * up - 0.5 * side
    light /= np.linalg.norm(light)
    Nv = mesh.vertex_normals
    lam = np.clip(Nv @ light, 0, 1)
    hv = (light + vdir) / np.linalg.norm(light + vdir)
    spec = np.clip(Nv @ hv, 0, 1) ** 24
    inten = np.clip(0.25 + 0.65 * lam + 0.35 * spec, 0, 1.25)
    cmap = LinearSegmentedColormap.from_list(
        "bronze", [(0, (0.18, 0.11, 0.05)), (0.55, tuple(BRONZE)), (0.8, (0.9, 0.72, 0.45)),
                   (1.0, (1.0, 0.95, 0.85))])
    order = np.argsort(-depth[F].mean(1))          # far -> near
    ax.tripcolor(sx, sy, F[order], inten, shading="gouraud", cmap=cmap, vmin=0, vmax=1.25,
                 rasterized=True)
    used = np.unique(F)
    ax.set_xlim(sx[used].min() - 4, sx[used].max() + 4)
    ax.set_ylim(sy[used].min() - 4, sy[used].max() + 4)
    ax.set_aspect("equal")


def _section(ax, mesh, z, title):
    sec = mesh.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1])
    if sec is None:
        return
    for poly in sec.discrete:
        ax.fill(poly[:, 0], poly[:, 1], color=BRONZE * 0.9, lw=0)
        ax.plot(poly[:, 0], poly[:, 1], "k-", lw=0.7)
    ax.set_aspect("equal")
    ax.set_title(title, fontsize=9)
    ax.tick_params(labelsize=7)
    ax.grid(alpha=0.3)
    ax.set_xlabel("X (mm)", fontsize=7)


def render_preview(meshes: dict, p: SwordParams, props: dict, out: Path,
                   reference_img: Path | None = None):
    """Front / side / 3-4 views of the main subtype next to the paper's
    Figure 4 photograph at the same scale, hilt close-ups of every subtype
    and cross-sections through blade, junction, grip and pommel."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.gridspec import GridSpec

    main_key = "A" if "A" in meshes else next(iter(meshes))
    m = meshes[main_key]
    keys = list(meshes)
    L = p.total_length

    img = None
    if reference_img is not None and reference_img.exists():
        from PIL import Image
        img = np.asarray(Image.open(reference_img).convert("RGB"))
        dark = img.mean(2) < 215
        band = dark[:, int(img.shape[1] * 0.43):int(img.shape[1] * 0.8)]
        rows = np.where(band.any(1))[0]
        rows = rows[rows < img.shape[0] * 0.9]          # ignore the scale bar
        top, bot = rows.min(), rows.max()
        s = L / (bot - top)                              # mm per pixel
        r60 = np.where(dark[top + int(0.6 * (bot - top))])[0]
        xc = 0.5 * (r60.min() + r60.max())               # blade centre line
        h, w = img.shape[:2]

    fig = plt.figure(figsize=(22, 15))
    n_tall = 4 if img is not None else 3
    top_gs = GridSpec(1, n_tall, figure=fig, left=0.03, right=0.46, top=0.93, bottom=0.30,
                      wspace=0.25)
    hilt_gs = GridSpec(1, len(keys), figure=fig, left=0.49, right=0.99, top=0.93, bottom=0.30,
                       wspace=0.05)
    sec_gs = GridSpec(1, 6, figure=fig, left=0.04, right=0.99, top=0.22, bottom=0.04,
                      wspace=0.3)

    def mark(ax):
        ax.axhline(p.crown_z, color="r", lw=0.6, ls="--")
        ax.set_xlim(-35, 35)
        ax.set_ylim(-5, L + 5)
        ax.tick_params(labelsize=7)

    c = 0
    if img is not None:
        ax = fig.add_subplot(top_gs[0, c]); c += 1
        ax.imshow(img, extent=[-xc * s, (w - xc) * s, L - (h - top) * s, L + top * s])
        ax.set_title("Paper Fig. 4 (Burial I)\nphoto scaled to 520 mm", fontsize=9)
        mark(ax)
        ax.set_ylabel("mm from tip", fontsize=8)
    zc = props[main_key]["com"][2]
    for view, title in (("front", f"Subtype {main_key}: front (XZ)"), ("side", "side (YZ)")):
        ax = fig.add_subplot(top_gs[0, c]); c += 1
        _shade(ax, m, view)
        ax.set_title(title, fontsize=9)
        mark(ax)
        ax.axhline(zc, color="b", lw=0.8)
    ax.text(-33, zc - 22, f"centre of mass\n{p.crown_z - zc:.0f} mm below\nthe guard",
            color="b", fontsize=7)
    ax.text(-33, p.crown_z + 4, "guard\n(U crown)", color="r", fontsize=7)
    ax = fig.add_subplot(top_gs[0, c]); c += 1
    _shade(ax, m, "iso")
    ax.axis("off")
    ax.set_title("3/4 view", fontsize=9)

    for i, k in enumerate(keys):
        ax = fig.add_subplot(hilt_gs[0, i])
        _shade(ax, meshes[k], "iso", zmin=p.crown_z - 75)
        ax.axis("off")
        pr = props[k]
        desc = {"A": "U-recess + relief ribs", "B": "ornamented horizontal band",
                "C": "raised borders / inlay panels"}[k]
        ax.set_title(f"Subtype {k}: {desc}\n{pr['mass_g']:.0f} g · balance "
                     f"{pr['pob_from_guard_mm']:.0f} mm below guard", fontsize=10)

    zs = [(60, "blade z=60 (point)"), (200, "blade z=200"), (400, "z=400: arms frame blade"),
          (p.crown_z + 8, f"junction z={p.crown_z + 8:.0f}"), (474, "grip waist z=474"),
          (L - 1.0, f"pommel top z={L - 1:.0f}")]
    for i, (z, t) in enumerate(zs):
        _section(fig.add_subplot(sec_gs[0, i]), m, z, f"Subtype {main_key} section: {t}")

    fig.suptitle("Lchashen-type sword: parametric reconstruction (Burial I baseline 520 / 430 / "
                 "90 mm, guard 45 mm, pommel Ø36 mm)", fontsize=14)
    fig.savefig(out, dpi=110)
    plt.close(fig)


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--subtype", choices=["A", "B", "C", "all"], default="all")
    ap.add_argument("--split", action="store_true", help="also export bed-sized pieces with pin holes")
    ap.add_argument("--pieces", type=int, default=None, help="force number of split pieces")
    ap.add_argument("--bed", type=float, default=256.0, help="printer bed edge (mm)")
    ap.add_argument("--no-diagonal", action="store_true", help="don't place pieces diagonally on the bed")
    ap.add_argument("--pin-diameter", type=float, default=2.0)
    ap.add_argument("--density", type=float, default=8.8, help="g/cm^3 (8-12%% Sn bronze ≈ 8.8)")
    ap.add_argument("--length", type=float, default=None, help="scale total length (mm), keeps proportions")
    ap.add_argument("--out", type=Path, default=ROOT / "output",
                    help="STL/STEP folder (git-ignored)")
    ap.add_argument("--preview", type=Path, default=ROOT / "assets" / "preview.png")
    ap.add_argument("--no-step", action="store_true")
    ap.add_argument("--no-preview", action="store_true")
    ap.add_argument("--reference", type=Path, default=None, help="Figure 4 image for preview overlay")
    a = ap.parse_args(argv)

    a.out.mkdir(parents=True, exist_ok=True)
    subtypes = ["A", "B", "C"] if a.subtype == "all" else [a.subtype]
    meshes, props = {}, {}
    import trimesh

    for st in subtypes:
        p = SwordParams(subtype=st, bed_size=a.bed, allow_diagonal=not a.no_diagonal,
                        pin_diameter=a.pin_diameter)
        print(f"=== Subtype {st} ===")
        sword = build_sword(p)
        if a.length:
            sword = scale(sword, by=a.length / p.total_length)
        stem = a.out / f"lchashen_subtype_{st}"
        chk = export_and_check(sword, stem.with_suffix(".stl"),
                               None if a.no_step else stem.with_suffix(".step"))
        meshes[st] = trimesh.load_mesh(str(stem.with_suffix(".stl")))
        if a.length:
            p = replace(p, blade_length=p.blade_length * a.length / p.total_length,
                        arm_length=p.arm_length * a.length / p.total_length,
                        total_length=a.length)
        pr = physical_properties(meshes[st], p, a.density)
        props[st] = pr
        ex = chk["extents"]
        print(f"  files      : {stem.name}.stl" + ("" if a.no_step else f", {stem.name}.step"))
        print(f"  mesh       : {chk['triangles']} tris, watertight={chk['watertight']}"
              f"{'' if chk['raw_watertight'] else ' (after sliver repair)'}, "
              f"winding ok={chk['winding_consistent']}, bodies={chk['bodies']}, B-rep valid={chk['brep_valid']}")
        print(f"  extents    : {ex[0]:.1f} x {ex[1]:.1f} x {ex[2]:.1f} mm (W x T x L)")
        print(f"  volume     : {pr['volume_cm3']:.2f} cm^3")
        print(f"  mass       : {pr['mass_g']:.0f} g @ {a.density} g/cm^3 "
              f"(8.7-8.9 → {pr['volume_cm3']*8.7:.0f}-{pr['volume_cm3']*8.9:.0f} g)")
        cx, cy, cz = pr["com"]
        print(f"  CoM        : z = {cz:.1f} mm from tip (x={cx:+.2f}, y={cy:+.2f})")
        print(f"  balance    : {pr['pob_from_guard_mm']:.1f} mm below the guard (U-recess crown); "
              f"{-pr['pob_from_arm_tips_mm']:+.1f} mm relative to the arm tips (+ = above)")

        if a.split:
            cuts = plan_cuts(p, a.pieces)
            print(f"  split      : cuts at z = {', '.join(f'{c:.1f}' for c in cuts)} mm")
            for i, (piece, diag) in enumerate(split_for_print(sword, p, cuts), 1):
                fn = a.out / f"lchashen_subtype_{st}_part{i}of{len(cuts)+1}.stl"
                c2 = export_and_check(piece, fn, None)
                e = c2["extents"]
                print(f"    {fn.name}: {e[0]:.0f} x {e[1]:.0f} x {e[2]:.0f} mm"
                      f"{' (placed diagonally)' if diag else ''}, watertight={c2['watertight']}")

    if not a.no_preview:
        ref = a.reference or ROOT / "assets" / "reference" / "figure4.png"
        out = a.preview
        render_preview(meshes, SwordParams(), props, out, ref)
        print(f"preview -> {out}")


if __name__ == "__main__":
    sys.exit(main())
