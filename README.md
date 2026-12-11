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
| `index.html` | Zero-build Three.js viewer that also runs as a Telegram Mini App and on GitHub Pages. It has studio lighting with HDRI reflections, touch orbit and pinch zoom, camera presets (Full Sword, U-Shaped Guard, Cross-Section with a movable cut, Mushroom Pommel), switching between subtypes A, B and C, the four lost-wax casting stages, X-Ray and wireframe modes, an AR "View on Your Desk" mode, and a museum placard. |
| `assets/lchashen_sword_{A,B,C}.glb` | Web-ready glTF models (3.6–4.6 MB each). Each has two PBR meshes: `bronze` (#B88A44, metallic 0.92, roughness 0.26) and `wood_inlay` (aged oak #3E2716, metallic 0, roughness 0.78). Units are metres, Y-up, true 52 cm scale. |
| `assets/turntable_360.mp4` | Seamless 10 s, 300-frame, 30 fps, 360° turntable for Telegram channels: H.264 High, yuv420p, 1080×1350. |
| `assets/specs.json` | Dimensions, mass, balance and triangle counts for each subtype (read by the placard). |
| `assets/preview.png` | Verification sheet: the model next to the paper's Fig. 4 at the same scale, plus cross-sections. |
| `src/generate_sword.py` | Parametric CAD generator (build123d / OpenCascade) that writes STL and STEP files, the preview sheet and mass properties. |
| `src/export_web.py` | Exports the GLBs. Normals are evaluated on the exact B-rep surfaces, so shading is clean. |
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

**AR:** `<model-viewer>` loads on demand and places the sword lying flat at true scale. It uses WebXR or Scene Viewer
on ARCore Android phones and Quick Look on iOS (model-viewer generates the USDZ from the GLB).

URL parameters: `?subtype=B`, `?ar=C`, `?hdri=0` (skip the Poly Haven HDRI and use the built-in softbox studio).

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

The video renderer also accepts `--subtype C`, `--width 1080 --height 1920`, `--frames`, `--gpu`, `--hdri` and
`--offline-modules ./node_modules` (serve three.js locally instead of from the CDN).

`generate_sword.py` can also make printable parts: `--split` cuts the sword into bed-sized pieces with pin holes.

## Credits

* Research, dimensions, typology and the reference photograph (`assets/reference/figure4.png`, the sword from
  Burial I, HMA 2007/2; Vardanyan 2023) are from Semyan et al. 2026, *Open Archaeology*, published under
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
* The 3D model is an independent parametric reconstruction. It was not produced or endorsed by the authors.
* Optional studio HDRI: [Poly Haven](https://polyhaven.com) (CC0). Libraries: three.js, model-viewer,
  build123d / OpenCascade, trimesh.
