#!/usr/bin/env python3
"""
Extract the archival figures of Semyan et al. (2026) at their native
resolution (300 ppi) from the article PDF.

The photographs and drawings are embedded in the PDF as raster images, so
they are pulled out losslessly with poppler's `pdfimages` instead of being
re-rendered: no resampling, no sharpening, no colour grading.  The only
processing is trimming uniform page-white margins (line drawings) and
converting to 8-bit RGB PNG.

    python3 video_assets/src/extract_figures.py --pdf Late_Bronze_Age_Swords_of_the_Lchashen-type.pdf

Requires poppler-utils (pdfimages) and Pillow.  Source: Open Archaeology
12(1): 20250093, doi:10.1515/opar-2025-0093, CC BY 4.0.
"""
from __future__ import annotations

import argparse
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

OUT = Path(__file__).resolve().parent.parent / "figures"

# (output name, PDF page, image index on that page, paper figure, caption)
FIGURES = [
    ("fig1_burial_plan", 3, 0, "Figure 1", "Overview of Late Bronze Age Burial I at Lchashen. Source: Vardanyan (2023)."),
    ("fig2_excavation", 4, 0, "Figure 2", "Archaeological context of the sword's discovery. Source: HMA 4953; Vardanyan (2023)."),
    ("fig3_typology", 5, 0, "Figure 3", "Lchashen-type swords and subtypes A-C, including the Burial I specimen. Source: 1-2: Vardanyan 2023; 3-6: Petrosyan 2018."),
    ("fig4_burial1_sword", 6, 0, "Figure 4", "Sword from Burial I. Source: HMA 2007/2; Vardanyan (2023)."),
    ("fig5_replica", 6, 1, "Figure 5", "Experimental reconstruction of the Lchashen-type sword, using the Burial I specimen as the principal formal reference."),
    ("fig6_blade_wax", 7, 0, "Figure 6", "Wax model of the sword blade (experimental reconstruction)."),
    ("fig7_wax_model", 11, 0, "Figure 7", "Single-piece sword wax model (experimental reconstruction)."),
    ("fig8_raw_cast", 12, 0, "Figure 8", "Single-piece cast sword (experimental reconstruction)."),
    ("fig9_hammering", 12, 1, "Figure 9", "Cold hammering of the blade edge (experimental reconstruction)."),
    ("fig10_chiseling", 13, 0, "Figure 10", "Chisel-cut ornamentation (experimental reconstruction)."),
    ("fig11_spear", 15, 0, "Figure 11", "Sword versus spear. Fencers: A. Lavrov and I. Semyan."),
    ("fig12_buckler", 15, 1, "Figure 12", "Sword-and-buckler versus axe-and-buckler. Fencers: A. Lavrov and I. Semyan."),
    ("fig13_shield", 16, 0, "Figure 13", "Sword-and-shield versus axe-and-shield. Fencers: A. Lavrov and I. Semyan."),
    ("fig14_results", 17, 0, "Figure 14", "Results of controlled fencing experiments (10 bouts per matchup)."),
]


def trim_white(im: Image.Image, thresh: int = 246, pad: int = 12) -> Image.Image:
    """Crop uniform near-white margins (only ever removes empty paper)."""
    a = np.asarray(im.convert("L"))
    ys, xs = np.where(a < thresh)
    if len(xs) == 0:
        return im
    x0, x1 = max(xs.min() - pad, 0), min(xs.max() + pad + 1, im.width)
    y0, y1 = max(ys.min() - pad, 0), min(ys.max() + pad + 1, im.height)
    return im.crop((x0, y0, x1, y1))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pdf", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        subprocess.run(["pdfimages", "-png", "-p", str(a.pdf), f"{td}/img"], check=True)
        per_page: dict[int, list[Path]] = {}
        for f in sorted(Path(td).glob("img-*.png")):
            _, page, _ = f.stem.split("-")
            per_page.setdefault(int(page), []).append(f)
        lines = ["# Archival figures", "",
                 "From Semyan, I., Sargsyan, R., Soghomonyan, H., Chechushkov, I. & Vardanyan, B. (2026). "
                 "*Late Bronze Age Swords of the Lchashen-type: Typology, Technology, and Experimental "
                 "Reconstruction of Use.* Open Archaeology 12(1): 20250093. "
                 "[doi:10.1515/opar-2025-0093](https://doi.org/10.1515/opar-2025-0093). "
                 "Published under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/); "
                 "credit the article and the sources named below when these images are shown.", "",
                 "Native 300 ppi rasters extracted losslessly from the PDF; only white page margins are trimmed.", "",
                 "| File | Paper | Pixels | Caption and source |", "|---|---|---|---|"]
        for name, page, idx, fig, cap in FIGURES:
            src = per_page[page][idx]
            im = Image.open(src)
            im = im.convert("RGB")
            if name in ("fig1_burial_plan", "fig3_typology"):
                im = trim_white(im)
            dst = a.out / f"{name}.png"
            im.save(dst, optimize=True)
            lines.append(f"| `{dst.name}` | {fig}, p. {page} | {im.width}×{im.height} | {cap} |")
            print(f"{dst.name:26s} {fig:9s} p.{page:<3d} {im.width}x{im.height}")
    (a.out / "CREDITS.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
