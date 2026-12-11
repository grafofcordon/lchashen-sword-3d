"""
Procedural PBR textures for the Lchashen-type sword (used by export_web.py).

Bronze atlas (2048 x 2048, non-tiling)
    Every triangle is projected along the axis its normal points closest to,
    into one of five bands of a single atlas whose texels carry physical mm
    coordinates (u: x across, v: distance from the tip):

      FRONT   x in [-25, 23], z in [-4, 526]   broad faces (normal ~ ±thickness)
      SIDE    x in [23, 52],  z in [-4, 526]   faces looking sideways: (thickness, z)
      CAP_UP  rows 540-580                     faces looking at the pommel end: (x, thickness)
      CAP_U   rows 580-620                     walls of the U-shaped recess
      CAP_DN  rows 620-660                     other faces looking towards the point

    so every texel has a known position on the sword, and the surface finish
    is laid out from the same analytic profile that builds the CAD model:

      * cast-bronze micro-pitting (strongest in the recesses, polished away on
        the flats),
      * fine longitudinal polishing scratches along the blade,
      * smooth, almost mirror-like cold-hammered cutting bevels with faint
        hammer facets,
      * punched herringbone ornament along the fullers (paper p. 4),
      * patina: dark bronze-brown (#33281C) with hints of mineral patina
        (#3B3A2C) in the fullers, the
        herringbone punches, the U-shaped guard recess and the hilt crevices,
        grading into hand-burnished, muted coppery tin-bronze
        (#9C7444 ... #B08652, roughness 0.32-0.38) on the raised midrib,
        secondary ribs, cutting edges, collar, grip ribs and pommel rim.

    Maps: baseColor (sRGB), metallicRoughness (G = roughness, B = metalness,
    glTF layout) and a tangent-space normal map (glTF: +X right, +Y up).

Oak (1024 x 1024, tiling, 40 mm repeat)
    Dark aged oak (#2E1B0F), matte: growth rings, open pores and the silvery
    medullary-ray flecks typical of oak, as baseColor, roughness and normal.

Everything is seeded, so the textures are reproducible.
"""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

# ----------------------------------------------------------------------------
# Atlas layout (mm)
# ----------------------------------------------------------------------------
TEX_X0, TEX_X1 = -25.0, 52.0      # across the width (+ side band)
TEX_Z0, TEX_Z1 = -4.0, 660.0      # mm from the tip (+ cap bands)
FRONT_X1, FRONT_Z1 = 23.0, 526.0
SIDE_U = 36.0                     # side band centre (u = SIDE_U + thickness coord)
CAP_UP, CAP_U, CAP_DN = 560.0, 600.0, 640.0   # cap band centres (v = centre + thickness coord)
WOOD_TILE_MM = 40.0

# Palette: 8-12 % Sn tin-bronze as excavated and conserved in the Armenian
# Highland: deep, earthy, slightly coppery, never brass- or gold-yellow.
BRONZE = "#94704A"          # general cast-and-polished surface
BURNISHED = "#B08652"       # hand-burnished highlights (upper end) ...
BURNISHED_LO = "#9C7444"    # ... varying down to this
PATINA = "#33281C"          # oxidised crevices: dark bronze-brown
MINERAL = "#3B3A2C"         # hints of natural mineral patina within it
OAK = "#2E1B0F"


def bronze_uv(x_mm: np.ndarray, zt_mm: np.ndarray) -> np.ndarray:
    """Front-projection UV (glTF convention: v = 0 is the top of the image)."""
    u = (x_mm - TEX_X0) / (TEX_X1 - TEX_X0)
    v = (TEX_Z1 - zt_mm) / (TEX_Z1 - TEX_Z0)
    return np.column_stack([u, v])


# ----------------------------------------------------------------------------
# helpers
# ----------------------------------------------------------------------------
def hex_lin(h: str) -> np.ndarray:
    c = np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)]) / 255.0
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def lin_to_srgb8(c: np.ndarray) -> np.ndarray:
    c = np.clip(c, 0, 1)
    s = np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)
    return (s * 255 + 0.5).astype(np.uint8)


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def gauss(x, mu, s):
    return np.exp(-((x - mu) / s) ** 2)


class Grid:
    """Texel grid with physical (mm) coordinates and anisotropic noise."""

    def __init__(self, size: int, rng: np.random.Generator):
        self.n = size
        self.dx = (TEX_X1 - TEX_X0) / size          # mm per texel across
        self.dz = (TEX_Z1 - TEX_Z0) / size          # mm per texel along
        self.x = TEX_X0 + (np.arange(size) + 0.5) * self.dx
        self.zt = TEX_Z1 - (np.arange(size) + 0.5) * self.dz
        self.X, self.Z = np.meshgrid(self.x, self.zt)
        self.rng = rng

    def noise(self, sz_mm: float, sx_mm: float) -> np.ndarray:
        """Gaussian-filtered white noise with physical correlation lengths
        (so it is isotropic on the sword even though texels are not square),
        normalised to unit standard deviation."""
        n = ndi.gaussian_filter(self.rng.standard_normal((self.n, self.n)),
                                (sz_mm / self.dz, sx_mm / self.dx), mode="reflect")
        return n / (n.std() + 1e-12)

    def edt(self, mask: np.ndarray) -> np.ndarray:
        """Distance in mm from every texel inside `mask` to the nearest texel outside."""
        return ndi.distance_transform_edt(mask, sampling=(self.dz, self.dx))


def height_to_normal(H: np.ndarray, dz: float, dx: float, strength: float = 1.0) -> np.ndarray:
    """Tangent-space normal map from a height field in mm.
    Red = +u (right, +x), green = image up (towards the pommel, +zt)."""
    dHdx = np.gradient(H, dx, axis=1)
    dHdzt = -np.gradient(H, dz, axis=0)            # rows run from pommel to tip
    n = np.dstack([-dHdx * strength, -dHdzt * strength, np.ones_like(H)])
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    return ((n * 0.5 + 0.5) * 255 + 0.5).astype(np.uint8)


def _poly_mask(grid: Grid, poly_xz: np.ndarray) -> np.ndarray:
    """Rasterise a polygon given in (x mm, zt mm) into the atlas."""
    img = Image.new("L", (grid.n, grid.n), 0)
    px = (poly_xz[:, 0] - TEX_X0) / grid.dx
    py = (TEX_Z1 - poly_xz[:, 1]) / grid.dz
    ImageDraw.Draw(img).polygon(list(zip(px, py)), fill=255)
    return np.asarray(img) > 127


def _outline_points(face, n_per_edge: int = 120) -> np.ndarray:
    """Ordered (x, z) samples along the boundary of a planar XZ face."""
    pts = []
    for e in face.outer_wire().edges():
        for t in np.linspace(0, 1, n_per_edge, endpoint=False):
            v = e.position_at(t)
            pts.append((v.X, v.Z))
    return np.array(pts)


# ----------------------------------------------------------------------------
# Bronze
# ----------------------------------------------------------------------------
def bronze_maps(p, gs, size: int = 2048, seed: int = 7):
    """Return (baseColor RGB uint8, metallicRoughness RGB uint8, normal RGB uint8).

    `p` is a SwordParams, `gs` the generate_sword module (profile functions)."""
    rng = np.random.default_rng(seed)
    g = Grid(size, rng)
    X, Z, ax = g.X, g.Z, np.abs(g.X)
    crown = p.crown_z
    st = p.subtype.upper()

    # ---- analytic regions -------------------------------------------------
    hw_row = np.array([gs.blade_half_width(p, z) if z > 0 else 0.0 for z in g.zt])
    hw = np.maximum(hw_row[:, None], 1e-3)
    u = ax / hw                                        # 0 midrib ... 1 edge
    blade = (u <= 1.0) & (Z < crown + 1) & (Z > 0)

    junction_face = gs.band_outline(p) if st == "B" else gs.junction_outline(p)
    plate = _poly_mask(g, _outline_points(junction_face))
    in_plate = g.edt(plate)                          # mm to plate boundary (inside)
    out_plate = g.edt(~plate)                        # mm to plate (outside)

    gw_row = np.array([gs.grip_half_width(p, z) for z in g.zt])
    gw = gw_row[:, None]
    z_grip0, z_grip1 = gs.grip_z_range(p)
    grip = (Z > p.collar_z + 2.5) & (Z < p.pommel_neck_z + 1) & (ax < gw + 0.5)
    collar = np.abs(Z - p.collar_z) < 3.0
    pommel = Z > p.pommel_neck_z - 1

    recess = blade & ~plate & (Z > crown - p.arm_length - 2)
    fuller_core = blade & (Z > 55) & (Z < crown - 6)

    # ---- height field (mm) ------------------------------------------------
    H = np.zeros_like(X)

    # longitudinal polishing streaks + a population of individual scratches
    polish = blade & ~recess
    H += 0.0012 * g.noise(14.0, 0.02) * blade + 0.0012 * g.noise(6.0, 0.08) * grip
    scr = Image.new("F", (size, size), 0.0)
    d = ImageDraw.Draw(scr)
    for _ in range(2600):
        x0 = rng.uniform(TEX_X0, TEX_X1)
        z0 = rng.uniform(0, crown)
        length = rng.uniform(4, 70)
        ang = np.radians(rng.normal(0, 1.6))           # almost exactly lengthwise
        x1, z1 = x0 + np.sin(ang) * length, z0 + np.cos(ang) * length
        depth = rng.uniform(0.002, 0.007)
        d.line([((x0 - TEX_X0) / g.dx, (TEX_Z1 - z0) / g.dz),
                ((x1 - TEX_X0) / g.dx, (TEX_Z1 - z1) / g.dz)], fill=depth, width=1)
    scr = ndi.gaussian_filter(np.asarray(scr), (0.3, 0.6))
    H -= scr * polish

    # cold-hammered bevels: smooth, with faint hammer facets
    bevel = blade * smoothstep(0.76, 0.88, u)
    H += 0.006 * g.noise(2.6, 0.45) * bevel

    # cast micro-pitting: dense in recesses/hilt, mostly polished off the flats
    pit_img = np.zeros((size, size))
    n_pits = 60000
    rr = rng.integers(0, size, n_pits)
    cc = rng.integers(0, size, n_pits)
    pit_img[rr, cc] = rng.exponential(1.0, n_pits)
    pits = ndi.gaussian_filter(pit_img, (0.32 / g.dz, 0.22 / g.dx))
    pits /= pits.max() + 1e-12
    fuller = blade * gauss(u, gs.SwordParams.fuller_pos, 0.075)
    pit_weight = 0.25 + 0.75 * np.clip(fuller * 1.4 + recess + (grip | collar | pommel) * 0.7
                                       + (plate & (Z > crown - 6)) * 0.6, 0, 1)
    pit_weight *= 1.0 - 0.8 * bevel
    H -= 0.035 * pits * pit_weight

    # punched herringbone ornament along both fullers (paper p. 4)
    s_mm = (u - gs.SwordParams.fuller_pos) * hw       # signed offset across the fuller
    half_w = 0.07 * hw                                # half-width of the fuller
    period = 2.6                                      # mm between chevrons
    phase = np.mod(Z + 1.15 * np.abs(s_mm), period)
    dash = smoothstep(0.0, 0.18, phase) * (1 - smoothstep(0.55, 0.8, phase))
    herring = (dash * (np.abs(s_mm) < half_w) * (np.abs(s_mm) > 0.12 * half_w)
               * fuller_core * smoothstep(55, 75, Z) * (1 - smoothstep(crown - 30, crown - 8, Z)))
    herring = ndi.gaussian_filter(herring, (0.4, 1.2))
    H -= 0.045 * herring

    # cast texture on the hilt (filed, not mirror polished)
    hilt = (Z > crown - 1) | plate
    H += 0.003 * g.noise(0.5, 0.5) * hilt

    # ---- patina (P) and burnish (B) masks --------------------------------
    mottle = g.noise(9.0, 4.0)                        # large, soft cast-colour variation
    grain = g.noise(0.6, 0.35)

    P = np.zeros_like(X)
    P += 0.62 * fuller * (Z > 20)                                  # fullers
    P += 0.55 * np.clip(herring * 1.6, 0, 1)                       # punch marks
    P += 0.80 * recess * np.exp(-out_plate / 2.6)                  # U-recess walls
    P += 0.55 * recess * np.exp(-np.abs(Z - crown) / 5.0)          # crown of the recess
    P += 0.45 * plate * np.exp(-np.abs(Z - (p.collar_z - 3.0)) / 2.0)   # junction/collar crease
    P += 0.45 * (Z > p.collar_z) * np.exp(-np.abs(Z - (p.collar_z + 3.0)) / 1.3)
    P += 0.55 * pommel * np.exp(-np.abs(Z - (p.pommel_neck_z + 2.0)) / 2.2)   # pommel neck
    if st in ("A", "B"):
        rib_x = 0.48 * gw
        between = grip * (gauss(ax, 0.25 * gw, 0.11 * gw) + gauss(ax, 0.75 * gw, 0.1 * gw))
        P += 0.45 * between                                        # between relief ribs
        P += 0.65 * grip * gauss(ax, 1.9, 0.8)                     # walls of the inlay groove
    else:
        P += 0.6 * grip * gauss(ax, gw - 3.1, 0.7)                 # inside the raised borders
    if st == "B":
        band = plate & (Z > crown - 12) & (Z < crown + 3)
        P += 0.5 * band                                            # recessed field of the band
    P += 0.12 * mottle + 0.06 * grain
    P = np.clip(P, 0, 1)

    B = np.zeros_like(X)
    B += 1.00 * blade * gauss(u, 0.0, 0.085)                       # raised midrib
    B += 0.65 * blade * gauss(u, gs.SwordParams.secondary_rib_pos, 0.05)
    B += 0.95 * bevel                                              # cutting edges
    B += 0.70 * plate * np.exp(-in_plate / 1.1)                    # rims of the guard
    B += 0.60 * collar * gauss(Z, p.collar_z, 1.3)
    if st in ("A", "B"):
        B += 0.75 * grip * (gauss(ax, rib_x, 0.06 * gw) + gauss(ax, gw - 0.45, 0.5))
    else:
        B += 0.75 * grip * gauss(ax, gw - 2.0, 0.6)                # folded borders
    B += 0.85 * pommel * gauss(Z, p.pommel_rim_z + 1.5, 2.2)       # pommel rim
    B += 0.35 * pommel * (Z > p.pommel_rim_z + 4)                  # dome
    B = np.clip(B, 0, 1) * (1 - 0.85 * P)

    # ---- side and cap bands ---------------------------------------------
    front = (X < FRONT_X1) & (Z < FRONT_Z1)
    side = (X >= FRONT_X1) & (Z < FRONT_Z1)
    capU = (Z >= 540) & (Z < 580)
    capR = (Z >= 580) & (Z < 620)
    capD = Z >= 620
    for a in (H, P, B, bevel, pit_weight, herring):
        a *= front
    hilt = hilt & front
    cast = 0.004 * g.noise(0.45, 0.45) + 0.0015 * g.noise(3.0, 3.0)
    pitsN = pits * 0.035
    # SIDE: blade edges (mirror), outer walls of the guard arms, grip edges, collar, pommel rim
    ys = X - SIDE_U
    s_blade = side & (Z < crown - p.arm_length + 6)
    s_plate = side & (Z >= crown - p.arm_length + 6) & (Z < p.collar_z - 2.5)
    s_hilt = side & (Z >= p.collar_z - 2.5)
    bevel = bevel + s_blade * 1.0
    H += side * (cast * (1 - s_blade) + 0.004 * g.noise(2.6, 0.45) * s_blade - pitsN * 0.3)
    B += 0.9 * s_blade + 0.55 * s_plate
    B += s_hilt * (0.5 * gauss(ys, 0, 1.4) + 0.4 * collar + 0.8 * (Z > p.pommel_rim_z - 2))
    P += s_hilt * 0.35 * np.exp(-np.abs(Z - (p.pommel_neck_z + 2.0)) / 2.0)
    pit_weight = pit_weight + side * 0.4 * (1 - s_blade)
    # CAP_UP: pommel top (burnished rim ring + domed centre), shoulders
    r = np.hypot(X, Z - CAP_UP)
    H += capU * (cast - pitsN * 0.5)
    B += capU * (0.9 * gauss(r, 16.8, 1.7) + 0.4 * (r < 15))
    pit_weight = pit_weight + capU * 0.5
    # CAP_U: walls of the U-shaped recess -> dark crevice patina
    H += capR * (cast * 1.5 - pitsN)
    P += capR * 0.82
    pit_weight = pit_weight + capR * 1.0
    # CAP_DN: arm tips, collar and pommel undersides
    H += capD * (cast - pitsN * 0.6)
    B += capD * 0.35 * (np.abs(X) > 13)
    P += capD * 0.3 * (np.abs(X) < 13)
    pit_weight = pit_weight + capD * 0.6
    hilt = hilt | (~front)
    # a thin, uneven film of tarnish everywhere (strongest where hands never polished)
    P = np.clip(P + (~front) * (0.12 * mottle + 0.06 * grain)
                + 0.10 + 0.10 * smoothstep(-0.5, 1.5, mottle), 0, 1)
    B = np.clip(B, 0, 1) * (1 - 0.85 * P)
    bevel = np.clip(bevel, 0, 1)

    # ---- colour ---------------------------------------------------------
    base = hex_lin(BRONZE)
    # burnish wanders between the two ends of the burnished range
    t_burn = smoothstep(-1.2, 1.2, g.noise(6.0, 2.0))[..., None]
    burn = hex_lin(BURNISHED_LO) + (hex_lin(BURNISHED) - hex_lin(BURNISHED_LO)) * t_burn
    # patina: bronze-brown, with patches of greyish-olive mineral crust
    t_min = (0.55 * smoothstep(0.3, 1.6, g.noise(2.5, 1.5)))[..., None]
    pat = hex_lin(PATINA) + (hex_lin(MINERAL) - hex_lin(PATINA)) * t_min
    col = base[None, None] * (1 + 0.05 * mottle[..., None])
    col = col + (burn - col) * B[..., None]
    col = col + (pat - col) * P[..., None]
    col *= (1 - 0.35 * np.clip(pits * pit_weight * 4, 0, 1))[..., None]    # dark pit bottoms
    col *= (1 - 0.12 * np.clip(herring * 2, 0, 1))[..., None]
    base_rgb = lin_to_srgb8(col)

    # ---- roughness / metalness -----------------------------------------
    fb = front & (Z < crown + 1)
    R = 0.41 + 0.03 * np.where(fb, g.noise(10, 0.05), g.noise(1.2, 1.2))   # polish streaks on the blade only
    # hand-burnished ribs, rims and hammered edges: smoother, but not mirror
    R = R * (1 - bevel) + bevel * (0.33 + 0.015 * g.noise(3, 0.5))
    R = R * (1 - B) + B * (0.35 + 0.015 * g.noise(1.5, 0.3))
    R = R + 0.33 * P + 0.25 * np.clip(pits * pit_weight * 3, 0, 1)
    R = R + 0.06 * hilt
    R = np.clip(R, 0.06, 0.9)
    M = np.clip(0.96 - 0.40 * P, 0, 1)                             # oxide is less metallic
    mr = np.dstack([np.full_like(R, 255, dtype=np.uint8),
                    (R * 255 + 0.5).astype(np.uint8),
                    (M * 255 + 0.5).astype(np.uint8)])

    normal = height_to_normal(H, g.dz, g.dx, strength=1.0)
    return base_rgb, mr, normal


# ----------------------------------------------------------------------------
# Oak
# ----------------------------------------------------------------------------
def _periodic_noise(rng, n: int, sy: float, sx: float) -> np.ndarray:
    a = ndi.gaussian_filter(rng.standard_normal((n, n)), (sy, sx), mode="wrap")
    return a / (a.std() + 1e-12)


def oak_maps(size: int = 1024, seed: int = 11):
    """Tileable dark aged oak: (baseColor, metallicRoughness, normal) uint8.
    Grain runs along v (the length of the hilt)."""
    rng = np.random.default_rng(seed)
    n = size
    yy, xx = np.mgrid[0:n, 0:n] / n
    warp = 0.06 * _periodic_noise(rng, n, 60, 25) + 0.02 * _periodic_noise(rng, n, 12, 6)
    rings = 0.5 + 0.5 * np.sin(2 * np.pi * (xx * 9 + warp * 3.0))   # 9 rings per tile
    late = smoothstep(0.55, 0.95, rings)                            # dark latewood bands
    # open pores: short dark dashes along the grain, denser in earlywood
    pores_src = (rng.random((n, n)) < 0.012 * (1.2 - late)).astype(float)
    pores = ndi.gaussian_filter(pores_src, (6.0, 0.7), mode="wrap")
    pores = np.clip(pores / (pores.max() + 1e-12) * 3.0, 0, 1)
    # medullary rays: the silvery cross-grain flecks of quarter-sawn oak
    ray_src = (rng.random((n, n)) < 0.00035).astype(float)
    rays = ndi.gaussian_filter(ray_src, (1.2, 9.0), mode="wrap")
    rays = np.clip(rays / (rays.max() + 1e-12) * 2.5, 0, 1)
    fibre = _periodic_noise(rng, n, 30, 0.6)

    oak = hex_lin(OAK)
    col = oak[None, None] * (1.0 + 0.10 * fibre[..., None] - 0.38 * late[..., None])
    col = col * (1 - 0.45 * pores[..., None])
    col = col + (hex_lin("#4A3320") - col) * (0.30 * rays[..., None])
    col *= 1 + 0.06 * _periodic_noise(rng, n, 120, 120)[..., None]   # ageing blotches
    base = lin_to_srgb8(col)

    R = np.clip(0.82 + 0.06 * late + 0.10 * pores - 0.10 * rays + 0.03 * fibre, 0.6, 0.97)   # matte
    mr = np.dstack([np.full((n, n), 255, np.uint8), (R * 255 + 0.5).astype(np.uint8),
                    np.zeros((n, n), np.uint8)])
    texel = WOOD_TILE_MM / n
    H = 0.02 * late - 0.06 * pores + 0.006 * fibre + 0.01 * rays
    normal = height_to_normal(H, texel, texel, strength=1.0)
    return base, mr, normal
