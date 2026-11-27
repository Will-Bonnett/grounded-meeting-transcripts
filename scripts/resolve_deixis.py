"""Task 3 steps 4-5: resolve each hand-labelled reference and score it.

Ground truth comes from the hand labels:
  true_screen  group ID(s) of the screen meant ("G008", or "G008|G012" if either
               counts), "not found"/"not_captured" if it was on screen but never
               captured, "n/a" if the reference isn't to the screen
  category     whiteboard categories count as "the whiteboard" being the answer

Methods (each gives an answer per label: a screen group, "whiteboard", or abstain):
  baseline        whatever screen capture was showing at that moment
  lag +L s        the screen showing L seconds later (captures run late)
  text match      among screens visible from 10 s before to W s after, pick the one
                  whose OCR text shares most content words with the utterance;
                  if none share any, fall back to the screen at that moment
  router: whiteboard + text match
                  1) whiteboard, if the board has strokes on it and either someone
                     drew in the last 300 s or the utterance mentions drawing/the board
                  2) otherwise text match (W = 30 s)
                  3) abstain if neither gives anything
  next update     the first new capture after the word (captures lag, and a
                  presenter often says "oh, this one" and then moves to it);
                  variant: only if it arrives within 60 s, else the current screen
  router: whiteboard + next update  the whiteboard rule, then next update
                  (60 s, else current), abstaining if there's no screen at all
  window ceiling  not a method: is the right screen visible ANYWHERE in [t, t+W]?
                  The best any screen-picking rule could do with that window.

Correct = the answer matches the label. Abstaining is never "correct", but the
router's abstentions are also reported: an abstention is appropriate when the
label has nothing in the data to point at (physical object, gesture, recording
set-up, or a slide that was never captured).

Thresholds (300 s, W, word lists) were chosen by looking at these same labels,
so the router's numbers are optimistic - flagged in the output.

Outputs:
  outputs/deixis/resolution_summary.json
  outputs/deixis/resolution_per_label.csv   every label x method, plus a failure reason

Usage:
    python scripts/resolve_deixis.py
"""

import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

from labels_io import read_all

STOP = set("""a an the and or but if so to of in on at by for with from up down out over
is are was were be been being am it its it's this that these those there here then than
i you he she we they me him her us them my your our their what which who whom whose
do does did doing have has had having will would shall should can could may might must
not no yes yeah okay ok um uh mm like just really very quite also too some any all one
ones get got go going gonna know think thing things way well right sort kind bit lot
about into onto because as how when where why""".split())
DRAW_WORDS = {"draw", "drew", "drawn", "drawing", "board", "whiteboard", "sketch"}
NOT_CAPTURED = {"not found", "not_found", "not_captured", "not captured", "none", "missing"}
NO_SOURCE = {"Physical Object", "Gesture / Action", "Recording Set-up"}


def words(text: str) -> set[str]:
    toks = re.findall(r"[a-z]{3,}", text.lower())
    return {t[:-1] if t.endswith("s") and len(t) > 4 else t for t in toks if t not in STOP}


def parse_truth(lb: dict, file_to_group: dict) -> tuple[str, set[str]]:
    """-> (kind, groups) with kind in screen / not_captured / whiteboard / none."""
    cat = lb["category"]
    val = lb.get("true_screen", "").strip()
    if cat.startswith("Whiteboard"):
        return "whiteboard", set()
    if val.lower() in NOT_CAPTURED:
        return "not_captured", set()
    if not val or val.lower() == "n/a":
        return "none", set()
    groups = set()
    for v in re.split(r"[|;,]", val):
        v = v.strip()
        groups.add(file_to_group.get(v, v))
    return "screen", groups


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--labels", type=Path, default=Path("labels/deixis"))
    p.add_argument("--timeline", type=Path, default=Path("outputs/timeline"))
    p.add_argument("--groups", type=Path, default=Path("outputs/slides/slide_groups.csv"))
    p.add_argument("--out", type=Path, default=Path("outputs/deixis"))
    args = p.parse_args()

    with open(args.groups, encoding="utf-8") as f:
        file_to_group = {name: g["group_id"] for g in csv.DictReader(f)
                         for name in g["members"].split(";")}
    labels = [lb for lb in read_all(args.labels) if lb["category"].lower() != "excluded"]

    timelines = {}
    for m in sorted({lb["meeting"] for lb in labels}):
        tl = json.loads((args.timeline / m / "screen_timeline.json").read_text())
        caps = [s for s in tl["screens"] if s["kind"] == "capture"]
        timelines[m] = {"caps": caps, "wb": tl["whiteboard_sessions"],
                        "ocr": {s["group_id"]: words(s.get("text", "")) for s in caps}}

    def screen_at(m, t):
        return next((c["group_id"] for c in timelines[m]["caps"]
                     if c["file_start"] <= t < c["file_end"]), None)

    def visible(m, t0, t1):
        return [c["group_id"] for c in timelines[m]["caps"]
                if c["file_start"] < t1 and c["file_end"] > t0]

    def next_update(m, t, cap=None, fallback=False):
        """First capture that starts after t (within `cap` s); else the current one if fallback."""
        n = next((c["group_id"] for c in timelines[m]["caps"]
                  if c["file_start"] > t and (cap is None or c["file_start"] - t <= cap)), None)
        return n or (screen_at(m, t) if fallback else None)

    def text_match(m, t, utt, w):
        cands = list(dict.fromkeys(visible(m, t - 10, t + w)))
        if not cands:
            return None
        u = words(utt)
        scored = sorted(((len(u & timelines[m]["ocr"][g]), -abs(i), g)
                         for i, g in enumerate(cands)), reverse=True)
        best = scored[0]
        return best[2] if best[0] > 0 else screen_at(m, t)

    def on_whiteboard(m, t, utt):
        before = [s for s in timelines[m]["wb"] if s["start"] <= t]
        if not before:
            return False  # nothing has been drawn yet
        since = t - max(s["end"] for s in before)
        return since <= 300 or bool(set(re.findall(r"[a-z]+", utt.lower())) & DRAW_WORDS)

    def router(m, t, utt):
        return "whiteboard" if on_whiteboard(m, t, utt) else text_match(m, t, utt, 30)

    def router_next(m, t, utt):
        return "whiteboard" if on_whiteboard(m, t, utt) else next_update(m, t, 60, fallback=True)

    methods = {"baseline": lambda m, t, u: screen_at(m, t)}
    for lag in (10, 20, 30, 60):
        methods[f"lag +{lag} s"] = (lambda L: lambda m, t, u: screen_at(m, t + L))(lag)
    methods["next update"] = lambda m, t, u: next_update(m, t)
    methods["next update within 60 s, else current"] = lambda m, t, u: next_update(m, t, 60, True)
    for w in (10, 30, 60):
        methods[f"text match W={w} s"] = (lambda W: lambda m, t, u: text_match(m, t, u, W))(w)
    methods["router: whiteboard + text match"] = router
    methods["router: whiteboard + next update (60 s) + abstain"] = router_next

    rows, results = [], defaultdict(lambda: {"correct": 0, "answered": 0, "abstain": 0,
                                             "abstain_appropriate": 0})
    by_cat = defaultdict(lambda: defaultdict(int))
    ceilings = {w: 0 for w in (10, 30, 60)}
    reasons = Counter()
    n = len(labels)
    for lb in labels:
        m, t, utt = lb["meeting"], float(lb["time_s"]), lb["utterance"]
        kind, truth = parse_truth(lb, file_to_group)
        row = {"meeting": m, "time": lb["time_mmss"], "category": lb["category"],
               "trigger": lb["trigger"], "truth": kind if kind != "screen" else "|".join(sorted(truth))}
        for name, fn in methods.items():
            ans = fn(m, t, utt)
            ok = (ans == "whiteboard" and kind == "whiteboard") or (kind == "screen" and ans in truth)
            r = results[name]
            if ans is None:
                r["abstain"] += 1
                r["abstain_appropriate"] += kind in ("none", "not_captured")
            else:
                r["answered"] += 1
            r["correct"] += ok
            by_cat[name][lb["category"]] += ok
            row[name] = f"{ans or 'abstain'}{' ✓' if ok else ''}"
        for w in ceilings:
            ceilings[w] += kind == "screen" and bool(truth & set(visible(m, t, t + w)))

        # why the baseline failed
        at = screen_at(m, t)
        if kind == "screen" and at in truth:
            why = "correct"
        elif lb["category"] in NO_SOURCE:
            why = "no data source (" + lb["category"] + ")"
        elif kind == "whiteboard":
            why = "referent is the whiteboard"
        elif kind == "not_captured":
            why = "slide never captured"
        elif kind == "screen":
            later = [c for c in timelines[m]["caps"] if c["group_id"] in truth and c["file_start"] > t]
            earlier = [c for c in timelines[m]["caps"] if c["group_id"] in truth and c["file_end"] <= t]
            if later:
                why = f"capture late (right screen appears {later[0]['file_start'] - t:.0f} s later)"
            elif earlier:
                why = "wrong screen (right one shown earlier)"
            else:
                why = "wrong screen"
        else:
            why = "other"
        row["baseline_failure_reason"] = why
        reasons[re.sub(r" \(.*", "", why) if why.startswith("capture late") else why] += 1
        rows.append(row)

    cats = Counter(lb["category"] for lb in labels)
    summary = {
        "labels": n, "categories": dict(cats),
        "truth_kinds": dict(Counter(parse_truth(lb, file_to_group)[0] for lb in labels)),
        "methods": {k: {**v, "accuracy": round(v["correct"] / n, 3),
                        "precision_when_answering": round(v["correct"] / v["answered"], 3) if v["answered"] else None}
                    for k, v in results.items()},
        "per_category_correct": {k: dict(v) for k, v in by_cat.items()},
        "window_ceiling_screen_labels": {f"W={w} s": c for w, c in ceilings.items()},
        "baseline_failure_reasons": dict(reasons.most_common()),
        "caveat": "router thresholds and word lists were chosen on these same labels",
    }
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "resolution_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False))
    with open(args.out / "resolution_per_label.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    n_screen = summary["truth_kinds"].get("screen", 0)
    print(f"{n} labels: " + ", ".join(f"{k} {v}" for k, v in summary["truth_kinds"].items()))
    print(f"\n{'method':<50}{'correct':>8}{'acc':>7}{'answered':>10}{'prec':>7}{'abstain(ok)':>13}")
    for k, v in summary["methods"].items():
        prec = f"{100 * v['precision_when_answering']:.0f}%" if v["precision_when_answering"] is not None else "-"
        print(f"{k:<50}{v['correct']:>8}{100 * v['accuracy']:>6.0f}%{v['answered']:>10}{prec:>7}"
              f"{v['abstain']:>7} ({v['abstain_appropriate']})")
    print(f"\nWindow ceiling (right screen visible somewhere in [t, t+W]), of {n_screen} screen labels: "
          + ", ".join(f"{k}: {v}" for k, v in summary["window_ceiling_screen_labels"].items()))
    print("\nWhy the baseline fails:")
    for k, v in reasons.most_common():
        print(f"  {v:>3}  {k}")
    print(f"\nnote: {summary['caveat']}")
    print(f"-> {args.out / 'resolution_summary.json'}, resolution_per_label.csv")


if __name__ == "__main__":
    main()
