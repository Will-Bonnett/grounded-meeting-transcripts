"""Score OCR output against the hand-typed ground truth.

For every image in labels/ocr/sample.csv whose truth file is not empty, and
every engine in outputs/slides/ocr/<engine>/, compute:

  CER        character error rate: edit distance between the two texts
             (lines joined with spaces) / number of truth characters
  WER        word error rate on the same texts, split into words
  recall     share of truth words found by the OCR, ignoring order
             (fair to engines that read a cluttered screen in a different order)
  precision  share of OCR words that are in the truth (low = lots of junk,
             e.g. menu bars read on a screenshot)

Normalisation (both sides): lower case; curly quotes/dashes made plain;
bullet glyphs at the start of a line removed (Tesseract often reads "•" as
"e" or "o", and the typed truth has no bullets); whitespace collapsed.
For WER/recall, punctuation-only tokens are dropped.

Totals are pooled (sum of errors / sum of truth length), so long slides count
for more than short ones; per-image numbers are in the CSV.

Outputs:
  outputs/slides/ocr_scores.csv    per image x engine
  outputs/slides/ocr_summary.json  pooled totals per engine, overall and by type

Usage:
    python scripts/score_ocr.py
"""

import argparse
import csv
import json
import re
from collections import Counter
from pathlib import Path

QUOTES = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"',
                        "–": "-", "—": "-", "•": " ", "·": " "})
BULLET = re.compile(r"^\s*(?:[-*»o«e>]|•)\s+", re.IGNORECASE)


def normalise(text: str) -> str:
    lines = [BULLET.sub("", ln.translate(QUOTES)) for ln in text.splitlines()]
    return re.sub(r"\s+", " ", " ".join(lines)).strip().lower()


def words(text: str) -> list[str]:
    toks = [t.strip(".,;:!?()[]\"'") for t in text.split()]
    return [t for t in toks if re.search(r"\w", t)]


def edit_distance(a, b) -> int:
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j - 1] + (x != y), prev[j] + 1, cur[j - 1] + 1))
        prev = cur
    return prev[-1]


def score(truth: str, hyp: str) -> dict:
    t, h = normalise(truth), normalise(hyp)
    tw, hw = words(t), words(h)
    common = sum((Counter(tw) & Counter(hw)).values())
    return {
        "truth_chars": len(t), "char_edits": edit_distance(t, h),
        "truth_words": len(tw), "ocr_words": len(hw),
        "word_edits": edit_distance(tw, hw), "words_found": common,
    }


def rates(s: dict) -> dict:
    return {
        "CER": round(s["char_edits"] / s["truth_chars"], 3) if s["truth_chars"] else None,
        "WER": round(s["word_edits"] / s["truth_words"], 3) if s["truth_words"] else None,
        "recall": round(s["words_found"] / s["truth_words"], 3) if s["truth_words"] else None,
        "precision": round(s["words_found"] / s["ocr_words"], 3) if s["ocr_words"] else None,
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--sample", type=Path, default=Path("labels/ocr/sample.csv"))
    p.add_argument("--ocr", type=Path, default=Path("outputs/slides/ocr"))
    p.add_argument("--out", type=Path, default=Path("outputs/slides"))
    args = p.parse_args()

    with open(args.sample, encoding="utf-8") as f:
        sample = list(csv.DictReader(f))
    engines = sorted(d.name for d in args.ocr.iterdir() if d.is_dir())

    rows, pooled = [], {}
    for r in sample:
        truth_path = Path(r["truth_file"])
        truth = truth_path.read_text(encoding="utf-8") if truth_path.exists() else ""
        if not truth.strip():
            print(f"  skip {r['meeting']} {r['image']}: truth file empty")
            continue
        for e in engines:
            hyp_path = args.ocr / e / r["meeting"] / (Path(r["image"]).stem + ".txt")
            if not hyp_path.exists():
                continue
            s = score(truth, hyp_path.read_text(encoding="utf-8"))
            kind = r.get("type", "") or "unknown"
            rows.append({"engine": e, "group_id": r["group_id"], "meeting": r["meeting"],
                         "image": r["image"], "type": kind, **s, **rates(s)})
            for key in (("all",), ("type", kind)):
                acc = pooled.setdefault(e, {}).setdefault(":".join(key), Counter())
                acc.update(s)

    if not rows:
        raise SystemExit("Nothing to score - fill in the truth files and run run_ocr.py first.")

    args.out.mkdir(parents=True, exist_ok=True)
    with open(args.out / "ocr_scores.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    summary = {e: {k: {"images": sum(1 for r in rows if r["engine"] == e and
                                     (k == "all" or f"type:{r['type']}" == k)),
                       **rates(v)} for k, v in sorted(groups.items())}
               for e, groups in pooled.items()}
    (args.out / "ocr_summary.json").write_text(json.dumps(summary, indent=2))

    n_img = len({r["image"] for r in rows})
    print(f"\nScored {n_img} images x {len(engines)} engines (pooled over images)\n")
    print(f"{'engine':<16}{'subset':<22}{'n':>3}{'CER':>8}{'WER':>8}{'recall':>8}{'prec':>8}")
    for e, groups in summary.items():
        for k, v in groups.items():
            fmt = lambda x: f"{100 * x:7.1f}%" if x is not None else "      -"
            print(f"{e:<16}{k:<22}{v['images']:>3}{fmt(v['CER'])}{fmt(v['WER'])}"
                  f"{fmt(v['recall'])}{fmt(v['precision'])}")


if __name__ == "__main__":
    main()
