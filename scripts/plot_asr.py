"""Plot transcription accuracy against speed for every model run of a meeting.

Reads, for each model folder that has both:
  outputs/comparison/<model>/<meeting>.summary.json   (scripts/compare.py)
  outputs/transcripts/<model>/<meeting>.run.json      (scripts/transcribe.py)

x = full-pipeline real-time factor (transcribe + align + diarise, divided by
    audio length; for runs that reused a diarisation, the original diarisation
    time is added back so all models are compared on the same footing)
y = WER (headline, all errors counted) and WER excluding automatic C0s

Writes notes/figures/asr_wer_vs_speed_<meeting>.png

Usage:
    python scripts/plot_asr.py --meeting ES2002a
"""

import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

BLUE, TEXT, MUTED, GRID = "#257de0", "#1f1f1f", "#6b6b6b", "#e6e6e6"


def load(meeting: str, comp_root: Path, tr_root: Path) -> list[dict]:
    rows = []
    for summ in sorted(comp_root.glob(f"*/{meeting}.summary.json")):
        model = summ.parent.name
        run = tr_root / model / f"{meeting}.run.json"
        if not run.exists():
            continue
        s, r = json.loads(summ.read_text()), json.loads(run.read_text())
        rows.append({
            "model": model,
            "rtf": r.get("realtime_factor_full_pipeline", r["realtime_factor"]),
            "wer": 100 * s["WER"], "wer_c0": 100 * s["WER_excluding_auto_C0"],
        })
    return sorted(rows, key=lambda x: x["rtf"])


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--meeting", default="ES2002a")
    p.add_argument("--comparison", type=Path, default=Path("outputs/comparison"))
    p.add_argument("--transcripts", type=Path, default=Path("outputs/transcripts"))
    p.add_argument("--out", type=Path, default=Path("notes/figures"))
    args = p.parse_args()

    rows = load(args.meeting, args.comparison, args.transcripts)
    if not rows:
        raise SystemExit("No model has both a summary.json and a run.json yet.")
    plt.rcParams.update({"font.size": 10, "font.family": "DejaVu Sans"})
    fig, ax = plt.subplots(figsize=(7.5, 4.5), dpi=150)
    xs = [r["rtf"] for r in rows]

    # Secondary series first, so the headline series sits on top.
    ax.plot(xs, [r["wer_c0"] for r in rows], color=BLUE, alpha=0.45, linewidth=1.5,
            linestyle="--", marker="o", markersize=8, markerfacecolor="white",
            markeredgewidth=2, label="WER excluding automatic C0s")
    ax.plot(xs, [r["wer"] for r in rows], color=BLUE, linewidth=2, marker="o",
            markersize=9, markeredgecolor="white", markeredgewidth=2,
            label="WER (all errors) - headline")

    # Points closer than ~15% of the x-range get their labels pushed apart
    # (earlier point's label to the left, later point's to the right).
    span_all = (max(xs) - min(xs)) or 1.0
    for i, r in enumerate(rows):
        near_prev = i > 0 and (r["rtf"] - rows[i - 1]["rtf"]) < 0.15 * span_all
        near_next = i < len(rows) - 1 and (rows[i + 1]["rtf"] - r["rtf"]) < 0.15 * span_all
        dx, ha = (10, "left") if near_prev else (-10, "right") if near_next else (0, "center")
        ax.annotate(f"{r['model']}\n{r['wer']:.1f}%", (r["rtf"], r["wer"]),
                    textcoords="offset points", xytext=(dx, 10), ha=ha,
                    fontsize=9, color=TEXT)
        ax.annotate(f"{r['wer_c0']:.1f}%", (r["rtf"], r["wer_c0"]),
                    textcoords="offset points", xytext=(dx, -16), ha=ha,
                    fontsize=8, color=MUTED)

    top = max(r["wer"] for r in rows)
    ax.set_ylim(0, top * 1.3)
    span = max(xs) - min(xs) or 0.2
    ax.set_xlim(min(xs) - 0.25 * span, max(xs) + 0.25 * span)
    ax.yaxis.set_major_formatter(lambda v, _: f"{v:.0f}%")
    ax.xaxis.set_major_formatter(lambda v, _: f"{v:.2f}x")
    ax.set_xlabel("Processing time as a fraction of audio length (lower = faster)",
                  color=MUTED)
    ax.set_ylabel("Word error rate (lower = better)", color=MUTED)
    ax.grid(color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(MUTED)
    ax.tick_params(colors=MUTED, length=0)
    ax.set_title(f"WhisperX on {args.meeting}: accuracy vs speed (CPU, full pipeline)",
                 loc="left", color=TEXT, fontsize=11)
    ax.legend(frameon=False, loc="lower left", fontsize=9)
    fig.tight_layout()
    args.out.mkdir(parents=True, exist_ok=True)
    out = args.out / f"asr_wer_vs_speed_{args.meeting}.png"
    fig.savefig(out)
    print(f"Saved {out}")
    for r in rows:
        print(f"  {r['model']:<16} {r['rtf']:.2f}x  WER {r['wer']:.1f}%  excl C0 {r['wer_c0']:.1f}%")


if __name__ == "__main__":
    main()
