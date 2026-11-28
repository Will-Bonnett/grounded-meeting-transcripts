"""Diarisation error rate (DER) of the WhisperX/pyannote speaker turns.

Compares outputs/transcripts/<model>/<m>.rttm with the reference turns in
data/reference/<m>.rttm (from scripts/build_reference.py), on 10 ms frames:

  DER = (missed speech + false alarm + speaker confusion) / reference speech time

  missed       reference speech where the system has fewer speakers than the reference
  false alarm  system speech where the reference has fewer speakers
  confusion    speech attributed to the wrong person (after the best one-to-one
               mapping of system labels to reference speakers)

Overlapping speech is counted (a frame with two reference speakers counts twice).
Scored only inside the reference's span (first to last reference word), because
the AMI transcript leaves speech at the start/end untranscribed. Reported with no
collar and with the common 0.25 s collar (frames within 0.25 s of a reference
turn boundary ignored).

Usage:
    python scripts/score_der.py --model large-v3-turbo
"""

import argparse
import json
from itertools import permutations
from pathlib import Path

import numpy as np

STEP = 0.01


def read_rttm(path: Path) -> dict[str, list[tuple[float, float]]]:
    turns = {}
    for line in path.read_text().splitlines():
        f = line.split()
        if len(f) >= 8 and f[0] == "SPEAKER":
            s, d = float(f[3]), float(f[4])
            turns.setdefault(f[7], []).append((s, s + d))
    return turns


def frames(turns, n) -> dict[str, np.ndarray]:
    out = {}
    for spk, ts in turns.items():
        a = np.zeros(n, bool)
        for s, e in ts:
            a[int(round(s / STEP)):int(round(e / STEP))] = True
        out[spk] = a
    return out


def der(ref, hyp, span, collar=0.0) -> dict:
    end = max(max(e for ts in ref.values() for _, e in ts),
              max(e for ts in hyp.values() for _, e in ts))
    n = int(end / STEP) + 2
    R, H = frames(ref, n), frames(hyp, n)
    mask = np.zeros(n, bool)
    mask[int(span[0] / STEP):int(span[1] / STEP)] = True
    if collar:
        for ts in ref.values():
            for s, e in ts:
                for b in (s, e):
                    mask[max(0, int((b - collar) / STEP)):int((b + collar) / STEP)] = False
    rs, hs = sorted(R), sorted(H)
    nref = sum(R[s] for s in rs).astype(int)
    nhyp = sum(H[h] for h in hs).astype(int)
    # best one-to-one mapping (few speakers, so try them all)
    k = max(len(rs), len(hs))
    rp, hp = rs + [None] * (k - len(rs)), hs + [None] * (k - len(hs))
    ov = {(r, h): int((R[r] & H[h] & mask).sum()) for r in rs for h in hs}
    best, mapping = -1, {}
    for perm in permutations(rp):
        score = sum(ov.get((r, h), 0) for h, r in zip(hp, perm) if r and h)
        if score > best:
            best, mapping = score, {h: r for h, r in zip(hp, perm) if r and h}
    correct = sum(R[r] & H[h] for h, r in mapping.items()).astype(int) if mapping else np.zeros(n, int)
    total = int(nref[mask].sum())
    missed = int(np.maximum(nref - nhyp, 0)[mask].sum())
    fa = int(np.maximum(nhyp - nref, 0)[mask].sum())
    conf = int((np.minimum(nref, nhyp) - correct)[mask].sum())
    return {"DER": round((missed + fa + conf) / total, 4),
            "missed": round(missed / total, 4), "false_alarm": round(fa / total, 4),
            "confusion": round(conf / total, 4),
            "reference_speech_s": round(total * STEP, 1),
            "overlap_share": round(float((nref[mask] > 1).sum() / max((nref[mask] > 0).sum(), 1)), 4),
            "speakers_ref": len(rs), "speakers_hyp": len(hs),
            "mapping": mapping}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--model", default="large-v3-turbo")
    p.add_argument("--meetings", nargs="+", default=["ES2002a", "ES2002b", "ES2002c", "ES2002d"])
    p.add_argument("--reference", type=Path, default=Path("data/reference"))
    p.add_argument("--transcripts", type=Path, default=Path("outputs/transcripts"))
    p.add_argument("--out", type=Path, default=Path("outputs/diarisation"))
    args = p.parse_args()

    results = {}
    print(f"{'meeting':<9}{'DER':>7}{'collar .25':>11}{'missed':>8}{'FA':>7}{'confus.':>9}"
          f"{'overlap':>9}  speakers")
    for m in args.meetings:
        rp, hp = args.reference / f"{m}.rttm", args.transcripts / args.model / f"{m}.rttm"
        if not (rp.exists() and hp.exists()):
            print(f"{m}: missing {rp if not rp.exists() else hp}")
            continue
        ref, hyp = read_rttm(rp), read_rttm(hp)
        span = (min(s for ts in ref.values() for s, _ in ts), max(e for ts in ref.values() for _, e in ts))
        r0, r25 = der(ref, hyp, span), der(ref, hyp, span, 0.25)
        results[m] = {"no_collar": r0, "collar_0.25": r25, "scored_span_s": [round(span[0], 1), round(span[1], 1)]}
        print(f"{m:<9}{100 * r0['DER']:>6.1f}%{100 * r25['DER']:>10.1f}%{100 * r0['missed']:>7.1f}%"
              f"{100 * r0['false_alarm']:>6.1f}%{100 * r0['confusion']:>8.1f}%{100 * r0['overlap_share']:>8.1f}%"
              f"  {r0['speakers_hyp']} found / {r0['speakers_ref']} true")
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / f"der_{args.model}.json").write_text(json.dumps(results, indent=2))
    print(f"-> {args.out / f'der_{args.model}.json'}")


if __name__ == "__main__":
    main()
