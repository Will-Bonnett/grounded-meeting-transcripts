"""Draw the meeting timelines: speech, screen captures and whiteboard drawing.

One panel per meeting, time in minutes on a shared x-axis. Rows:
  Speech            transcript segments (overlapping speakers stack up darker)
  Screen capture    coloured by screen type; hatched grey = nothing captured
  Whiteboard        periods when someone is drawing (offset-corrected)
The right-hand margin gives each row's coverage of the meeting's speech.

Reads outputs/timeline/<meeting>/screen_timeline.json and <source>.linked.json
(from scripts/build_timeline.py). Writes notes/figures/timeline_overview.png.

Usage:
    python scripts/plot_timeline.py
    python scripts/plot_timeline.py --source large-v3-turbo --meetings ES2002a
"""

import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

TYPE_COLOURS = {"slide": "#257de0", "screenshot": "#f47230", "blank": "#3d3d3d"}
SPEECH, WB, GAP = "#5c5c5c", "#00b894", "#d9d9d9"
TEXT, MUTED, GRID = "#1f1f1f", "#6b6b6b", "#ececec"
ROWS = ["Speech", "Screen capture", "Whiteboard drawing"]


def union_seconds(intervals):
    total, cur_s, cur_e = 0.0, None, None
    for s, e in sorted(intervals):
        if cur_e is None or s > cur_e:
            if cur_e is not None:
                total += cur_e - cur_s
            cur_s, cur_e = s, e
        else:
            cur_e = max(cur_e, e)
    return total + ((cur_e - cur_s) if cur_e is not None else 0.0)


def overlap_with(intervals, spans):
    """Seconds of `intervals` (speech) that fall inside any of `spans`."""
    pieces = []
    for s, e in intervals:
        for a, b in spans:
            lo, hi = max(s, a), min(e, b)
            if hi > lo:
                pieces.append((lo, hi))
    return union_seconds(pieces)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--meetings", nargs="+", default=["ES2002a", "ES2002b", "ES2002c", "ES2002d"])
    p.add_argument("--source", default="reference")
    p.add_argument("--timeline", type=Path, default=Path("outputs/timeline"))
    p.add_argument("--out", type=Path, default=Path("notes/figures/timeline_overview.png"))
    args = p.parse_args()

    data = []
    for m in args.meetings:
        tl = args.timeline / m / "screen_timeline.json"
        ln = args.timeline / m / f"{args.source}.linked.json"
        if tl.exists() and ln.exists():
            data.append((m, json.loads(tl.read_text()), json.loads(ln.read_text())))
    if not data:
        raise SystemExit("No timelines found - run scripts/build_timeline.py first.")

    xmax = max(max(s["end"] for s in t["screens"]) for _, t, _ in data) / 60
    plt.rcParams.update({"font.size": 9, "font.family": "DejaVu Sans"})
    fig, axes = plt.subplots(len(data), 1, figsize=(13, 1.55 * len(data) + 1.2), dpi=150,
                             sharex=True, squeeze=False)
    axes = axes[:, 0]

    for ax, (m, tl, ln) in zip(axes, data):
        speech = [(s["start"], s["end"]) for s in ln["segments"]]
        caps = [s for s in tl["screens"] if s["kind"] == "capture"]
        gaps = [s for s in tl["screens"] if s["kind"] == "no_capture"]
        wb = tl["whiteboard_sessions"]
        y = {r: len(ROWS) - 1 - i for i, r in enumerate(ROWS)}
        h = 0.62

        for s, e in speech:
            ax.broken_barh([(s / 60, (e - s) / 60)], (y["Speech"] - h / 2, h),
                           facecolor=SPEECH, alpha=0.35, linewidth=0)
        for g in gaps:
            ax.broken_barh([(g["start"] / 60, (g["end"] - g["start"]) / 60)],
                           (y["Screen capture"] - h / 2, h), facecolor="white",
                           edgecolor=GAP, hatch="////", linewidth=0.6)
        for c in caps:
            ax.broken_barh([(c["start"] / 60, (c["end"] - c["start"]) / 60)],
                           (y["Screen capture"] - h / 2, h),
                           facecolor=TYPE_COLOURS.get(c["type"], MUTED),
                           edgecolor="white", linewidth=1.2)
        for w in wb:
            ax.broken_barh([(w["start"] / 60, max(w["end"] - w["start"], 3) / 60)],
                           (y["Whiteboard drawing"] - h / 2, h), facecolor=WB, linewidth=0)

        # coverage of speech, in the right margin
        total = union_seconds(speech)
        cov = {
            "Speech": f"{total / 60:.1f} min",
            "Screen capture": f"{100 * overlap_with(speech, [(c['start'], c['end']) for c in caps]) / total:.0f}% of speech",
            "Whiteboard drawing": (f"{100 * overlap_with(speech, [(w['start'], w['end']) for w in wb]) / total:.0f}% of speech"
                                   if wb else "no strokes logged"),
        }
        for r in ROWS:
            ax.text(xmax * 1.01, y[r], cov[r], va="center", ha="left", fontsize=8, color=TEXT)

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
    handles = [Patch(facecolor=SPEECH, alpha=0.35, label="Speech (transcript segment)"),
               Patch(facecolor=TYPE_COLOURS["slide"], label="Slide"),
               Patch(facecolor=TYPE_COLOURS["screenshot"], label="Screenshot (app window)"),
               Patch(facecolor=TYPE_COLOURS["blank"], label="Blank screen"),
               Patch(facecolor="white", edgecolor=GAP, hatch="////", label="No capture"),
               Patch(facecolor=WB, label="Whiteboard drawing (-20 s corrected)")]
    fig.legend(handles=handles, loc="upper left", ncol=6, frameon=False, fontsize=8,
               bbox_to_anchor=(0.01, 0.995))
    first = data[0][1]
    fig.text(0.99, 0.995, f"source: {args.source} transcript · slide offset "
             f"{first['slide_offset_s']:+g} s · types: {first['type_source']}",
             ha="right", va="top", fontsize=7, color=MUTED)
    fig.tight_layout(rect=(0, 0, 0.9, 0.95))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(args.out)
    print(f"Saved {args.out}")


if __name__ == "__main__":
    main()
