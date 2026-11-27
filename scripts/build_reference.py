"""Merge the four per-speaker AMI word files into one reference per meeting.

The AMI reference is split by speaker (words/ES2002a.A.words.xml ... .D.),
but the ASR pipeline produces a single transcript for the mixed audio.
This script builds a single time-ordered reference that can be compared
against it.

Outputs, per meeting, in data/reference/:
  <m>.words.csv     one row per spoken word (punctuation, laughs, etc. dropped)
                    start, end, speaker, letter, role, word, segment_id, trunc
  <m>.segments.csv  one row per human-transcribed utterance (AMI segments/)
                    segment_id, start, end, speaker, letter, role, text
  <m>.rttm          speaker turns in RTTM format, for diarisation scoring (DER)

Speakers are labelled by AMI global ID (e.g. FEE005), not by letter, because
letters are tied to headset channel and change between meetings
(in ES2002d, C and D swap people).

Text is kept exactly as transcribed (case, "T_V_" acronyms, British spelling,
fillers, cut-off words). All normalisation happens in the scoring step, so
both sides are treated identically.

Usage:
    python scripts/build_reference.py
    python scripts/build_reference.py --ann data/ami/annotations --meetings ES2002a
"""

import argparse
import csv
import re
import xml.etree.ElementTree as ET
from pathlib import Path

NITE = "{http://nite.sourceforge.net/}"
HREF_RE = re.compile(r"#id\(([^)]+)\)(?:\.\.id\(([^)]+)\))?")


def load_speakers(ann: Path, meeting: str) -> dict[str, dict]:
    """letter -> {speaker: global id, role} from corpusResources/meetings.xml."""
    root = ET.parse(ann / "corpusResources" / "meetings.xml").getroot()
    for m in root:
        if m.get("observation") == meeting:
            return {
                s.get("nxt_agent"): {"speaker": s.get("global_name"), "role": s.get("role")}
                for s in m
            }
    raise KeyError(f"{meeting} not found in meetings.xml")


def load_words(path: Path) -> tuple[list[dict], dict[str, int]]:
    """All elements of a words file in order, plus id -> position index."""
    elems, index = [], {}
    for el in ET.parse(path).getroot():
        index[el.get(f"{NITE}id")] = len(elems)
        elems.append(el)
    return elems, index


def build_meeting(ann: Path, meeting: str, out: Path) -> None:
    speakers = load_speakers(ann, meeting)
    words, segments = [], []

    for letter, info in sorted(speakers.items()):
        elems, index = load_words(ann / "words" / f"{meeting}.{letter}.words.xml")
        seg_root = ET.parse(ann / "segments" / f"{meeting}.{letter}.segments.xml").getroot()
        in_segment = set()

        for seg in seg_root:
            seg_id = seg.get(f"{NITE}id")
            child = seg.find(f"{NITE}child")
            first, last = HREF_RE.search(child.get("href")).groups()
            lo, hi = index[first], index[last or first]
            tokens, seg_words = [], []
            for el in elems[lo:hi + 1]:
                in_segment.add(id(el))
                if el.tag != "w":  # vocalsound, disfmarker, gap
                    continue
                if el.get("punc") == "true":
                    if tokens:
                        tokens[-1] += el.text
                    continue
                tokens.append(el.text)
                seg_words.append({
                    "start": float(el.get("starttime")),
                    "end": float(el.get("endtime")),
                    **info, "letter": letter,
                    "word": el.text,
                    "segment_id": seg_id,
                    "trunc": el.get("trunc") == "true",
                })
            if not seg_words:  # segment holds only a laugh/cough
                continue
            words.extend(seg_words)
            segments.append({
                "segment_id": seg_id,
                # word times are tighter than the transcriber's segment marks
                "start": seg_words[0]["start"],
                "end": seg_words[-1]["end"],
                **info, "letter": letter,
                "text": " ".join(tokens),
            })

        orphans = [el for el in elems
                   if el.tag == "w" and el.get("punc") != "true" and id(el) not in in_segment]
        if orphans:
            print(f"  warn  {meeting}.{letter}: {len(orphans)} words not in any segment")

    # Order by utterance start, keeping each utterance's words together.
    # (Sorting individual words by time would interleave overlapping speakers
    #  word-by-word, which no single-stream ASR output will ever match.)
    segments.sort(key=lambda s: (s["start"], s["end"]))
    seg_order = {s["segment_id"]: i for i, s in enumerate(segments)}
    words.sort(key=lambda w: (seg_order[w["segment_id"]], w["start"]))

    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / f"{meeting}.words.csv", words,
              ["start", "end", "speaker", "letter", "role", "word", "segment_id", "trunc"])
    write_csv(out / f"{meeting}.segments.csv", segments,
              ["segment_id", "start", "end", "speaker", "letter", "role", "text"])
    with open(out / f"{meeting}.rttm", "w", newline="\n") as f:
        for s in segments:
            f.write(f"SPEAKER {meeting} 1 {s['start']:.3f} {s['end'] - s['start']:.3f} "
                    f"<NA> <NA> {s['speaker']} <NA> <NA>\n")

    span = segments[-1]["end"] - segments[0]["start"]
    print(f"  {meeting}: {len(words)} words, {len(segments)} utterances, "
          f"{len(speakers)} speakers, {span / 60:.1f} min")


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: (f"{v:.3f}" if isinstance(v, float) else v) for k, v in r.items()})


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--ann", type=Path, default=Path("data/ami/annotations"))
    p.add_argument("--out", type=Path, default=Path("data/reference"))
    p.add_argument("--meetings", nargs="+",
                   default=["ES2002a", "ES2002b", "ES2002c", "ES2002d"])
    args = p.parse_args()
    print("Building merged references")
    for m in args.meetings:
        build_meeting(args.ann, m, args.out)
    print(f"Written to {args.out.resolve()}")


if __name__ == "__main__":
    main()
