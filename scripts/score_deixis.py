"""Score the brute-force vague-word baseline against the hand labels (Task 3).

The baseline flags every transcript word in config/vague_terms.json
("vague" field on each word in outputs/timeline/<m>/<source>.linked.json,
written by scripts/build_timeline.py). Scored only inside the watched
stretches (labels/deixis/watched_spans.json).

Matching a label to transcript words: the label's trigger (e.g. "that one's
perg") is looked up in its segment; if it isn't there (e.g. the page filled in
an overlapping segment) the nearest segment within 60 s containing it is used.

Measures:
  word precision   flagged words that are part of a labelled trigger / all flagged words
  label recall     labels whose trigger contains at least one flagged word / all labels
  segment precision  flagged segments that contain a labelled reference / flagged segments
plus precision per vague word and recall per category. Labels in category
"Excluded" are not counted as references.

Outputs: outputs/deixis/bruteforce_<source>.json

Usage:
    python scripts/score_deixis.py
"""

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path

from labels_io import read_all

CONTRACTION = re.compile(r"'(s|ll|d|re|ve|m)$")


def key(word: str) -> str:
    w = re.sub(r"[^\w']", "", word.lower()).strip("'")
    return CONTRACTION.sub("", w)


def in_spans(t: float, spans) -> bool:
    return any(a <= t and (b is None or t <= b) for a, b in spans)


def find_trigger(words: list[dict], trig: list[str]) -> list[int] | None:
    """Positions of the trigger's words in a segment, or None if not found."""
    keys = [key(w["word"]) for w in words]
    n = len(trig)
    for i in range(len(keys) - n + 1):
        if keys[i:i + n] == trig:
            return list(range(i, i + n))
    # trigger typed slightly differently: accept if most of its words appear in order
    pos, j = [], 0
    for i, k in enumerate(keys):
        if j < n and k == trig[j]:
            pos.append(i)
            j += 1
    return pos if n and len(pos) >= max(1, round(0.6 * n)) else None


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--labels", type=Path, default=Path("labels/deixis"))
    p.add_argument("--timeline", type=Path, default=Path("outputs/timeline"))
    p.add_argument("--source", default="reference")
    p.add_argument("--out", type=Path, default=Path("outputs/deixis"))
    args = p.parse_args()

    spans = json.loads((args.labels / "watched_spans.json").read_text())["spans"]
    labels = read_all(args.labels)

    flagged_total, tp_words = 0, 0
    per_term = defaultdict(lambda: {"flagged": 0, "in_reference": 0})
    per_cat = defaultdict(lambda: {"labels": 0, "detected": 0})
    per_meeting = {}
    misses, notes, flags_out, label_marks = [], [], [], []
    seg_flagged = seg_flagged_hit = 0

    for m, sp in spans.items():
        lp = args.timeline / m / f"{args.source}.linked.json"
        if not lp.exists():
            print(f"{m}: no {lp}, skipping")
            continue
        segs = json.loads(lp.read_text())["segments"]
        by_id = {s["segment_id"]: s for s in segs}
        hit_pos = defaultdict(set)      # segment_id -> word positions inside labelled triggers
        labelled_segs = set()
        m_labels = [lb for lb in labels if lb["meeting"] == m]

        for lb in m_labels:
            cat = lb["category"].strip() or "uncategorised"
            if cat.lower() == "excluded":
                continue
            trig = [key(w) for w in lb["trigger"].split() if key(w)]
            seg = by_id.get(lb["segment_id"])
            pos = find_trigger(seg["words"], trig) if seg else None
            if pos is None:  # look nearby
                t = float(lb["time_s"])
                near = sorted((s for s in segs if abs(s["start"] - t) < 60),
                              key=lambda s: abs(s["start"] - t))
                for s in near:
                    pos = find_trigger(s["words"], trig)
                    if pos is not None:
                        notes.append(f"{m} {lb['time_mmss']} '{lb['trigger']}': found in "
                                     f"{s['segment_id']} instead of {lb['segment_id']}")
                        seg = s
                        break
            per_cat[cat]["labels"] += 1
            if pos is None:
                misses.append({"meeting": m, "time": lb["time_mmss"], "trigger": lb["trigger"],
                               "category": cat, "reason": "trigger not found in transcript"})
                label_marks.append({"meeting": m, "time": float(lb["time_s"]),
                                    "category": cat, "detected": False})
                continue
            labelled_segs.add(seg["segment_id"])
            hit_pos[seg["segment_id"]].update(pos)
            found = any(seg["words"][i]["vague"] for i in pos)
            label_marks.append({"meeting": m, "time": float(lb["time_s"]),
                                "category": cat, "detected": found})
            if found:
                per_cat[cat]["detected"] += 1
            else:
                misses.append({"meeting": m, "time": lb["time_mmss"], "trigger": lb["trigger"],
                               "category": cat, "reason": "no flagged word in trigger"})

        m_flag = m_tp = 0
        for s in segs:
            if not in_spans(s["start"], sp):
                continue
            flags = [i for i, w in enumerate(s["words"]) if w["vague"]]
            if flags:
                seg_flagged += 1
                seg_flagged_hit += s["segment_id"] in labelled_segs
            for i in flags:
                term = key(s["words"][i]["word"])
                per_term[term]["flagged"] += 1
                m_flag += 1
                hit = i in hit_pos[s["segment_id"]]
                flags_out.append({"meeting": m, "time": s["words"][i]["start"] or s["start"],
                                  "word": term, "hit": hit})
                if hit:
                    per_term[term]["in_reference"] += 1
                    m_tp += 1
        flagged_total += m_flag
        tp_words += m_tp
        per_meeting[m] = {"flagged_words": m_flag, "in_reference": m_tp,
                          "precision": round(m_tp / m_flag, 4) if m_flag else None}

    n_labels = sum(c["labels"] for c in per_cat.values())
    n_det = sum(c["detected"] for c in per_cat.values())
    result = {
        "source": args.source, "vague_terms": sorted(per_term),
        "watched_spans": spans,
        "flagged_words": flagged_total, "flagged_words_in_a_reference": tp_words,
        "word_precision": round(tp_words / flagged_total, 4) if flagged_total else None,
        "labels": n_labels, "labels_detected": n_det,
        "label_recall": round(n_det / n_labels, 4) if n_labels else None,
        "flagged_segments": seg_flagged, "flagged_segments_with_a_reference": seg_flagged_hit,
        "segment_precision": round(seg_flagged_hit / seg_flagged, 4) if seg_flagged else None,
        "per_meeting": per_meeting,
        "per_term": {k: {**v, "precision": round(v["in_reference"] / v["flagged"], 4)}
                     for k, v in sorted(per_term.items(), key=lambda kv: -kv[1]["flagged"])},
        "per_category": {k: {**v, "recall": round(v["detected"] / v["labels"], 3)}
                         for k, v in sorted(per_cat.items())},
        "misses": misses, "matching_notes": notes,
        "flags": flags_out, "labels_on_timeline": label_marks,
    }
    args.out.mkdir(parents=True, exist_ok=True)
    out = args.out / f"bruteforce_{args.source}.json"
    out.write_text(json.dumps(result, indent=2))

    print(f"Brute-force baseline ({args.source} transcript, watched stretches only)\n")
    print(f"  flagged words      {flagged_total}")
    print(f"  ...in a reference  {tp_words}   -> word precision {100 * result['word_precision']:.1f}%")
    print(f"  flagged segments   {seg_flagged}, with a reference {seg_flagged_hit} "
          f"-> segment precision {100 * result['segment_precision']:.1f}%")
    print(f"  labels detected    {n_det} / {n_labels} -> recall {100 * result['label_recall']:.0f}%\n")
    print(f"  {'word':<8}{'flagged':>9}{'in ref':>8}{'precision':>11}")
    for k, v in result["per_term"].items():
        print(f"  {k:<8}{v['flagged']:>9}{v['in_reference']:>8}{100 * v['precision']:>10.1f}%")
    print(f"\n  {'category':<32}{'labels':>7}{'found':>7}")
    for k, v in result["per_category"].items():
        print(f"  {k:<32}{v['labels']:>7}{v['detected']:>7}")
    if misses:
        print("\n  Missed:")
        for x in misses:
            print(f"    {x['meeting']} {x['time']:>6}  {x['trigger']!r:<45} {x['category']} ({x['reason']})")
    for n in notes:
        print(f"  note: {n}")
    print(f"\n-> {out}")


if __name__ == "__main__":
    main()
