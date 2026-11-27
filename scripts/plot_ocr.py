"""Plot OCR scores (from scripts/score_ocr.py) for the write-up.

Writes:
  notes/figures/ocr_overall.png   CER and WER per engine, all sample images pooled
  notes/figures/ocr_by_type.png   CER and WER per engine, one panel per image type

Usage:
    python scripts/plot_ocr.py
"""

import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ENGINES = ["tesseract_raw", "tesseract_prep", "easyocr"]
LABELS = {"tesseract_raw": "Tesseract (raw)", "tesseract_prep": "Tesseract (preprocessed)",
          "easyocr": "EasyOCR"}
COLOURS = {"tesseract_raw": "#257de0", "tesseract_prep": "#f47230", "easyocr": "#00b894"}
TYPES = [("type:slide", "Presentation slides"), ("type:screenshot", "Desktop screenshots"),
         ("type:photo_of_screen", "Photo of a screen")]
TEXT, MUTED, GRID = "#1f1f1f", "#6b6b6b", "#e6e6e6"


def style(ax, ymax):
    ax.set_ylim(0, ymax)
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0f}%")
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(MUTED)
    ax.tick_params(colors=MUTED, length=0)


def bars(ax, subset, summary, ymax):
    metrics = ["CER", "WER"]
    width = 0.26
    for i, e in enumerate(ENGINES):
        vals = [100 * summary[e][subset][m] for m in metrics]
        xs = [k + (i - 1) * (width + 0.02) for k in range(len(metrics))]
        ax.bar(xs, vals, width, color=COLOURS[e], label=LABELS[e])
        for x, v in zip(xs, vals):
            ax.text(x, v + ymax * 0.015, f"{v:.1f}", ha="center", va="bottom",
                    fontsize=8, color=TEXT)
    ax.set_xticks(range(len(metrics)))
    ax.set_xticklabels(["Character error rate", "Word error rate"], color=TEXT)
    style(ax, ymax)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--summary", type=Path, default=Path("outputs/slides/ocr_summary.json"))
    p.add_argument("--out", type=Path, default=Path("notes/figures"))
    args = p.parse_args()
    summary = json.loads(args.summary.read_text())
    args.out.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.size": 10, "font.family": "DejaVu Sans"})

    n = summary[ENGINES[0]]["all"]["images"]
    fig, ax = plt.subplots(figsize=(7, 4), dpi=150)
    top = max(100 * summary[e]["all"][m] for e in ENGINES for m in ("CER", "WER"))
    bars(ax, "all", summary, top * 1.2)
    ax.set_title(f"OCR error rates, all {n} sample images pooled (lower is better)",
                 loc="left", color=TEXT, fontsize=11)
    ax.legend(frameon=False, loc="upper left", fontsize=9)
    fig.tight_layout()
    fig.savefig(args.out / "ocr_overall.png")

    present = [(k, n) for k, n in TYPES if k in summary[ENGINES[0]]]
    fig, axes = plt.subplots(1, len(present), figsize=(4.5 * len(present), 4), dpi=150,
                             squeeze=False)
    axes = axes[0]
    for ax, (key, name) in zip(axes, present):
        k = summary[ENGINES[0]][key]["images"]
        top = max(100 * summary[e][key][m] for e in ENGINES for m in ("CER", "WER"))
        bars(ax, key, summary, top * 1.2)
        ax.set_title(f"{name} (n={k})", loc="left", color=TEXT, fontsize=10)
        ax.tick_params(axis="x", labelsize=8)
    axes[0].legend(frameon=False, loc="upper left", fontsize=8)
    fig.suptitle("OCR error rates by image type (lower is better; note each panel has its own scale)",
                 x=0.01, ha="left", color=TEXT, fontsize=11)
    fig.tight_layout()
    fig.savefig(args.out / "ocr_by_type.png")
    print(f"Saved figures to {args.out}")


if __name__ == "__main__":
    main()
