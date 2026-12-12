# Video asset pack: Lchashen-type sword

Editorial material for a short documentary on the Late Bronze Age Lchashen-type sword, styled after European archaeology exhibitions rather than "dark neon" 3D:
- a matte warm charcoal ground and parchment type
- muted tin-bronze and oxidised-slate accents
- serif headings and hairline rules
- slow, linear camera moves

Based on:

> Semyan, I., Sargsyan, R., Soghomonyan, H., Chechushkov, I. & Vardanyan, B. (2026).
> *Late Bronze Age Swords of the Lchashen-type: Typology, Technology, and Experimental
> Reconstruction of Use.* Open Archaeology 12(1): 20250093.
> [doi:10.1515/opar-2025-0093](https://doi.org/10.1515/opar-2025-0093) · CC BY 4.0

## Contents

### `Lchashen_Sword_Documentary.mp4`: the finished film (3 min 26 s)

1920 × 1080, 30 fps, H.264 High `yuv420p`, AAC mono narration normalised to −16 LUFS, with an English soft-subtitle track. It runs from a title card through thirteen narrated sections to a full reference card:
1. Lake Sevan and the Lchashen–Metsamor culture (c. 1500–800 BC, periodisation after Avetisyan et al. 1996), shown on a timeline plate
2. Burial I
3. Elite status
4. Dimensions and blade
5. Subtypes A–C
6. Near Eastern parallels
7. pXRF hilt/blade tin
8. The nine-stage *chaîne opératoire*
9. Integral versus cast-on hilt, and the seventh casting attempt
10. Bronze-tool finishing
11. The 30 fencing bouts
12. Tactical reading
13. Limits and conclusion

- **`narration.mp3`** and **`narration.srt`** are the voice-over and its subtitles on the same timeline as the film, so they line up when laid against it.
- **Voice:** a synthetic voice, edge-tts `en-GB-RyanNeural` at −5 % rate. The script (454 words) is written from the article and is in `src/assemble_documentary.py`.
- **Captions:** every figure, photograph, drawing and chart from the paper carries a Harvard citation in the lower left, in Liberation Serif.
- **Figures on the slate:** line drawings (Figs. 1 and 3) are printed light on the slate ground. The white paper behind Figs. 4 and 6 is removed. Other photographs are shown unaltered. The end card carries only the article reference; this README records these display changes, which CC BY asks to be indicated.
- **Editing:** shots are cut to the measured length of the narration, with 0.5 s cross-dissolves and linear Ken Burns moves. There are no burned-in subtitles.

### `Lchashen_Sword_Documentary_RU.mp4`: Russian version

The same picture and shot order as the English film, with every word localised. The Russian narration runs longer, so the film runs longer too (about 3 min 57 s).
- **Voice:** edge-tts `ru-RU-DmitryNeural` at −5 % rate. The script is written in Russian archaeological terminology (оловянистая бронза, литьё по выплавляемой восковой модели, наливная рукоять, контролируемые фехтовальные поединки) and lives in `src/documentary_ru.py`.
- **Audio and subtitles:** `narration_ru.mp3` and `narration_ru.srt` sit on the film's timeline; the SRT is also embedded as an optional Russian subtitle track.
- **Text:** captions, cards and the reference card are set in DejaVu Serif. Citations keep the Latin author names (e.g. `(Vardanyan 2023; цит. по Semyan et al. 2026, рис. 1–2)`).
- **Subtypes:** given as А, Б, В, following Russian typological convention; the paper's A, B, C.
- **Charts:** `charts/chart_metallurgy_ru.png` and `charts/chart_combat_ru.png`, with decimal commas.

### `figures/`: archival figures from the paper

| File | Paper | Shows |
|---|---|---|
| `fig1_burial_plan.png` | Fig. 1, p. 3 | Burial I stone chamber plan |
| `fig2_excavation.png` | Fig. 2, p. 4 | In-situ excavation photograph |
| `fig3_typology.png` | Fig. 3, p. 5 | Subtypes A–C, line drawings |
| `fig4_burial1_sword.png` | Fig. 4, p. 6 | The Burial I sword |
| `fig5_replica.png` | Fig. 5, p. 6 | Experimental bronze reconstruction |
| `fig6_blade_wax.png` | Fig. 6, p. 7 | Wax model of the blade |
| `fig7_wax_model.png` | Fig. 7, p. 11 | Single-piece wax model |
| `fig8_raw_cast.png` | Fig. 8, p. 12 | Raw casting |
| `fig9_hammering.png` | Fig. 9, p. 12 | Cold hammering of the edge |
| `fig10_chiseling.png` | Fig. 10, p. 13 | Chisel-cut ornament |
| `fig11_spear.png` | Fig. 11, p. 15 | Sword versus spear |
| `fig12_buckler.png` | Fig. 12, p. 15 | Sword-and-buckler versus axe-and-buckler |
| `fig13_shield.png` | Fig. 13, p. 16 | Sword-and-shield versus axe-and-shield |
| `fig14_results.png` | Fig. 14, p. 17 | Results of the fencing trials (the paper's bar chart) |

The figures are the PDF's own embedded rasters, extracted losslessly at their native 300 ppi (no upscaling, sharpening or grading). The only change is trimming white page margins from the two line drawings. That means the resolution is what the journal published: for example, Fig. 4 is 237 × 1562 px. For full-frame 4K shots use slow pans across the image rather than scaling it up.

`figures/CREDITS.md` lists the exact caption and image source of every figure. Several figures credit the History Museum of Armenia, Vardanyan (2023) or Petrosyan (2018); show those credits on screen with the article citation.

### `charts/`: exhibition-plate data charts (1920 × 1080)

- **`chart_metallurgy.png`**: tin content (Sn wt %, pXRF) of hilt versus blade for Karashamb-3 to -6, with the Lchashen sword (single whole-object value, 8.0 %) for reference. It also shows the typical 8–12 % regional range. Karashamb-3 (hilt 5.41 / blade 8.91) and Karashamb-5 (12.37 / 8.61) differ by more than 3 points, consistent with hilts cast on from a separate batch. Karashamb-4 and -6 are close matches.
- **`chart_combat.png`**: the 30 controlled bouts of Fig. 14, one dot per bout:
  - sword versus spear: 3 / 10
  - sword & buckler versus axe & buckler: 6 / 10
  - sword & shield versus axe & shield: 8 / 10

Palette:
- ground `#141517`
- type `#EAE3D2`
- tin-bronze `#A87F4D`
- slate `#5A626A`

Rules are 0.6 pt hairlines, with no grid and no shadows. Headings are set in Georgia where installed (Caladea otherwise) and labels in Inter.

### `3d_clips/`: UI-free camera moves

All clips are 1920 × 1080, 30 fps, H.264 High, `yuv420p`, with a 1 s keyframe interval and `+faststart`. The sword floats with no plinth (`?plinth=0`) in front of a charcoal backdrop. Camera motion is linear in time, so there are no ease-in or ease-out speed ramps.

| Clip | Length | Shot |
|---|---|---|
| `clip1_excavated_reveal.mp4` | 10 s | Burial I sword (subtype A) as an **excavated artifact**. Three-quarter view from the hilt end that rises and dollies in while the light comes up over the first 3.5 s. |
| `clip2_guard_macro.mp4` | 12 s | **Newly finished** subtype A. Steady macro track from the pommel over the oak-inlaid grip, through the U-shaped guard recess, then down the punched herringbone fullers. |
| `clip3_casting_sequence.mp4` | 10 s | Gentle arc while the object cross-fades (0.8 s linear fades) through the lost-wax stages: 1 Wax → 2 Mould → 3 Raw cast → 4 Finished. |
| `clip4_subtypes_orbit.mp4` | 10 s | One full 360° turn at constant speed, cross-fading from subtype A to B to C. |

**About the "excavated" surface:** it is an artistic visualisation, not a scan. A shader layer over the model's PBR textures produces:
- a near-black brown crust on the hilt, with warm coppery exposures
- satin grey-olive tarnished metal on the blade
- green copper salts only in the crevices

It is matched by eye to the colours of the museum photograph in Fig. 4. The same surface is available in the interactive viewer through the **Excavated** button or `?finish=excavated`.

The wax, sprue and clay colours of the casting stages are muted for the video only; the viewer keeps the brighter teal and pink of the experimental wax in Fig. 7.

## Rebuild

```bash
python3 video_assets/src/extract_figures.py --pdf path/to/Semyan_et_al_2026.pdf
```

```bash
python3 video_assets/src/make_charts.py
```

```bash
node video_assets/src/render_clips.cjs
```

```bash
SSL_CERT_FILE=… HTTPS_PROXY=… python3 video_assets/src/assemble_documentary.py --work /tmp/doc   # proxy variables only if your network needs them
```

- **`assemble_documentary.py`** needs ffmpeg, Pillow, numpy and `pip install edge-tts`, plus network access to `speech.platform.bing.com`. Narration is cached per sentence in `--work`, so a rebuild with an unchanged script works offline. `--stills DIR` writes review frames instead of video.
- **`extract_figures.py`** needs poppler-utils (`pdfimages`) and Pillow. The article PDF is not stored in the repo; download it from the DOI above.
- **`make_charts.py`** needs matplotlib. `--bare --out DIR` drops the footer; the documentary uses that version and adds its own citation. `--lang ru` writes the Russian plates.
- **`assemble_documentary.py --lang ru`** builds the Russian film from `src/documentary_ru.py`. The Russian voice sometimes drops connections; the script retries each sentence up to ten times.
- **`render_clips.cjs`** needs Playwright (Chromium) and ffmpeg. It accepts:
  - `--only clip2` (render one clip)
  - `--stills DIR` (five review stills per segment instead of video)
  - `--offline-modules ./node_modules` (three.js from npm instead of the CDN)
  - `--gpu` (use the GPU instead of SwiftShader)

## Notes on the data

- Table 1 lists the Lchashen sword as "Hma 2188/32; Tomb 98", while the running text (p. 8) refers to a Lchashen sword from "Tomb 97". The chart follows the table.
- pXRF is surface-sensitive, and the authors treat these readings as comparative indicators rather than bulk compositions. The chart says so in its footnote.
- The fencing trials are an experimental series of 10 bouts per pairing, not a statistical sample, as the paper stresses.
