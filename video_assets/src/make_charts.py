#!/usr/bin/env python3
"""
Editorial data plates for the video pack, styled like a museum exhibition
panel: matte warm charcoal ground, parchment type, muted tin-bronze and
oxidised-slate marks, serif headings, 0.6 pt hairlines, no grid, no shadows.

    python3 video_assets/src/make_charts.py        # -> video_assets/charts/*.png (1920x1080)
    python3 video_assets/src/make_charts.py --bare --out DIR   # no footer (the documentary adds its own citation)
    python3 video_assets/src/make_charts.py --lang ru          # -> charts/*_ru.png (Russian labels, DejaVu Serif)

Data: Semyan et al. 2026, Open Archaeology 12(1): 20250093, Table 1 (pXRF,
wt%) and Figure 14 (10 controlled bouts per pairing).  CC BY 4.0.
"""
from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "charts"

BG, INK, MUTED = "#141517", "#EAE3D2", "#9C968A"
BRONZE, SLATE, RULE = "#A87F4D", "#5A626A", "#6B675F"
SOURCE = ("Source: Semyan et al. 2026, Late Bronze Age Swords of the Lchashen-type, "
          "Open Archaeology 12(1): 20250093 · CC BY 4.0")


BARE = False
LANG = "en"

# every word on the plates, per language
TEXT = {
    "en": {
        "source": SOURCE,
        "m_title": "Two alloys in one sword",
        "m_kicker": "Metallurgy · hilt and blade measured separately",
        "m_dek": "Tin content differs between hilt and blade in Karashamb-3 and -5: evidence that hilts\n"
                 "may have been cast on, from a separate batch of metal, rather than poured with the blade.",
        "band": "8–12 % Sn  ·  typical regional range",
        "differ": "batches differ", "close": "close match", "whole": "whole object",
        "samples": ["Karashamb-3", "Karashamb-4", "Karashamb-5", "Karashamb-6"],
        "context": ["Tomb 211", "Tomb 322", "Ritual altar, B1", "Ritual altar, B1"],
        "lchashen": "Lchashen\nTomb 98", "axis": "Tin, Sn wt %", "hilt": "Hilt", "blade": "Blade",
        "m_note": "pXRF surface readings, indicative only. Karashamb-2 (0.12 % Sn) omitted as anomalous, as in the paper.",
        "c_title": "The sword needs protection to win",
        "c_kicker": "Controlled fencing trials · 30 bouts",
        "c_dek": "Against the spear's reach the sword won 3 of 10 bouts. With a buckler it edged the axe 6–4,\n"
                 "and behind a large shield, closing to its best range, it won 8 of 10.",
        "rows": [("Sword", "versus spear", 3), ("Sword & buckler", "versus axe & buckler", 6),
                 ("Sword & shield", "versus axe & shield", 8)],
        "of10": "of 10\nto the sword", "won": "Bout won by the sword", "lost": "Bout won by the opponent",
        "legend_gap": 0.19,
        "c_note": "Fencers: A. Lavrov and I. Semyan. Ten bouts per pairing; an experimental series, not a statistical sample.",
        "suffix": "",
    },
    "ru": {
        "source": ("Источник: Semyan et al. 2026, Late Bronze Age Swords of the Lchashen-type, "
                   "Open Archaeology 12(1): 20250093 · CC BY 4.0"),
        "m_title": "Два сплава в одном мече",
        "m_kicker": "Металлургия · рукоять и клинок измерены раздельно",
        "m_dek": "У мечей Карашамб-3 и -5 содержание олова в рукояти и клинке различается: вероятно, рукоять\n"
                 "отливали на готовый клинок из другой плавки, а не вместе с ним.",
        "band": "8–12 % Sn  ·  типично для региона",
        "differ": "разные плавки", "close": "близкие значения", "whole": "весь предмет",
        "samples": ["Карашамб-3", "Карашамб-4", "Карашамб-5", "Карашамб-6"],
        "context": ["погр. 211", "погр. 322", "ритуальный алтарь, B1", "ритуальный алтарь, B1"],
        "lchashen": "Лчашен\nпогр. 98", "axis": "Олово, Sn, мас. %", "hilt": "Рукоять", "blade": "Клинок",
        "m_note": "Поверхностные замеры pXRF, ориентировочные. Карашамб-2 (0,12 % Sn) исключён как аномальный, как и в статье.",
        "c_title": "Мечу нужна защита, чтобы победить",
        "c_kicker": "Контролируемые фехтовальные поединки · 30 схваток",
        "c_dek": "Против копья меч выиграл 3 схватки из 10. С баклером он одолел топор со счётом 6:4,\n"
                 "а под прикрытием большого щита, сблизившись на свою дистанцию, — 8 из 10.",
        "rows": [("Меч", "против копья", 3), ("Меч и баклер", "против топора и баклера", 6),
                 ("Меч и щит", "против топора и щита", 8)],
        "of10": "из 10\nза мечом", "won": "Победа меча", "lost": "Победа противника",
        "legend_gap": 0.13,
        "c_note": "Фехтовальщики: А. Лавров и И. Семян. По 10 схваток на пару; экспериментальная серия, а не статистическая выборка.",
        "suffix": "_ru",
    },
}


def num(v, places=2):
    """Number in the plate's language: decimal comma in Russian."""
    s = f"{v:.{places}f}"
    return s.replace(".", ",") if LANG == "ru" else s


def first_font(*names):
    have = {f.name for f in font_manager.fontManager.ttflist}
    return next((n for n in names if n in have), "serif")


SERIF = first_font("Georgia", "Caladea", "DejaVu Serif")   # Russian plates switch to DejaVu Serif
SANS = first_font("Inter", "DejaVu Sans")

plt.rcParams.update({
    "font.family": SANS, "font.size": 15, "text.color": INK,
    "axes.facecolor": BG, "figure.facecolor": BG, "savefig.facecolor": BG,
    "axes.edgecolor": RULE, "axes.linewidth": 0.6, "axes.labelcolor": MUTED,
    "xtick.color": MUTED, "ytick.color": MUTED, "xtick.major.width": 0.6, "ytick.major.width": 0.6,
    "xtick.major.size": 4, "ytick.major.size": 0, "axes.grid": False,
    "legend.frameon": False,
})


def plate(title: str, kicker: str, dek: str):
    """1920x1080 canvas with the shared exhibition-panel header and footer."""
    fig = plt.figure(figsize=(19.2, 10.8), dpi=100)
    fig.text(0.07, 0.905, kicker.upper(), fontsize=14, color=BRONZE, family=SANS,
             fontweight="medium", va="bottom")
    fig.text(0.07, 0.80, title, fontsize=44, family=SERIF, color=INK, va="bottom")
    fig.text(0.07, 0.755, dek, fontsize=17, color=MUTED, family=SANS, va="top", linespacing=1.45)
    if not BARE:
        fig.add_artist(plt.Line2D([0.07, 0.93], [0.075, 0.075], color=RULE, lw=0.6))
        fig.text(0.07, 0.045, T()["source"], fontsize=12, color=MUTED, va="center")
    return fig


def T():
    return TEXT[LANG]


def style_axis(ax, keep=("bottom",)):
    for side, sp in ax.spines.items():
        sp.set_visible(side in keep)
        sp.set_linewidth(0.6)


def chart_metallurgy():
    # Table 1, tin (Sn wt%), pXRF on separately measured hilt and blade zones
    t = T()
    samples, context = t["samples"], t["context"]
    hilt = [5.41, 6.07, 12.37, 13.20]
    blade = [8.91, 7.25, 8.61, 15.17]
    lchashen = 8.0   # Lchashen sword, Tomb 98 (HMA 2188/32): one whole-object value

    fig = plate(t["m_title"], t["m_kicker"], t["m_dek"])
    ax = fig.add_axes([0.07, 0.235, 0.86, 0.40])
    style_axis(ax, keep=("bottom",))

    # the typical range for Late Bronze Age swords of the Armenian Highland
    ax.axhspan(8, 12, color=INK, alpha=0.045, lw=0)
    ax.text(-0.55, 11.8, t["band"], fontsize=12, color=MUTED,
            ha="left", va="top")

    w = 0.30
    for i, (h, b) in enumerate(zip(hilt, blade)):
        x = i + 1
        ax.bar(x - w / 2 - 0.01, h, w, color=BRONZE, lw=0)
        ax.bar(x + w / 2 + 0.01, b, w, color=SLATE, lw=0)
        ax.text(x - w / 2 - 0.01, h + 0.25, num(h), ha="center", va="bottom", fontsize=14, color=INK)
        ax.text(x + w / 2 + 0.01, b + 0.25, num(b), ha="center", va="bottom", fontsize=14, color=INK)
        d = b - h
        verdict = t["differ"] if abs(d) >= 2 else t["close"]
        top = max(h, b) + 1.55
        ax.plot([x - w - 0.01, x + w + 0.01], [top - 0.25, top - 0.25], color=RULE, lw=0.6)
        ax.text(x, top, f"Δ {'+' if d >= 0 else ('−' if LANG == 'ru' else '-')}{num(abs(d))}  ·  {verdict}", ha="center", va="bottom", fontsize=12.5,
                color=BRONZE if abs(d) >= 2 else MUTED)

    # Lchashen reference (no separate hilt/blade measurement published)
    ax.bar(0, lchashen, w * 1.2, color="none", edgecolor=BRONZE, lw=0.9, hatch="////")
    ax.text(0, lchashen + 0.25, num(lchashen, 1), ha="center", va="bottom", fontsize=14, color=INK)
    ax.text(0, lchashen + 1.3, t["whole"], ha="center", va="bottom", fontsize=12.5, color=MUTED)

    ax.set_xticks([0, 1, 2, 3, 4])
    ax.set_xticklabels([t["lchashen"]] + [f"{s}\n{c}" for s, c in zip(samples, context)],
                       fontsize=14, color=INK, linespacing=1.5)
    ax.tick_params(axis="x", length=0, pad=12)
    ax.set_yticks([])
    ax.set_ylim(0, 18.6)
    ax.set_xlim(-0.6, 4.6)
    fig.text(0.07, 0.645, t["axis"], fontsize=13, color=MUTED, va="bottom")

    # legend as quiet keyed labels
    lx, ly = 0.78, 0.64
    for k, (c, lab) in enumerate(((BRONZE, t["hilt"]), (SLATE, t["blade"]))):
        fig.patches.append(plt.Rectangle((lx + k * 0.095, ly), 0.012, 0.02, transform=fig.transFigure,
                                         color=c, lw=0))
        fig.text(lx + k * 0.095 + 0.018, ly + 0.01, lab, fontsize=14, color=INK, va="center")
    fig.text(0.93, 0.105, t["m_note"],
             fontsize=11.5, color=MUTED, ha="right", va="center")
    fig.savefig(OUT / f"chart_metallurgy{t['suffix']}.png")
    plt.close(fig)


def chart_combat():
    # Figure 14: 10 bouts per pairing
    t = T()
    rows = t["rows"]
    fig = plate(t["c_title"], t["c_kicker"], t["c_dek"])
    ax = fig.add_axes([0.25, 0.15, 0.68, 0.47])
    style_axis(ax, keep=())
    n = len(rows)
    for i, (a, b, won) in enumerate(rows):
        y = n - 1 - i
        # ten bouts as dots: bronze = sword won, slate = opponent won
        for k in range(10):
            ax.scatter(k + 0.5, y, s=900, color=BRONZE if k < won else SLATE, lw=0, zorder=3)
        ax.plot([0, 10], [y - 0.42, y - 0.42], color=RULE, lw=0.6)
        ax.text(10.55, y, f"{won}", fontsize=40, family=SERIF, color=INK, va="center", ha="left")
        ax.text(11.35, y + 0.02, t["of10"], fontsize=12.5, color=MUTED, va="center",
                linespacing=1.3)
    ax.set_xlim(-0.2, 13.2)
    ax.set_ylim(-0.75, n - 0.45)
    for i, (a, b, won) in enumerate(rows):          # row titles, aligned once the limits are set
        yf = ax.transData.transform((0, n - 1 - i))[1] / fig.bbox.height
        fig.text(0.07, yf + 0.018, a, fontsize=22, family=SERIF, color=INK, va="center")
        fig.text(0.07, yf - 0.022, b, fontsize=15, color=MUTED, va="center")
    ax.set_xticks([]); ax.set_yticks([])
    lx, ly = 0.25, 0.63
    for k, (c, lab) in enumerate(((BRONZE, t["won"]), (SLATE, t["lost"]))):
        fig.add_artist(plt.Line2D([lx + k * t["legend_gap"]], [ly + 0.01], marker="o", markersize=15, lw=0,
                                  color=c, transform=fig.transFigure))
        fig.text(lx + k * t["legend_gap"] + 0.014, ly + 0.01, lab, fontsize=14, color=INK, va="center")
    fig.text(0.93, 0.115, t["c_note"],
             fontsize=11.5, color=MUTED, ha="right", va="center")
    fig.savefig(OUT / f"chart_combat{t['suffix']}.png")
    plt.close(fig)


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--bare", action="store_true", help="omit the footer rule and source line")
    ap.add_argument("--lang", default="en", choices=sorted(TEXT))
    a = ap.parse_args()
    OUT, BARE, LANG = a.out, a.bare, a.lang
    if LANG == "ru":
        SERIF = first_font("DejaVu Serif")
    OUT.mkdir(parents=True, exist_ok=True)
    chart_metallurgy()
    chart_combat()
    print("charts ->", OUT, "| serif:", SERIF, "| sans:", SANS)
