"""Compare a WhisperX transcript against the merged AMI reference.

Method
------
1. Blocks (time decides WHAT is compared).
   Walk the reference utterances and the ASR segments together in start-time
   order. A block stays open while the next segment on EITHER side starts
   before the block's current end; it closes when both sides' next segments
   start after it. So one long ASR sentence and the three AMI utterances it
   covers land in the same block, and a segment with no counterpart becomes a
   block on its own.
2. Alignment (text decides HOW words line up inside a block).
   Standard edit-distance alignment on normalised words -> MATCH / SUB / DEL / ADD.
   Words are not paired by timestamp, because the aligner stretches neighbouring
   words over anything it skipped (e.g. a dropped "um").
3. Automatic tags. Each error gets a type (ADD / DEL / SUB, plus NUM if a number
   is involved) and, where a fixed rule applies, an automatic C0 with a reason:
     filler            um / uh / mm-hmm ... added or dropped
     outside_reference ASR words before the reference starts or after it ends
     truncated         reference word was cut off mid-word (AMI trunc="true")
     spelling          British vs US spelling (colour / color, -ise / -ize ...)
   Everything else is left ungraded for hand grading.
   Speaker: each model label (SPEAKER_00 ...) is mapped to the reference speaker
   it shares the most aligned words with (one-to-one, best total). Any aligned
   word (MATCH or SUB) whose mapped speaker differs from the reference speaker
   is a SPK error. Counted separately from WER - it doesn't change the word count.
   Number FORMAT differences ("25" vs "twenty five") are not errors at all after
   normalisation; they are logged as NUM_FORMAT matches so they can be counted.

Normalisation (applied identically to both sides, before alignment)
  lower case; punctuation removed; AMI acronyms "T_V_" -> "tv"; hyphenated
  words split ("kick-off" -> "kick off"); "ok" -> "okay"; digits written out
  ("25" -> "twenty five", "50%" -> "fifty percent", "mp3" -> "mp three").

Outputs, in outputs/comparison/<model>/:
  <m>.comparison.json  every block with its texts and aligned word list
  <m>.errors.csv       one row per error, with +-5 words of context, for grading
  <m>.summary.json     counts and WER figures

Usage:
    python scripts/compare.py --model small --meetings ES2002a
"""

import argparse
import csv
import json
import re
from pathlib import Path

FILLERS = {"um", "uh", "er", "erm", "mm", "mmm", "hmm", "hm", "mhm", "huh", "ah", "eh"}

# ----------------------------------------------------------------- numbers --
ONES = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine",
        "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen",
        "seventeen", "eighteen", "nineteen"]
TENS = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
ORDINAL = {"one": "first", "two": "second", "three": "third", "five": "fifth",
           "eight": "eighth", "nine": "ninth", "twelve": "twelfth"}
CURRENCY = {"€": "euros", "£": "pounds", "$": "dollars"}


def int_words(n: int) -> list[str]:
    if n < 20:
        return [ONES[n]]
    if n < 100:
        return [TENS[n // 10]] + ([ONES[n % 10]] if n % 10 else [])
    if 1010 <= n <= 1999 and n % 100:          # "1250" is said "twelve fifty"
        return int_words(n // 100) + int_words(n % 100)
    if n < 1000:
        rest = n % 100
        return [ONES[n // 100], "hundred"] + (["and"] + int_words(rest) if rest else [])
    if n < 1_000_000:
        rest = n % 1000
        tail = []
        if rest:
            tail = (["and"] if rest < 100 else []) + int_words(rest)
        return int_words(n // 1000) + ["thousand"] + tail
    return list(str(n))  # not expected in these meetings


def number_words(tok: str) -> list[str] | None:
    """Spell out a token containing digits, or None if it has none."""
    if not re.search(r"\d", tok):
        return None
    cur = next((CURRENCY[c] for c in CURRENCY if c in tok), None)
    pct = tok.endswith("%")
    core = re.sub(r"[€£$%,]", "", tok)
    m = re.fullmatch(r"(\d+)(st|nd|rd|th)", core)
    if m:
        w = int_words(int(m.group(1)))
        last = w[-1]
        w[-1] = ORDINAL.get(last, last[:-1] + "ieth" if last.endswith("y") else last + "th")
        return w
    m = re.fullmatch(r"(\d+)\.(\d+)", core)
    if m:
        out = int_words(int(m.group(1))) + ["point"] + [ONES[int(d)] for d in m.group(2)]
    elif core.isdigit():
        out = int_words(int(core))
    else:  # letters and digits mixed, e.g. "mp3"
        out = []
        for part in re.findall(r"\d+|[a-z]+", core):
            out += int_words(int(part)) if part.isdigit() else [part]
    if pct:
        out.append("percent")
    if cur:
        out.append(cur)
    return out


# ------------------------------------------------------------ normalising --
def normalise(raw: str) -> list[tuple[str, bool]]:
    """Raw token -> list of (normalised word, came_from_digits)."""
    t = raw.lower().strip()
    if re.fullmatch(r"([a-z]_)+('?s)?", t):        # AMI acronym: t_v_ / t_v_'s
        t = t.replace("_", "")
    out = []
    for part in t.split("-"):
        part = re.sub(r"[^\w'€£$%.,]", "", part)
        part = part.strip(".,'")
        if not part:
            continue
        nums = number_words(part)
        if nums:
            out += [(w, True) for w in nums]
            continue
        part = re.sub(r"[^\w']", "", part)
        if part == "ok":
            part = "okay"
        if part:
            out.append((part, False))
    return out


def uk(word: str) -> str:
    """Map a word to a spelling-neutral key for the British/US rule."""
    w = re.sub(r"iz(e|ed|es|ing|ation|ations)$", r"is\1", word)
    w = re.sub(r"our(s|ed|ing|ful|ite|ites)?$", r"or\1", w)
    w = re.sub(r"tre(s)?$", r"ter\1", w)
    return w.replace("grey", "gray")


# ----------------------------------------------------------------- loading --
def read_csv(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_side(words_csv: Path, segs_csv: Path, side: str):
    segs = read_csv(segs_csv)
    for s in segs:
        s["start"], s["end"], s["side"] = float(s["start"]), float(s["end"]), side
    by_seg = {s["segment_id"]: [] for s in segs}
    for w in read_csv(words_csv):
        toks = normalise(w["word"])
        for i, (tok, from_digits) in enumerate(toks):
            by_seg[w["segment_id"]].append({
                "norm": tok, "raw": w["word"], "digits": from_digits,
                "start": float(w["start"]) if w["start"] else None,
                "speaker": w["speaker"],
                "trunc": w.get("trunc") == "True",
                "part": i,  # >0 when one raw token expanded to several words
            })
    return segs, by_seg


# ------------------------------------------------------------------ blocks --
def make_blocks(ref_segs: list[dict], hyp_segs: list[dict]) -> list[list[dict]]:
    allsegs = sorted(ref_segs + hyp_segs, key=lambda s: (s["start"], s["end"]))
    blocks, cur, cur_end = [], [], None
    for s in allsegs:
        if cur and s["start"] < cur_end:
            cur.append(s)
            cur_end = max(cur_end, s["end"])
        else:
            if cur:
                blocks.append(cur)
            cur, cur_end = [s], s["end"]
    if cur:
        blocks.append(cur)
    return blocks


# --------------------------------------------------------------- alignment --
def align(ref: list[str], hyp: list[str]) -> list[tuple[str, int | None, int | None]]:
    """Levenshtein alignment -> list of (op, ref_index, hyp_index)."""
    n, m = len(ref), len(hyp)
    d = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        d[i][0] = i
    for j in range(1, m + 1):
        d[0][j] = j
    for i in range(1, n + 1):
        ri, row, prev = ref[i - 1], d[i], d[i - 1]
        for j in range(1, m + 1):
            row[j] = min(prev[j - 1] + (ri != hyp[j - 1]), prev[j] + 1, row[j - 1] + 1)
    ops, i, j = [], n, m
    while i or j:
        if i and j and d[i][j] == d[i - 1][j - 1] + (ref[i - 1] != hyp[j - 1]):
            ops.append(("MATCH" if ref[i - 1] == hyp[j - 1] else "SUB", i - 1, j - 1))
            i, j = i - 1, j - 1
        elif i and d[i][j] == d[i - 1][j] + 1:
            ops.append(("DEL", i - 1, None))
            i -= 1
        else:
            ops.append(("ADD", None, j - 1))
            j -= 1
    return ops[::-1]


def auto_grade(op: str, r: dict | None, h: dict | None, outside: bool) -> str | None:
    """Reason for an automatic C0, or None if it needs a human."""
    if outside:
        return "outside_reference"
    words = [x["norm"] for x in (r, h) if x]
    if op in ("ADD", "DEL") and words[0] in FILLERS:
        return "filler"
    if op == "SUB" and all(w in FILLERS for w in words):
        return "filler"
    if r and r["trunc"]:
        return "truncated"
    if op == "SUB" and uk(r["norm"]) == uk(h["norm"]):
        return "spelling"
    return None


# ---------------------------------------------------------------- speakers --
def map_speakers(pairs: list[tuple[str, str]]) -> dict[str, str]:
    """Model label -> reference speaker, one-to-one, maximising shared words.

    pairs: (ref_speaker, model_speaker) for every aligned word (MATCH or SUB).
    One-to-one so that two model labels can't both claim the same person and
    hide a split. Labels left over (model found more speakers than exist)
    stay unmapped, so all their words count as SPK errors.
    """
    from collections import Counter
    from itertools import permutations
    counts = Counter(pairs)
    refs = sorted({r for r, _ in pairs})
    hyps = sorted({h for _, h in pairs})
    # Pad the shorter list with None so every pairing is a full permutation.
    # Only a handful of speakers, so trying every pairing is instant.
    n = max(len(refs), len(hyps))
    refs_p = refs + [None] * (n - len(refs))
    hyps_p = hyps + [None] * (n - len(hyps))
    best, best_score = {}, -1
    for perm in permutations(refs_p):
        score = sum(counts[(r, h)] for h, r in zip(hyps_p, perm))
        if score > best_score:
            best_score = score
            best = {h: r for h, r in zip(hyps_p, perm) if h is not None and r is not None}
    return best


def context(ops: list[dict], k: int, width: int = 5) -> tuple[str, str]:
    """+-width aligned positions around ops[k], error bracketed, '-' for a gap."""
    lo, hi = max(0, k - width), min(len(ops), k + width + 1)
    ref, mod = [], []
    for i in range(lo, hi):
        r = ops[i]["ref"] or "-"
        m = ops[i]["hyp"] or "-"
        if i == k:
            r, m = f"[{r}]", f"[{m}]"
        if ops[i]["ref"] or i == k:
            ref.append(r)
        if ops[i]["hyp"] or i == k:
            mod.append(m)
    return " ".join(ref), " ".join(mod)


# -------------------------------------------------------------------- main --
def compare(meeting: str, ref_dir: Path, hyp_dir: Path, out_dir: Path) -> dict:
    ref_segs, ref_words = load_side(ref_dir / f"{meeting}.words.csv",
                                    ref_dir / f"{meeting}.segments.csv", "ref")
    hyp_segs, hyp_words = load_side(hyp_dir / f"{meeting}.words.csv",
                                    hyp_dir / f"{meeting}.segments.csv", "hyp")
    ref_start = min(s["start"] for s in ref_segs)
    ref_end = max(s["end"] for s in ref_segs)

    blocks_out, errors = [], []
    counts = {"ref_words": 0, "hyp_words": 0, "MATCH": 0, "SUB": 0, "DEL": 0, "ADD": 0,
              "NUM_FORMAT": 0, "outside_reference_words": 0}
    auto = {}

    for b_i, block in enumerate(make_blocks(ref_segs, hyp_segs)):
        b_start = min(s["start"] for s in block)
        b_end = max(s["end"] for s in block)
        rs = [s for s in block if s["side"] == "ref"]
        hs = [s for s in block if s["side"] == "hyp"]
        r = [w for s in rs for w in ref_words[s["segment_id"]]]
        h = [w for s in hs for w in hyp_words[s["segment_id"]]]
        outside = not rs and (b_end <= ref_start or b_start >= ref_end)

        ops = align([w["norm"] for w in r], [w["norm"] for w in h])
        b_ops = []
        for op, ri, hi in ops:
            rw = r[ri] if ri is not None else None
            hw = h[hi] if hi is not None else None
            num = bool((rw and rw["digits"]) or (hw and hw["digits"]))
            entry = {"op": op,
                     "ref": rw["norm"] if rw else None, "hyp": hw["norm"] if hw else None,
                     "ref_raw": rw["raw"] if rw else None, "hyp_raw": hw["raw"] if hw else None,
                     "time": (rw or hw)["start"],
                     "ref_speaker": rw["speaker"] if rw else None,
                     "hyp_speaker": hw["speaker"] if hw else None}
            if op == "MATCH":
                counts["MATCH"] += 1
                if num:
                    entry["op"] = "NUM_FORMAT"
                    counts["NUM_FORMAT"] += 1
            else:
                if outside:
                    counts["outside_reference_words"] += 1
                else:
                    counts[op] += 1
                reason = auto_grade(op, rw, hw, outside)
                entry["type"] = op + ("+NUM" if num else "")
                entry["auto_grade"] = "C0" if reason else None
                entry["auto_reason"] = reason
                auto[reason or "ungraded"] = auto.get(reason or "ungraded", 0) + 1
            b_ops.append(entry)

        if not outside:
            counts["ref_words"] += len(r)
            counts["hyp_words"] += len(h)
        blocks_out.append({
            "block": b_i, "start": round(b_start, 3), "end": round(b_end, 3),
            "outside_reference": outside,
            "ref_segments": [s["segment_id"] for s in rs],
            "hyp_segments": [s["segment_id"] for s in hs],
            "ref_text": " ".join(w["norm"] for w in r),
            "hyp_text": " ".join(w["norm"] for w in h),
            "ops": b_ops,
        })

    # ---- speakers: map model labels to reference people, then check each word
    paired = ("MATCH", "NUM_FORMAT", "SUB")
    pairs = [(e["ref_speaker"], e["hyp_speaker"])
             for b in blocks_out if not b["outside_reference"]
             for e in b["ops"] if e["op"] in paired]
    mapping = map_speakers(pairs)
    spk_errors = 0
    for b in blocks_out:
        for k, e in enumerate(b["ops"]):
            if e["op"] in paired and not b["outside_reference"]:
                e["mapped_speaker"] = mapping.get(e["hyp_speaker"])
                e["speaker_ok"] = e["mapped_speaker"] == e["ref_speaker"]
                spk_errors += not e["speaker_ok"]
            word_error = "type" in e
            spk_error = e.get("speaker_ok") is False
            if not (word_error or spk_error):
                continue
            ref_ctx, mod_ctx = context(b["ops"], k)
            errors.append({
                "block": b["block"], **e,
                "type": e.get("type", "SPK"),
                "speaker_ok": e.get("speaker_ok", ""),
                "auto_grade": e.get("auto_grade"), "auto_reason": e.get("auto_reason"),
                "ref_context": ref_ctx, "model_context": mod_ctx,
            })

    n = counts["ref_words"]
    errs = counts["SUB"] + counts["DEL"] + counts["ADD"]
    in_ref_auto = sum(v for k, v in auto.items() if k not in ("ungraded", "outside_reference"))
    summary = {
        "meeting": meeting, "model": hyp_dir.name,
        "reference_span_s": [round(ref_start, 2), round(ref_end, 2)],
        "blocks": len(blocks_out),
        **counts,
        "errors": errs,
        "WER": round(errs / n, 4),
        "WER_excluding_auto_C0": round((errs - in_ref_auto) / n, 4),
        "auto_grade_counts": auto,
        "speaker_mapping": mapping,
        "aligned_words": len(pairs),
        "speaker_errors": spk_errors,
        "speaker_error_rate": round(spk_errors / len(pairs), 4) if pairs else None,
    }

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{meeting}.comparison.json").write_text(
        json.dumps({"summary": summary, "blocks": blocks_out}, indent=1))
    (out_dir / f"{meeting}.summary.json").write_text(json.dumps(summary, indent=2))
    fields = ["block", "time", "type", "op", "ref", "hyp", "ref_raw", "hyp_raw",
              "ref_context", "model_context",
              "ref_speaker", "hyp_speaker", "mapped_speaker", "speaker_ok",
              "auto_grade", "auto_reason", "grade", "notes"]
    with open(out_dir / f"{meeting}.errors.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for e in errors:
            w.writerow({**e, "time": f"{e['time']:.2f}" if e["time"] is not None else "",
                        "grade": e["auto_grade"] or "", "notes": ""})
    return summary


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--model", default="large-v3-turbo", help="subfolder of outputs/transcripts")
    p.add_argument("--meetings", nargs="+", default=["ES2002a"])
    p.add_argument("--ref-dir", type=Path, default=Path("data/reference"))
    p.add_argument("--hyp-root", type=Path, default=Path("outputs/transcripts"))
    p.add_argument("--out-root", type=Path, default=Path("outputs/comparison"))
    args = p.parse_args()
    for m in args.meetings:
        s = compare(m, args.ref_dir, args.hyp_root / args.model, args.out_root / args.model)
        print(f"\n{m} ({args.model})")
        print(f"  reference words {s['ref_words']}, ASR words {s['hyp_words']} "
              f"(+{s['outside_reference_words']} outside reference span "
              f"{s['reference_span_s'][0]}-{s['reference_span_s'][1]}s), {s['blocks']} blocks")
        print(f"  SUB {s['SUB']}  DEL {s['DEL']}  ADD {s['ADD']}  "
              f"(number-format matches {s['NUM_FORMAT']})")
        print(f"  WER {100 * s['WER']:.1f}%   excluding auto-C0 {100 * s['WER_excluding_auto_C0']:.1f}%")
        print(f"  auto grades: {s['auto_grade_counts']}")
        print(f"  speakers: {s['speaker_mapping']}")
        print(f"  wrong speaker on {s['speaker_errors']} of {s['aligned_words']} aligned words "
              f"({100 * (s['speaker_error_rate'] or 0):.1f}%)")


if __name__ == "__main__":
    main()
