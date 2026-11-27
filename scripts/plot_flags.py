"""Timeline chart of the brute-force vague-word flags against the hand labels.

Same layout as the timeline overview (speech / screen capture / whiteboard),
plus two rows:
  Vague-word flags   one thin line per flagged word: red = not part of a
                     labelled reference, green = part of one
  Hand labels        where each labelled reference is (filled = the baseline
                     caught it, hollow = missed)
Stretches that weren't watched are greyed out - nothing there was labelled.

Reads outputs/timeline/<m>/screen_timeline.json and <source>.linked.json and
outputs/deixis/bruteforce_<source>.json (scripts/score_deixis.py).
Writes notes/figures/flags_bruteforce.png.

Usage:
    python scripts/plot_flags.py
"""

import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

TYPE_COLOURS = {"slide": "#257de0", "screenshot": "#f47230", "blank": "#3d3d3d"}
SPEECH, WB, GAP = "#5c5c5c", "#00b894", "#d9d9d9"
MISS, HIT = "#e5484d", "#1a9e55"
TEXT, MUTED, GRID = "#1f1f1f", "#6b6b6b", "#ececec"
ROWS = ["Speech", "Screen capture", "Whiteboard", "Vague-word flags", "Hand labels"]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--source", default="reference")
    p.add_argument("--timeline", type=Path, default=Path("outputs/timeline"))
    p.add_argument("--scores", type=Path, default=None)
    p.add_argument("--out", type=Path, default=Path("notes/figures/flags_bruteforce.png"))
    args = p.parse_args()
    scores = json.loads((args.scores or Path(f"outputs/deixis/bruteforce_{args.source}.json")).read_text())
    meetings = list(scores["watched_spans"])

    data = []
    for m in meetings:
        tl = args.timeline / m / "screen_timeline.json"
        ln = args.timeline / m / f"{args.source}.linked.json"
        if tl.exists() and ln.exists():
            data.append((m, json.loads(tl.read_text()), json.loads(ln.read_text())))
    xmax = max(max(s["end"] for s in t["screens"]) for _, t, _ in data) / 60

    plt.rcParams.update({"font.size": 9, "font.family": "DejaVu Sans"})
    fig, axes = plt.subplots(len(data), 1, figsize=(13, 2.2 * len(data) + 1.2), dpi=150,
                             sharex=True, squeeze=False)
    axes = axes[:, 0]
    h = 0.62
    for ax, (m, tl, ln) in zip(axes, data):
        y = {r: len(ROWS) - 1 - i for i, r in enumerate(ROWS)}
        end = max(s["end"] for s in tl["screens"])

        for s in ln["segments"]:
            ax.broken_barh([(s["start"] / 60, (s["end"] - s["start"]) / 60)],
                           (y["Speech"] - h / 2, h), facecolor=SPEECH, alpha=0.35, linewidth=0)
        for g in tl["screens"]:
            span = [(g["start"] / 60, (g["end"] - g["start"]) / 60)]
            if g["kind"] == "no_capture":
                ax.broken_barh(span, (y["Screen capture"] - h / 2, h), facecolor="white",
                               edgecolor=GAP, hatch="////", linewidth=0.6)
            else:
                ax.broken_barh(span, (y["Screen capture"] - h / 2, h),
                               facecolor=TYPE_COLOURS.get(g["type"], MUTED),
                               edgecolor="white", linewidth=1.2)
        for w in tl["whiteboard_sessions"]:
            ax.broken_barh([(w["start"] / 60, max(w["end"] - w["start"], 3) / 60)],
                           (y["Whiteboard"] - h / 2, h), facecolor=WB, linewidth=0)

        flags = [f for f in scores["flags"] if f["meeting"] == m]
        fy0, fy1 = y["Vague-word flags"] - 0.42, y["Vague-word flags"] + 0.42
        ax.vlines([f["time"] / 60 for f in flags if not f["hit"]], fy0, fy1,
                  colors=MISS, linewidth=0.35, alpha=0.8)
        ax.vlines([f["time"] / 60 for f in flags if f["hit"]], fy0, fy1,
                  colors=HIT, linewidth=1.4)
        marks = [lb for lb in scores["labels_on_timeline"] if lb["meeting"] == m]
        ax.scatter([lb["time"] / 60 for lb in marks if lb["detected"]],
                   [y["Hand labels"]] * sum(lb["detected"] for lb in marks),
                   marker="v", s=36, color=HIT, edgecolor="white", linewidth=0.6, zorder=3)
        ax.scatter([lb["time"] / 60 for lb in marks if not lb["detected"]],
                   [y["Hand labels"]] * sum(not lb["detected"] for lb in marks),
                   marker="v", s=36, facecolor="white", edgecolor=HIT, linewidth=1.2, zorder=3)

        # grey out what wasn't watched
        watched = scores["watched_spans"][m]
        t = 0.0
        for a, b in sorted((a, b if b is not None else end) for a, b in watched):
            if a > t:
                ax.axvspan(t / 60, a / 60, color="#f0f0f0", alpha=0.85, zorder=4, linewidth=0)
            t = b
        if t < end:
            ax.axvspan(t / 60, end / 60, color="#f0f0f0", alpha=0.85, zorder=4, linewidth=0)

        n_hit = sum(f["hit"] for f in flags)
        ax.text(xmax * 1.01, y["Vague-word flags"],
                f"{len(flags)} flags\n{n_hit} hits ({100 * n_hit / max(len(flags), 1):.1f}%)",
                va="center", ha="left", fontsize=8, color=TEXT)
        ax.text(xmax * 1.01, y["Hand labels"],
                f"{len(marks)} labels\n{sum(lb['detected'] for lb in marks)} caught",
                va="center", ha="left", fontsize=8, color=TEXT)

        ax.set_yticks([y[r] for r in ROWS])
        ax.set_yticklabels(ROWS, color=MUTED)
        ax.set_ylim(-0.6, len(ROWS) - 0.4)
        ax.set_xlim(0, xmax)
        ax.set_title(m, loc="left", fontsize=10, color=TEXT, pad=3)
        ax.grid(axis="x", color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        for s in ("top", "right", "left"):
            ax.spines[s].set_visible(False)
        ax.spines["bottom"].set_color(GRID)
        ax.tick_params(colors=MUTED, length=0)

    axes[-1].set_xlabel("Minutes from start of meeting audio", color=MUTED)
    handles = [Line2D([], [], color=MISS, linewidth=1, label="Flag, not a reference"),
               Line2D([], [], color=HIT, linewidth=2, label="Flag, part of a reference"),
               Line2D([], [], marker="v", linestyle="", color=HIT, label="Label caught"),
               Line2D([], [], marker="v", linestyle="", markerfacecolor="white",
                      markeredgecolor=HIT, label="Label missed"),
               Patch(facecolor="#f0f0f0", label="Not watched / not labelled"),
               Patch(facecolor=TYPE_COLOURS["slide"], label="Slide"),
               Patch(facecolor=TYPE_COLOURS["screenshot"], label="Screenshot"),
               Patch(facecolor=WB, label="Whiteboard drawing")]
    fig.legend(handles=handles, loc="upper left", ncol=8, frameon=False, fontsize=8,
               bbox_to_anchor=(0.01, 0.995))
    fig.text(0.99, 0.965, f"Brute-force baseline: every {', '.join(scores['vague_terms'])} "
             f"flagged · word precision {100 * scores['word_precision']:.1f}% · "
             f"recall {100 * scores['label_recall']:.0f}% · {args.source} transcript",
             ha="right", va="top", fontsize=7.5, color=MUTED)
    fig.tight_layout(rect=(0, 0, 0.9, 0.95))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.out)
    print(f"Saved {args.out}")


if __name__ == "__main__":
    main()
