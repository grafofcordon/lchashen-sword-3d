#!/usr/bin/env python3
"""
Assemble the short documentary on Semyan et al. (2026) from the video pack.

    python3 video_assets/src/assemble_documentary.py            # full build
    python3 video_assets/src/assemble_documentary.py --lang ru  # Russian film (documentary_ru.py)
    python3 video_assets/src/assemble_documentary.py --stills DIR   # review frames only (no video encode)

Pipeline
  1. Narration: each sentence of SCRIPT is synthesised with edge-tts
     (en-GB-RyanNeural, rate -5 %), cached, and trimmed of padding.
  2. Timing: every paragraph gets a slot = lead-in + measured speech + pause.
     Its shots share the slot (clips never run past their own length), so the
     picture follows the voice.  0.5 s cross-dissolves between all shots.
  3. Picture: paper figures are laid on the slate ground (#141517) with a
     slow linear Ken Burns crop; line drawings are printed in parchment ink
     and white photo grounds are keyed out, so no white page edges show.
     Every depiction from the paper carries its Harvard citation, lower left.
  4. Output: video_assets/Lchashen_Sword_Documentary.mp4 (1920x1080, 30 fps,
     H.264 High, yuv420p, AAC, soft English subtitle track),
     video_assets/narration.mp3 and video_assets/narration.srt, all on one
     timeline.

Needs: ffmpeg, Pillow, numpy, edge-tts and network access to its speech
service (speech.platform.bing.com).  Behind an HTTPS proxy, set HTTPS_PROXY
and, if the proxy re-signs TLS, SSL_CERT_FILE to its CA bundle.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import textwrap
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent          # video_assets/
FIG, CHARTS, CLIPS = ROOT / "figures", ROOT / "charts", ROOT / "3d_clips"
OUT_MP4 = ROOT / "Lchashen_Sword_Documentary.mp4"
OUT_MP3, OUT_SRT = ROOT / "narration.mp3", ROOT / "narration.srt"

W, H, FPS = 1920, 1080, 30
XF = 15                       # cross-dissolve, frames (0.5 s)
SR = 24000                    # edge-tts sample rate
VOICE, RATE = "en-GB-RyanNeural", "-5%"
LEAD, TAIL, GAP = 0.6, 1.1, 0.42   # s: before a paragraph, after it, between sentences

BG = (0x14, 0x15, 0x17)
INK = (0xEA, 0xE3, 0xD2)
BRONZE = (0xA8, 0x7F, 0x4D)
MUTED = (0x9C, 0x96, 0x8A)
RULE = (0x6B, 0x67, 0x5F)

FONT_DIRS = ["/usr/share/fonts/truetype/liberation", "/usr/share/fonts/truetype/dejavu",
             "/usr/share/fonts/truetype/crosextra", "/usr/share/fonts/opentype/inter"]


def font(names, size):
    for n in names:
        for d in FONT_DIRS:
            p = Path(d) / n
            if p.exists():
                return ImageFont.truetype(str(p), size)
    return ImageFont.load_default(size)


CAP_SERIF = ["LiberationSerif-Regular.ttf", "DejaVuSerif.ttf"]
CAP_SERIF_IT = ["LiberationSerif-Italic.ttf", "DejaVuSerif.ttf"]
HEAD_SERIF = ["Caladea-Regular.ttf", "LiberationSerif-Regular.ttf", "DejaVuSerif.ttf"]
SANS = ["Inter-Regular.otf", "DejaVuSans.ttf"]
SANS_MED = ["Inter-Medium.otf", "DejaVuSans.ttf"]

# ── Harvard citations (shown on every depiction derived from the paper) ──────
CITE = {
    "ctx":   "(Vardanyan 2023; cited in Semyan et al. 2026, Fig. 1–2)",
    "typo":  "(Petrosyan 2018; Vardanyan 2023; cited in Semyan et al. 2026, Fig. 3)",
    "orig":  "(HMA 2007/2; Vardanyan 2023; cited in Semyan et al. 2026, Fig. 4)",
    "exp":   "(Semyan et al. 2026, Figs. 5–10)",
    "fight": "(Semyan et al. 2026, Figs. 11–14)",
    "metal": "(Data from Gevorgyan 1972; Semyan et al. 2026, Table 1)",
    "text1": "(Semyan et al. 2026, §1)",
    "text2": "(Semyan et al. 2026, §2)",
    "3d":    "Digital reconstruction after Semyan et al. (2026)",
    "period": "(Periodisation after Avetisyan et al. 1996; Project ArAGATS 1998 Preliminary Report, Table 1)",
}
REFERENCE = ("Semyan, I., Sargsyan, R., Soghomonyan, H., Chechushkov, I. & Vardanyan, B. (2026) "
             "‘Late Bronze Age Swords of the Lchashen-type: Typology, Technology, and Experimental "
             "Reconstruction of Use’, Open Archaeology, 12(1), p. 20250093. (CC BY 4.0)")


@dataclass
class Shot:
    kind: str                     # fig | chart | clip | card
    src: str                      # file name / card id
    title: str = ""               # caption first line
    cite: str = ""                # CITE key
    weight: float = 1.0
    treat: str = "photo"          # photo | ink (invert line drawing) | key (remove white ground)
    rotate: int = 0               # degrees CCW before layout
    region: tuple = (0, 0, 1, 1)  # normalised source sub-rectangle shown at the start
    zoom: float = 1.06            # end crop = region / zoom
    focus: tuple = (0.5, 0.5)     # zoom centre within region
    start: float = 0.0            # clip in-point, s
    maxlen: float | None = None   # clip shots: never longer than the clip


@dataclass
class Para:
    text: str
    shots: list
    say: dict = field(default_factory=dict)   # spoken-form substitutions (subtitles keep the text)


SCRIPT: list[Para] = [
    Para("On the shores of Lake Sevan, in the Armenian Highland, lies the cemetery of Lchashen. "
         "It gives its name to the Lchashen–Metsamor culture, often associated with the proto-Armenians. "
         "Following Avetisyan and colleagues, it emerged around fifteen hundred BC and lasted until about "
         "eight hundred BC, when the region fell to the expanding kingdom of Urartu.",
         [Shot("card", "culture", "Periodisation of southern Transcaucasia", "period", weight=1.6, zoom=1.02, focus=(0.5, 0.5)),
          Shot("fig", "fig1_burial_plan", "Burial I, Lchashen: plan of the grave", "ctx", treat="ink", zoom=1.08, focus=(0.55, 0.45))],
         say={"Lchashen–Metsamor": "Lchashen Metsamor"}),
    Para("From Burial One came a long bronze sword, of a type made between the fifteenth and "
         "thirteenth centuries before our era.",
         [Shot("fig", "fig2_excavation", "Burial I during excavation", "ctx", zoom=1.10, focus=(0.45, 0.55))]),
    Para("In this period a sword was more than a tool. It demanded scarce metal, specialist casting "
         "and long training, and it marked a warrior elite.",
         [Shot("fig", "fig4_burial1_sword", "The sword from Burial I", "orig", treat="key", rotate=90, zoom=1.05, focus=(0.3, 0.5)),
          Shot("clip", "clip1_excavated_reveal.mp4", "Burial I sword, excavated condition: digital reconstruction", "3d", maxlen=10)]),
    Para("The sword is fifty-two centimetres long, with a forty-three-centimetre blade and a "
         "nine-centimetre hilt. A central rib runs down the blade, flanked by two more, with punched "
         "herringbone ornament in the fuller. Grooves in the hilt held wooden inlays.",
         [Shot("clip", "clip2_guard_macro.mp4", "Pommel, U-shaped recess and ribbed blade: digital reconstruction", "3d", weight=3, maxlen=12),
          Shot("fig", "fig5_replica", "Experimental reconstruction", "exp", zoom=1.08, focus=(0.3, 0.5))]),
    Para("Seven swords and daggers from Lchashen define the type. Subtype A opens into a U-shaped "
         "recess at the base of the blade. Subtype B marks that junction with an ornamented band. "
         "Subtype C combines folded, framed borders with the U-shaped recess.",
         [Shot("fig", "fig3_typology", "Lchashen-type swords, Subtypes A–C", "typo", treat="ink", zoom=1.0),
          Shot("fig", "fig3_typology", "Lchashen-type swords: hilts and blade junctions", "typo", treat="ink",
               region=(0.0, 0.0, 1.0, 0.36), zoom=1.06, focus=(0.5, 0.4)),
          Shot("clip", "clip4_subtypes_orbit.mp4", "Subtypes A, B and C: digital reconstruction", "3d", weight=1.6, maxlen=10)]),
    Para("Similar recesses appear across the Greater Near East, from Marlik and Hasanlu in Iran to "
         "Eastern Anatolia and south-eastern Arabia. Lchashen's smiths adapted the idea into a "
         "design of their own.",
         [Shot("card", "parallels", "Comparable blade–hilt junctions", "text1", zoom=1.02),
          Shot("fig", "fig4_burial1_sword", "The sword from Burial I: hilt and recess", "orig", treat="key", rotate=90,
               region=(0.0, 0.0, 0.42, 1.0), zoom=1.08, focus=(0.35, 0.5))]),
    Para("Portable X-ray fluorescence on swords from Karashamb measured blade and hilt separately. "
         "In Karashamb-3 the blade holds more tin; in Karashamb-5, the hilt. The two parts were not "
         "always poured from one batch, consistent with a hilt cast onto a finished blade, though "
         "surface readings counsel caution.",
         [Shot("chart", "chart_metallurgy", "Tin content of hilt and blade", "metal", zoom=1.025, focus=(0.5, 0.55))],
         say={"Karashamb-3": "Karashamb three", "Karashamb-5": "Karashamb five"}),
    Para("The team then rebuilt the whole chaîne opératoire, in nine stages: design, wax model, clay "
         "mould, casting, cleaning and straightening, finishing, sharpening, decoration, and finally "
         "the wooden inlays.",
         [Shot("card", "stages", "The production sequence", "text2", weight=1.4, zoom=1.02),
          Shot("fig", "fig6_blade_wax", "Wax model of the blade", "exp", treat="key", rotate=90, zoom=1.05),
          Shot("fig", "fig7_wax_model", "Single-piece wax model", "exp", zoom=1.08, focus=(0.4, 0.5))]),
    Para("Two methods were tested. Casting the hilt onto a finished blade gives control, but risks a "
         "weak joint. Casting in one piece avoids the joint, yet a sound blade came only at the "
         "seventh attempt, most often defeated by shrinkage in the massive hilt.",
         [Shot("fig", "fig8_raw_cast", "Single-piece casting with its gating system", "exp", zoom=1.08, focus=(0.3, 0.5)),
          Shot("clip", "clip3_casting_sequence.mp4", "Wax, mould, raw cast, finished sword: digital reconstruction", "3d", weight=1.8, maxlen=10)]),
    Para("The edges were cold-hammered, and the fuller ornament cut, with bronze tools, where labour "
         "and skill are most revealed.",
         [Shot("fig", "fig9_hammering", "Cold hammering of the edge with a bronze hammer", "exp", zoom=1.08, focus=(0.5, 0.45)),
          Shot("fig", "fig10_chiseling", "Chisel-cut ornament along the fuller", "exp", zoom=1.10, focus=(0.5, 0.5))]),
    Para("The replica then faced thirty controlled bouts between two experienced fencers. Against the "
         "spear, the sword won only three of ten: reach decided the fight. With a small buckler against "
         "axe and buckler, it won six. With large shields on both sides, eight.",
         [Shot("fig", "fig11_spear", "Sword versus spear", "fight", zoom=1.07, focus=(0.5, 0.45)),
          Shot("fig", "fig12_buckler", "Sword and buckler versus axe and buckler", "fight", zoom=1.07, focus=(0.5, 0.45)),
          Shot("fig", "fig13_shield", "Sword and shield versus axe and shield", "fight", zoom=1.07, focus=(0.5, 0.4))]),
    Para("The shield let the swordsman close in safely, where speed and point control decided the "
         "bout. This was no universal weapon, but a specialist's arm, demanding skilled smiths and "
         "years of training.",
         [Shot("chart", "chart_combat", "Thirty controlled bouts", "fight", weight=1.5, zoom=1.025, focus=(0.5, 0.55)),
          Shot("fig", "fig5_replica", "Experimental reconstruction", "exp", zoom=1.08, focus=(0.6, 0.5))]),
    Para("One replica and two fencers set clear limits. Yet the evidence places the Armenian Highland "
         "not at the margins, but within the warrior networks of the Late Bronze Age.",
         [Shot("fig", "fig4_burial1_sword", "The sword from Burial I", "orig", treat="key", rotate=90, zoom=1.06, focus=(0.6, 0.5)),
          Shot("clip", "clip1_excavated_reveal.mp4", "Burial I sword, excavated condition: digital reconstruction", "3d", weight=1.4, start=2.0, maxlen=8)]),
]
TITLE_SECONDS, CREDITS_SECONDS = 6.0, 12.0


# ── 1. narration ─────────────────────────────────────────────────────────────
def sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


def spoken(s, say):
    for k, v in say.items():
        s = s.replace(k, v)
    return s


async def _tts(text, dst):
    import edge_tts
    kw = {"proxy": os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")} if \
        (os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")) else {}
    await edge_tts.Communicate(text, VOICE, rate=RATE, **kw).save(str(dst))


def decode(mp3):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(mp3), "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"],
                         check=True, capture_output=True).stdout
    return np.frombuffer(raw, np.float32).copy()


def trim(a, thr=0.004, pad=0.03):
    env = np.convolve(np.abs(a), np.ones(240) / 240, "same")
    idx = np.nonzero(env > thr)[0]
    if not len(idx):
        return a
    p = int(pad * SR)
    return a[max(0, idx[0] - p): idx[-1] + p]


def synthesise(work):
    cache = work / "tts"
    cache.mkdir(parents=True, exist_ok=True)
    out = []
    for para in SCRIPT:
        clips = []
        for s in sentences(para.text):
            say = spoken(s, para.say)
            f = cache / (hashlib.sha1(f"{VOICE}|{RATE}|{say}".encode()).hexdigest()[:16] + ".mp3")
            if not f.exists() or f.stat().st_size == 0:
                for attempt in range(10):          # the service drops connections intermittently
                    try:
                        asyncio.run(_tts(say, f))
                        if f.stat().st_size:
                            break
                    except Exception as e:  # noqa: BLE001 - network hiccups
                        if attempt == 9:
                            raise
                        print(f"  tts retry {attempt + 1}: {type(e).__name__}")
                    time.sleep(2 + 2 * attempt)
            clips.append((s, trim(decode(f))))
        out.append(clips)
    return out


# ── 2. timing ────────────────────────────────────────────────────────────────
def frames(sec):
    return int(round(sec * FPS))


def split_slot(shots, total_f):
    """Share total_f frames between shots by weight, capping clips at their length."""
    n = len(shots)
    alloc = [0] * n
    free = list(range(n))
    remaining = total_f
    while free:
        wsum = sum(shots[i].weight for i in free)
        capped = False
        for i in list(free):
            want = remaining * shots[i].weight / wsum
            cap = shots[i].maxlen
            if cap is not None and want > frames(cap) - XF:
                alloc[i] = frames(cap) - XF
                remaining -= alloc[i]
                free.remove(i)
                capped = True
        if not capped:
            acc = 0
            for k, i in enumerate(free):
                alloc[i] = remaining - acc if k == len(free) - 1 else int(round(remaining * shots[i].weight / wsum))
                acc += alloc[i]
            break
    if sum(alloc) != total_f:
        raise SystemExit(f"slot of {total_f} frames is longer than its capped clips allow: {alloc}")
    if min(alloc) <= XF:
        raise SystemExit(f"slot too short for its shots: {alloc}")
    return alloc


def plan(narr):
    """Return (timeline of (shot, visible_frames), audio placements, srt cues, total frames)."""
    timeline = [(Shot("card", "title", cite=""), frames(TITLE_SECONDS))]
    t = frames(TITLE_SECONDS)
    placements, cues = [], []
    for para, sents in zip(SCRIPT, narr):
        a = t / FPS + LEAD
        for k, (text, audio) in enumerate(sents):
            placements.append((a, audio))
            cues.extend(cue_split(text, a, a + len(audio) / SR))
            a += len(audio) / SR + (GAP if k < len(sents) - 1 else 0)
        slot = frames(a + TAIL) - t
        for shot, n in zip(para.shots, split_slot(para.shots, slot)):
            timeline.append((shot, n))
        t += slot
    timeline.append((Shot("card", "credits"), frames(CREDITS_SECONDS)))
    t += frames(CREDITS_SECONDS)
    return timeline, placements, cues, t


def cue_split(text, t0, t1, limit=84):
    """One cue per sentence; long sentences split at a clause boundary, timed by length."""
    parts = [text]
    while any(len(p) > limit for p in parts):
        out = []
        for p in parts:
            if len(p) <= limit:
                out.append(p)
                continue
            cands = [m.end() for m in re.finditer(r"[,;:]\s", p)] or [m.start() for m in re.finditer(r"\s", p)]
            cut = min(cands, key=lambda c: abs(c - len(p) / 2))
            out += [p[:cut].strip(), p[cut:].strip()]
        parts = out
    total = sum(len(p) for p in parts)
    cues, a = [], t0
    for p in parts:
        b = a + (t1 - t0) * len(p) / total
        width = 46 if len(p) <= 46 else max(24, (len(p) + 1) // 2 + 4)   # balanced two-line cues
        cues.append((a, b, "\n".join(textwrap.wrap(p, width))))
        a = b
    return cues


def srt_time(s):
    ms = int(round(s * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


# ── 3. picture ───────────────────────────────────────────────────────────────
def prepare(shot):
    """Load a figure/chart/card as an RGB image on the slate ground."""
    if shot.kind == "card":
        return card(shot.src)
    path = (CHARTS_BARE / f"{shot.src}{CHART_SUFFIX}.png") if shot.kind == "chart" else FIG / f"{shot.src}.png"
    im = Image.open(path).convert("RGB")
    if shot.rotate:
        im = im.rotate(shot.rotate, expand=True, resample=Image.BICUBIC)
    a = np.asarray(im).astype(np.float32)
    bg, ink = np.array(BG, np.float32), np.array(INK, np.float32)
    if shot.treat == "ink":            # black line on white -> parchment line on slate
        lum = a @ [0.299, 0.587, 0.114]
        k = np.clip((250 - lum) / 230, 0, 1)[..., None] ** 0.85
        a = bg + k * (ink - bg)
    elif shot.treat == "key":          # photo on white paper -> object on slate
        lum = a @ [0.299, 0.587, 0.114]
        ground = np.median(np.concatenate([lum[:6].ravel(), lum[-6:].ravel(), lum[:, :6].ravel(), lum[:, -6:].ravel()]))
        k = np.clip((ground - 10 - lum) / 45, 0, 1)[..., None]
        a = bg + k * (a - bg)
    else:                              # strip any light hairline left by the page layout
        im2 = a @ [0.299, 0.587, 0.114]
        y0, y1, x0, x1 = 0, im2.shape[0], 0, im2.shape[1]
        while y1 - y0 > 50 and im2[y0].mean() > 200: y0 += 1
        while y1 - y0 > 50 and im2[y1 - 1].mean() > 200: y1 -= 1
        while x1 - x0 > 50 and im2[:, x0].mean() > 200: x0 += 1
        while x1 - x0 > 50 and im2[:, x1 - 1].mean() > 200: x1 -= 1
        a = a[y0:y1, x0:x1]
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def caption_layer(shot):
    """Lower-left museum caption: title over Harvard citation, hairline above."""
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    if not shot.cite:
        return lay
    d = ImageDraw.Draw(lay)
    x, y = 96, H - 74
    cite = CITE[shot.cite]
    f_cite = font(CAP_SERIF, 23)
    f_title = font(CAP_SERIF_IT, 26)
    if shot.title:
        d.text((x, y - 36), shot.title, font=f_title, fill=INK + (240,), anchor="ls")
    d.text((x, y), cite, font=f_cite, fill=INK + (190,), anchor="ls")
    top = y - (36 + 34 if shot.title else 30)
    d.line([(x, top), (x + 44, top)], fill=BRONZE + (220,), width=1)
    return lay


CARDS = {   # on-screen text of the cards; documentary_ru.CARDS has the same shape
    "title": {
        "kicker": "LATE BRONZE AGE  ·  ARMENIAN HIGHLAND  ·  15TH–13TH CENTURIES BCE",
        "title": "The Lchashen-type Sword",
        "dek": "Typology, technology and an experimental reconstruction of use",
        "by": "After Semyan, Sargsyan, Soghomonyan, Chechushkov & Vardanyan (2026),",
        "journal": "Open Archaeology 12(1)",
    },
    "culture": {
        "kicker": "PERIODISATION  ·  SOUTHERN TRANSCAUCASIA",
        "title": "The Lchashen–Metsamor culture",
        "dek": "c. 1500–800 BC, from the Late Bronze Age to the Urartian conquest",
        "rows": [("Period", [(1900, 1500, "Middle Bronze Age", 0), (1500, 1150, "Late Bronze Age", 0),
                             (1150, 800, "Early Iron Age", 0), (800, 500, "Middle Iron Age", 0)]),
                 ("Horizon", [(1500, 800, "Lchashen–Metsamor culture", 2), (800, 600, "Urartu", 1),
                              (600, 500, "Achaemenid", 1)])],
        "swords": "Lchashen-type swords, 15th–13th centuries BC",
        "axis": "years BC",
    },
    "parallels": {
        "kicker": "COMPARANDA",
        "title": "A recessed blade–hilt junction across the Greater Near East",
        "rows": [("Northern Iran", "Marlik · Khurvin · Talesh"),
                 ("North-western Iran", "Hasanlu Tepe"),
                 ("Western Iran", "Godin Tepe"),
                 ("South-western Iran", "Haft Tappeh"),
                 ("Armenian Highland", "Lchashen · Karashamb"),
                 ("Eastern Anatolia", ""),
                 ("South-eastern Arabia", "")],
    },
    "stages": {
        "kicker": "CHAÎNE OPÉRATOIRE",
        "title": "Nine stages of production",
        "steps": ["Design of form and proportions", "Wax model", "Clay mould (40 % clay, 50 % quartz sand, 10 % ash)",
                  "Casting (c. 8–12 % tin bronze)", "Sprue removal, cleaning, straightening",
                  "Finishing: edge hammering, grinding, polishing", "Sharpening",
                  "Decoration: chisel-cut ornament", "Organic parts: wooden hilt inlays"],
    },
    "credits": {"kicker": "REFERENCE"},
}
LICENCE = ""


def text_fit(d, xy, text, names, size, fill, max_w=W - 2 * 168, min_size=14, **kw):
    """Draw text, stepping the size down until it fits max_w."""
    while size > min_size and d.textlength(text, font=font(names, size)) > max_w:
        size -= 1
    d.text(xy, text, font=font(names, size), fill=fill, **kw)


def card(kind):
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    x = 168
    t = CARDS.get(kind, {})
    if kind == "title":
        text_fit(d, (x, 360), t["kicker"], SANS_MED, 22, BRONZE, anchor="ls")
        text_fit(d, (x, 480), t["title"], HEAD_SERIF, 104, INK, anchor="ls")
        text_fit(d, (x, 560), t["dek"], HEAD_SERIF, 38, MUTED, anchor="ls")
        d.line([(x, 640), (x + 64, 640)], fill=RULE, width=1)
        text_fit(d, (x, 690), t["by"], CAP_SERIF, 26, INK, anchor="ls")
        text_fit(d, (x, 728), t["journal"], CAP_SERIF_IT, 26, INK, anchor="ls")
    elif kind == "parallels":
        text_fit(d, (x, 250), t["kicker"], SANS_MED, 20, BRONZE, anchor="ls")
        text_fit(d, (x, 330), t["title"], HEAD_SERIF, 54, INK, anchor="ls")
        y = 440
        for region, sites in t["rows"]:
            text_fit(d, (x, y), region, SANS, 27, MUTED, max_w=400, anchor="ls")
            text_fit(d, (x + 420, y), sites, HEAD_SERIF, 34, INK, max_w=W - 2 * x - 420, anchor="ls")
            d.line([(x, y + 22), (W - x, y + 22)], fill=RULE, width=1)
            y += 66
    elif kind == "stages":
        text_fit(d, (x, 200), t["kicker"], SANS_MED, 20, BRONZE, anchor="ls")
        text_fit(d, (x, 280), t["title"], HEAD_SERIF, 56, INK, anchor="ls")
        y = 380
        for i, s in enumerate(t["steps"], 1):
            d.text((x, y), f"{i}", font=font(HEAD_SERIF, 36), fill=BRONZE, anchor="ls")
            text_fit(d, (x + 70, y), s, HEAD_SERIF, 34, INK, max_w=W - 2 * x - 70, anchor="ls")
            y += 62
    elif kind == "culture":
        text_fit(d, (x, 200), t["kicker"], SANS_MED, 20, BRONZE, anchor="ls")
        text_fit(d, (x, 280), t["title"], HEAD_SERIF, 60, INK, anchor="ls")
        text_fit(d, (x, 336), t["dek"], HEAD_SERIF, 32, MUTED, anchor="ls")
        x0, x1, y0, y1 = 1900, 500, x, W - x            # years BC -> pixels (time runs left to right)
        px = lambda yr: y0 + (x0 - yr) / (x0 - x1) * (y1 - y0)
        yy = 470
        for label, bands in t["rows"]:                  # (label, [(from, to, text, emphasis)])
            d.text((x, yy - 18), label.upper(), font=font(SANS_MED, 17), fill=MUTED, anchor="ls")
            top, bot = yy, yy + 74
            for a_, b_, txt, emph in bands:
                xa, xb = px(a_) + 2, px(b_) - 2
                fill = {0: (0x1E, 0x1F, 0x22), 1: (0x2A, 0x2E, 0x33), 2: (0x5C, 0x46, 0x2C)}[emph]
                d.rectangle([xa, top, xb, bot], fill=fill, outline=BRONZE if emph == 2 else RULE, width=1)
                text_fit(d, ((xa + xb) / 2, (top + bot) / 2), txt, HEAD_SERIF, 30 if emph == 2 else 26, INK,
                         max_w=xb - xa - 16, anchor="mm")
            yy += 140
        # sword bracket: 15th-13th centuries BC
        sa, sb, sy = px(1500), px(1200), yy - 20
        d.line([(sa, sy), (sb, sy)], fill=BRONZE, width=3)
        for xx in (sa, sb):
            d.line([(xx, sy - 10), (xx, sy + 10)], fill=BRONZE, width=2)
        text_fit(d, (sa, sy + 44), t["swords"], HEAD_SERIF, 28, INK, anchor="ls")
        # axis
        ay = yy + 70
        d.line([(y0, ay), (y1, ay)], fill=RULE, width=1)
        for yr in range(1900, 499, -100):
            xx = px(yr)
            d.line([(xx, ay), (xx, ay + 8)], fill=RULE, width=1)
            d.text((xx, ay + 36), f"{yr}", font=font(SANS, 20), fill=MUTED, anchor="ms")
        d.text((y1, ay + 70), t["axis"], font=font(SANS, 18), fill=MUTED, anchor="rs")
    elif kind == "credits":
        lines = textwrap.wrap(REFERENCE, 96 if LANG == "en" else 90)
        y = 500 - (len(lines) - 3) * 26
        text_fit(d, (x, y - 70), t["kicker"], SANS_MED, 20, BRONZE, anchor="ls")
        for line in lines:
            text_fit(d, (x, y), line, CAP_SERIF, 36 if LANG == "en" else 32, INK, anchor="ls")
            y += 52 if LANG == "en" else 48
        d.text((x, y + 10), "doi.org/10.1515/opar-2025-0093", font=font(CAP_SERIF_IT, 28), fill=MUTED, anchor="ls")
        if LICENCE:
            text_fit(d, (x, y + 60), LICENCE, CAP_SERIF, 26, MUTED, anchor="ls")
    return im


def layout(im, shot):
    """Display rectangle and start/end crop rectangles (source pixels) for a still."""
    iw, ih = im.size
    rx0, ry0, rx1, ry1 = shot.region
    r = (rx0 * iw, ry0 * ih, rx1 * iw, ry1 * ih)
    if shot.kind in ("chart", "card"):
        box = (0, 0, W, H)
    else:
        box = (96, 72, W - 96, H - 196)
    bw, bh = box[2] - box[0], box[3] - box[1]
    rw, rh = r[2] - r[0], r[3] - r[1]
    s = min(bw / rw, bh / rh)
    dw, dh = round(rw * s), round(rh * s)
    dx, dy = box[0] + (bw - dw) // 2, box[1] + (bh - dh) // 2
    if shot.kind not in ("chart", "card") and dh < bh * 0.6:       # long, thin objects sit a little high
        dy = box[1] + int((bh - dh) * 0.45)
    zw, zh = rw / shot.zoom, rh / shot.zoom
    fx, fy = r[0] + rw * shot.focus[0], r[1] + rh * shot.focus[1]
    ex0 = min(max(fx - zw / 2, r[0]), r[2] - zw)
    ey0 = min(max(fy - zh / 2, r[1]), r[3] - zh)
    return (dx, dy, dw, dh), r, (ex0, ey0, ex0 + zw, ey0 + zh)


def encode_cmd(dst, n):
    return ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
            "-i", "-", "-frames:v", str(n), "-c:v", "libx264", "-preset", "fast", "-crf", "10",
            "-pix_fmt", "yuv420p", str(dst)]


def render_still(shot, n, dst=None, sample=None):
    im = prepare(shot)
    (dx, dy, dw, dh), a, b = layout(im, shot)
    cap = caption_layer(shot)
    proc = subprocess.Popen(encode_cmd(dst, n), stdin=subprocess.PIPE) if dst else None
    base = Image.new("RGB", (W, H), BG)
    picks = []
    for i in range(n):
        u = i / max(1, n - 1)                       # linear: no easing, no speed ramps
        box = tuple(a[k] + (b[k] - a[k]) * u for k in range(4))
        frame = base.copy()
        frame.paste(im.resize((dw, dh), Image.BICUBIC, box=box), (dx, dy))
        frame = Image.alpha_composite(frame.convert("RGBA"), cap).convert("RGB")
        if proc:
            proc.stdin.write(frame.tobytes())
        if sample is not None and i in (0, n // 2):
            picks.append(frame)
    if proc:
        proc.stdin.close()
        if proc.wait():
            raise SystemExit(f"encode failed: {dst}")
    return picks


def render_clip(shot, n, dst, tmp):
    cap = tmp / f"cap_{abs(hash((shot.src, shot.title)))}.png"
    caption_layer(shot).save(cap)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{shot.start:.3f}", "-i", str(CLIPS / shot.src),
                    "-i", str(cap), "-filter_complex", "[0:v][1:v]overlay=0:0:format=auto,format=yuv420p",
                    "-frames:v", str(n), "-r", str(FPS), "-c:v", "libx264", "-preset", "fast", "-crf", "10",
                    str(dst)], check=True)
    got = int(subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v",
                              "-show_entries", "stream=nb_read_frames", "-of", "csv=p=0", str(dst)],
                             capture_output=True, text=True).stdout.strip())
    if got < n:
        raise SystemExit(f"{shot.src}: needs {n} frames from {shot.start}s, clip has {got}")


# ── 4. assembly ──────────────────────────────────────────────────────────────
def build_audio(placements, total_s, wav):
    track = np.zeros(int(total_s * SR) + SR, np.float32)
    for t, a in placements:
        i = int(round(t * SR))
        track[i:i + len(a)] += a
    track = track[:int(round(total_s * SR))]
    pcm = (np.clip(track, -1, 1) * 32767).astype("<i2")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "s16le", "-ar", str(SR), "-ac", "1", "-i", "-",
                    str(wav)], input=pcm.tobytes(), check=True)


def loudnorm(src, dst, extra):
    """Two-pass EBU R128 normalisation to -16 LUFS (spoken-word programme level)."""
    target = "I=-16:TP=-1.5:LRA=11"
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(src), "-af", f"loudnorm={target}:print_format=json",
                        "-f", "null", "-"], capture_output=True, text=True)
    m = json.loads(r.stderr[r.stderr.rindex("{"):])
    af = (f"loudnorm={target}:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}"
          f":measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true,aresample=48000")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-af", af, *extra, str(dst)], check=True)


def use_language(lang):
    """Swap every word on screen and in the voice for another language; the picture stays the same."""
    global LANG, VOICE, OUT_MP4, OUT_MP3, OUT_SRT, CITE, REFERENCE, LICENCE, CARDS, SCRIPT, CHART_SUFFIX
    global CAP_SERIF, CAP_SERIF_IT, HEAD_SERIF, META
    LANG = lang
    if lang == "en":
        return
    import dataclasses
    import importlib
    loc = importlib.import_module(f"documentary_{lang}")
    assert len(loc.NARRATION) == len(SCRIPT) and [len(t) for t in loc.TITLES] == [len(p.shots) for p in SCRIPT], \
        "localisation must have one paragraph per paragraph and one title per shot"
    SCRIPT = [dataclasses.replace(p, text=text, say=say,
                                  shots=[dataclasses.replace(sh, title=tt) for sh, tt in zip(p.shots, titles)])
              for p, (text, say), titles in zip(SCRIPT, loc.NARRATION, loc.TITLES)]
    VOICE, CITE, REFERENCE, LICENCE, CARDS = loc.VOICE, loc.CITE, loc.REFERENCE, loc.LICENCE, loc.CARDS
    OUT_MP4 = ROOT / f"Lchashen_Sword_Documentary_{lang.upper()}.mp4"
    OUT_MP3, OUT_SRT = ROOT / f"narration_{lang}.mp3", ROOT / f"narration_{lang}.srt"
    CHART_SUFFIX = f"_{lang}"
    CAP_SERIF = CAP_SERIF_IT = HEAD_SERIF = ["DejaVuSerif.ttf", "LiberationSerif-Regular.ttf"]   # full Cyrillic
    META = loc.META


def main():
    global CHARTS_BARE
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--work", type=Path, default=None, help="cache/work dir (default: a temp dir)")
    ap.add_argument("--stills", type=Path, default=None, help="write first/middle frame of each still shot here and stop")
    ap.add_argument("--lang", default="en", choices=["en", "ru"], help="narration, captions and cards (default en)")
    a = ap.parse_args()
    use_language(a.lang)
    work = a.work or Path(tempfile.mkdtemp(prefix="doc_"))
    work.mkdir(parents=True, exist_ok=True)

    CHARTS_BARE = work / "charts_bare"            # same plates without their footer: the caption takes its place
    subprocess.run(["python3", str(Path(__file__).with_name("make_charts.py")), "--bare", "--lang", LANG, "--out", str(CHARTS_BARE)],
                   check=True, capture_output=True)

    print("narration: synthesising", sum(len(sentences(p.text)) for p in SCRIPT), "sentences …")
    narr = synthesise(work)
    words = sum(len(p.text.split()) for p in SCRIPT)
    speech = sum(len(x) for s in narr for _, x in s) / SR
    timeline, placements, cues, total_f = plan(narr)
    vis_total = sum(n for _, n in timeline)
    assert vis_total == total_f, (vis_total, total_f)
    print(f"script {words} words, speech {speech:.1f} s, programme {total_f / FPS:.1f} s, {len(timeline)} shots")

    if a.stills:
        a.stills.mkdir(parents=True, exist_ok=True)
        for k, (shot, n) in enumerate(timeline):
            if shot.kind != "clip":
                for j, f in enumerate(render_still(shot, n + XF, sample=True)):
                    f.save(a.stills / f"{k:02d}_{shot.src}_{j}.jpg", quality=88)
        return

    # audio + subtitles on the programme timeline
    wav = work / "narration.wav"
    build_audio(placements, total_f / FPS, wav)
    loudnorm(wav, OUT_MP3, ["-ac", "1", "-c:a", "libmp3lame", "-b:a", "192k"])
    OUT_SRT.write_text("".join(f"{i}\n{srt_time(s)} --> {srt_time(e)}\n{t}\n\n" for i, (s, e, t) in enumerate(cues, 1)))

    # shots: each runs its visible length plus the dissolve into the next
    shots_dir = work / "shots"
    shutil.rmtree(shots_dir, ignore_errors=True)
    shots_dir.mkdir()
    files, lengths = [], []
    for k, (shot, n) in enumerate(timeline):
        n_enc = n + (XF if k < len(timeline) - 1 else 0)
        dst = shots_dir / f"{k:02d}.mp4"
        print(f"  shot {k:02d} {shot.kind:5s} {shot.src:28s} {n / FPS:5.2f} s")
        if shot.kind == "clip":
            render_clip(shot, n_enc, dst, work)
        else:
            render_still(shot, n_enc, dst)
        files.append(dst)
        lengths.append(n_enc)

    # dissolve chain
    inputs, chain, prev, off = [], [], "[0:v]", 0
    for f in files:
        inputs += ["-i", str(f)]
    for k in range(1, len(files)):
        off += lengths[k - 1] - XF
        lab = f"[v{k}]"
        chain.append(f"{prev}[{k}:v]xfade=transition=fade:duration={XF / FPS}:offset={off / FPS:.6f}{lab}")
        prev = lab
    video = work / "video.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(chain), "-map", prev,
                    "-frames:v", str(total_f), "-r", str(FPS), "-c:v", "libx264", "-profile:v", "high",
                    "-preset", "slow", "-crf", "21", "-g", "60", "-pix_fmt", "yuv420p", str(video)], check=True)

    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-i", str(OUT_MP3), "-i", str(OUT_SRT),
                    "-map", "0:v", "-map", "1:a", "-map", "2:s", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                    "-ar", "48000", "-c:s", "mov_text", "-metadata:s:s:0", f"language={META['iso']}",
                    "-metadata:s:a:0", f"language={META['iso']}", "-metadata", f"title={META['title']}",
                    "-t", f"{total_f / FPS:.3f}", "-movflags", "+faststart", str(OUT_MP4)], check=True)
    print("->", OUT_MP4, "|", OUT_MP3.name, "|", OUT_SRT.name)


CHARTS_BARE = CHARTS
LANG, CHART_SUFFIX = "en", ""
META = {"iso": "eng", "title": "The Lchashen-type Sword"}
if __name__ == "__main__":
    main()
