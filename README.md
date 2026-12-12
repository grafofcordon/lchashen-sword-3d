# lchashen-sword-3d

Interactive 3D reconstruction of the **Late Bronze Age Lchashen-type sword**
(Armenian Highland, 15th–13th c. BCE), built from the dimensions and drawings in

> Semyan, I., Sargsyan, R., Soghomonyan, H., Chechushkov, I. & Vardanyan, B. (2026).
> *Late Bronze Age Swords of the Lchashen-type: Typology, Technology, and Experimental
> Reconstruction of Use.* Open Archaeology 12(1): 20250093.
> [doi:10.1515/opar-2025-0093](https://doi.org/10.1515/opar-2025-0093) · CC BY 4.0

![Preview: model next to the paper's Figure 4, subtypes A–C and cross-sections](assets/preview.png)

## What's here

| | |
|---|---|
| `index.html` | Zero-build Three.js viewer that also runs as a Telegram Mini App and on GitHub Pages. The sword lies on a dark slate museum plinth with soft contact shadows. A *Plinth* toggle (or `?plinth=0`) hides the base, leaving the sword floating at the centre of the orbit so it can be viewed from underneath. It is lit by a bundled studio HDRI plus spotlights, rendered with ACES filmic tone mapping and a subtle bloom on metal glints. It also has touch orbit and pinch zoom, camera presets (Full Sword, U-Shaped Guard, Cross-Section with a movable cut, Mushroom Pommel), switching between subtypes A, B and C, the four lost-wax casting stages, X-Ray and wireframe modes, an AR "View on Your Desk" mode, and a museum placard. |
| `assets/printable/*.stl` | 3D-printable STL meshes: subtypes A–C in one piece, and subtype A in two bed-sized halves with alignment-peg holes. See [3D Printing & Downloads](#3d-printing--downloads). |
| `assets/lchashen_sword_{A,B,C}.glb` | Web-ready glTF models (6.7–8.1 MB each) with embedded procedural PBR textures. `bronze` has a 2048² baseColor / metallicRoughness / normal atlas plus a per-vertex cavity term. `wood_inlay` has 1024² aged-oak baseColor / roughness / normal maps. Units are metres, Y-up, true 52 cm scale. |
| `assets/studio.hdr` | Studio HDRI "Studio Small 09" from Poly Haven (CC0, 1k). It is bundled so reflections do not depend on an external host. |
| `assets/turntable_360.mp4` | Seamless 10 s, 300-frame, 30 fps, 360° turntable for Telegram channels: H.264 High, yuv420p, 1080×1350. |
| `assets/specs.json` | Dimensions, mass, balance and triangle counts for each subtype (read by the placard). |
| `assets/preview.png` | Verification sheet: the model next to the paper's Fig. 4 at the same scale, plus cross-sections. |
| `src/generate_sword.py` | Parametric CAD generator (build123d / OpenCascade) that writes STL and STEP files, the preview sheet and mass properties. |
| `src/export_web.py` | Exports the GLBs. Normals are evaluated on the exact B-rep surfaces, so shading is clean. It also maps UVs into the texture atlas, bakes the cavity term and writes the textured GLB. |
| `video_assets/` | Editorial video pack: archival figures from the paper, exhibition-style data charts, UI-free 3D camera clips and the finished English and Russian documentaries with narration and subtitles. See its README. |
| `src/textures.py` | Procedural texture generator (numpy / scipy / Pillow), seeded so the output is reproducible. |
| `src/render_turntable.cjs` | Renders the turntable video with headless Chromium and ffmpeg. |

## The model

Baseline is the **Burial I sword** (paper p. 3, Figs. 3–4): total length 520 mm, blade 430 mm, hilt 90 mm,
guard 45 mm, pommel Ø 36 mm. The blade plan, grip waist (19.4 mm), collar and the shape of the U-recess arms
were measured from the Fig. 4 photograph at about 0.89 mm/px. The blade cross-section has a central midrib (7 → 3.2 mm),
two secondary ribs and narrow fullers between them. Grip and guard thicknesses are not published and are
estimates.

| Subtype | Junction and hilt (paper p. 2) | Bronze* | Oak | Balance below guard |
|---|---|---|---|---|
| **A** | Open U-shaped recess. Hilt with relief ribs; oak strips in the grip grooves (p. 4) | 635 g | 0.2 g | 43 mm |
| **B** | Widened horizontal band with zig-zag relief | 642 g | 0.2 g | 41 mm |
| **C** | Raised borders framing oak inlay panels, plus a U-shaped recess | 606 g | 2.2 g | 48 mm |

\* Tin-bronze 8–12 % Sn at 8.8 g/cm³. Values are integrated over the closed (watertight) mesh.
The guard reference point is the crown of the U-recess.

### Surface finish

The bronze atlas is not a tiling material. Each texel corresponds to a known point on the sword, so the finish
follows the same analytic profile that builds the CAD model:

* **Cast surface:** micro-pitting, densest in the recesses and mostly polished away on the flats.
* **Polish:** fine longitudinal polishing scratches along the blade.
* **Cutting bevels:** smoother burnished finish with faint hammer facets from cold hammering.
* **Ornament:** punched herringbone along the fullers.
* **Patina:** dark bronze-brown (#33281C) with patches of natural mineral patina (#3B3A2C) in the fullers, the herringbone punches, the walls of the U-shaped recess and every crevice of the hilt.
* **Burnish:** muted, coppery hand-burnished tin-bronze (#9C7444 to #B08652, roughness 0.32–0.38) on the midrib, secondary ribs, cutting edges, collar, grip ribs and pommel rim.

The palette aims at 8–12 % tin-bronze as excavated in the Armenian Highland: deep, earthy and slightly coppery rather than brass- or gold-yellow.

Each triangle is projected along the axis its normal is closest to: the broad faces, the sides, and the faces
toward the pommel and the point. Each direction has its own band of the atlas, so nothing smears on the curved
hilt.

The oak inlays use matte dark aged oak (#2E1B0F) with growth rings, open pores and medullary-ray flecks.

The lost-wax stages in the viewer follow the paper's description (pp. 9–11): the wax model with its
gating system, the clay investment shell (40 % clay, 50 % quartz sand, 10 % ash) poured from the pommel end,
the raw casting with sprues still attached, and the finished weapon. The gating layout is schematic.

## Run it

```bash
python3 -m http.server 8000
```

Then open http://localhost:8000. The page must be served over HTTP because the GLBs are fetched.

**GitHub Pages:** in *Settings → Pages*, deploy from this branch at the root folder.
The site works as-is: three.js comes from jsDelivr through an import map, and no build step is needed.

**Telegram Mini App:** in [@BotFather](https://t.me/BotFather), use `/newapp` (or *Bot Settings → Menu Button*)
and give it the HTTPS Pages URL. The page calls `Telegram.WebApp.ready()` and `expand()`, disables
vertical swipe-to-close so that one-finger orbiting works, and matches the header colour. Telegram's in-app
browser cannot start AR, so the AR dialog offers *Open in browser*, which deep-links to `?ar=A|B|C`.

**AR:** `<model-viewer>` loads on demand and places the sword lying flat at true scale, lit by the same studio HDRI. It uses WebXR or Scene Viewer
on ARCore Android phones and Quick Look on iOS (model-viewer generates the USDZ from the GLB).

URL parameters: `?subtype=B`, `?ar=C`, `?hdri=0` (use the procedural softbox studio instead of `assets/studio.hdr`), `?bloom=0`, `?plinth=0` (no display base), `?finish=excavated` (the **Excavated** surface: a visualisation of the sword as excavated, with 3,400 years of patina).

## Rebuild the assets

```bash
pip install -r requirements.txt
```

```bash
python3 src/generate_sword.py --subtype all --no-step
```

```bash
python3 src/export_web.py
```

```bash
npm install && npx playwright install chromium
```

```bash
node src/render_turntable.cjs
```

The first command writes STL files into `output/` (git-ignored) and refreshes `assets/preview.png`. The second
writes the GLBs and `assets/specs.json`. The last renders `assets/turntable_360.mp4` and needs ffmpeg.

The video renderer also accepts `--subtype C`, `--width 1080 --height 1920`, `--frames`, `--gpu`, `--no-hdri`, `--no-plinth` and
`--offline-modules ./node_modules` (serve three.js locally instead of from the CDN).

`generate_sword.py` can also make printable parts: `--split` cuts the sword into bed-sized pieces with pin holes.

## 3D Printing & Downloads

Free, watertight STL meshes at 1:1 scale (mm), ready for any slicer. The links download the files directly. To turn a model in 3D first, open it in the [`assets/printable/`](assets/printable/) folder on GitHub.

| File | What it is | Size on the bed |
|---|---|---|
| [`lchashen_subtype_A.stl`](https://github.com/grafofcordon/lchashen-sword-3d/raw/main/assets/printable/lchashen_subtype_A.stl) | Subtype A, the Burial I sword, in one piece | 520 × 45 × 36 mm: needs a large-format printer (≥ 520 mm) |
| [`lchashen_subtype_B.stl`](https://github.com/grafofcordon/lchashen-sword-3d/raw/main/assets/printable/lchashen_subtype_B.stl) | Subtype B (ornamented band at the junction), one piece | 520 × 47 × 36 mm |
| [`lchashen_subtype_C.stl`](https://github.com/grafofcordon/lchashen-sword-3d/raw/main/assets/printable/lchashen_subtype_C.stl) | Subtype C (framed hilt with U-shaped recess), one piece | 520 × 45 × 36 mm |
| [`lchashen_subtype_A_part1of2.stl`](https://github.com/grafofcordon/lchashen-sword-3d/raw/main/assets/printable/lchashen_subtype_A_part1of2.stl) | Subtype A, blade half (tip end) | fits a 256 × 256 mm bed, placed diagonally |
| [`lchashen_subtype_A_part2of2.stl`](https://github.com/grafofcordon/lchashen-sword-3d/raw/main/assets/printable/lchashen_subtype_A_part2of2.stl) | Subtype A, hilt half (guard, grip, pommel) | fits a 256 × 256 mm bed, placed diagonally |

The textured web models are also downloadable for Blender, game engines or AR:
[`lchashen_sword_A.glb`](https://github.com/grafofcordon/lchashen-sword-3d/raw/main/assets/lchashen_sword_A.glb),
[`lchashen_sword_B.glb`](https://github.com/grafofcordon/lchashen-sword-3d/raw/main/assets/lchashen_sword_B.glb),
[`lchashen_sword_C.glb`](https://github.com/grafofcordon/lchashen-sword-3d/raw/main/assets/lchashen_sword_C.glb).

**Recommended slicer settings (FDM)**

- **Rigidity:** 100 % infill, or at least 5 perimeter walls with 40 % gyroid infill. The blade is thin, and this keeps it from flexing.
- **Supports are required.** The blade is ribbed on both faces, so a part lying flat touches the bed only along its midrib. Use tree (organic) supports, touching the build plate only, plus a 5–8 mm brim.
- **Layers:** 0.12–0.16 mm layer height brings out the midrib, the side ribs, the fullers and the hilt ribs.
- **Material:** PLA or PLA+ is easiest, and PETG is tougher. A full-size PLA print at 100 % infill weighs about 90 g; the same shape in tin bronze would weigh about 635 g.

**Joining the two halves:** each cut face has a matching 2.2 mm hole, 12 mm deep. Glue in a 24 mm length of 1.75 mm filament, or a 2 mm steel rod, as the alignment peg. Then glue the halves with CA glue or two-part epoxy and sand the seam.

**Not included:** the punched herringbone ornament inside the fullers is about 0.05 mm deep on the original. That is far below what a printer can reproduce, so it is a surface texture in the web viewer only. The fullers and ribs themselves are real geometry.

**Licence and attribution:** these are educational museum reconstructions, shared under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) after Semyan, I., Sargsyan, R., Soghomonyan, H., Chechushkov, I. & Vardanyan, B. (2026), *Late Bronze Age Swords of the Lchashen-type*, *Open Archaeology* 12(1): 20250093, [doi:10.1515/opar-2025-0093](https://doi.org/10.1515/opar-2025-0093). You may print, remix and share them, including commercially, as long as you credit that article and this repository. The models are independent reconstructions, not produced or endorsed by the authors, and are display pieces, not for sparring.

To regenerate them, or split another subtype, run `python3 src/generate_sword.py --subtype A --split --pieces 2 --no-step --out assets/printable` (`--bed` sets your bed size).

## Credits

* Research, dimensions, typology and the reference photograph (`assets/reference/figure4.png`, the sword from
  Burial I, HMA 2007/2; Vardanyan 2023) are from Semyan et al. 2026, *Open Archaeology*, published under
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
* The 3D model is an independent parametric reconstruction. It was not produced or endorsed by the authors.
* Studio HDRI `assets/studio.hdr`: "Studio Small 09" from [Poly Haven](https://polyhaven.com/a/studio_small_09) (CC0).
* Paper figures in `video_assets/figures/` and the data in the charts and films are from the same article (CC BY 4.0).
  Per-figure sources (Vardanyan 2023, Petrosyan 2018, History Museum of Armenia) are in `video_assets/figures/CREDITS.md`.
  In the films, line drawings are shown light on dark and the white paper ground of Figs. 4 and 6 is removed.
* The Lchashen–Metsamor periodisation in the films follows Avetisyan et al. (1996), as tabulated in the Project ArAGATS
  1998 preliminary report (Table 1); the timeline is redrawn, not reproduced.
* Film narration is synthetic speech from Microsoft's online text-to-speech service via the open-source `edge-tts`
  client (voices en-GB-RyanNeural and ru-RU-DmitryNeural).
* Libraries loaded by the page from jsDelivr (not bundled): three.js r169 (MIT) and model-viewer 4.0.0 (Apache-2.0).
  The Telegram Mini App script is loaded from telegram.org.
* Build tools (not bundled): build123d (Apache-2.0) / OpenCascade (LGPL-2.1), trimesh (MIT), numpy / scipy (BSD),
  Pillow (MIT-CMU), matplotlib, Playwright (Apache-2.0), ffmpeg.
* Typefaces used only to render charts and video frames (no font files are bundled): Caladea (Apache-2.0),
  Inter (OFL-1.1), Liberation Serif (OFL-1.1) and DejaVu (Bitstream Vera licence).

### Privacy

The page has no analytics, cookies or local storage, and sends nothing anywhere. A visit fetches code only from
jsDelivr (three.js, and model-viewer when AR opens) and from telegram.org (the Mini App script), so those hosts
see the visitor's IP address, as with any CDN.
