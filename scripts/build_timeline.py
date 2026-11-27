"""Build the on-screen timeline and link it to the transcript (Task 2).

Everything is put on the AUDIO clock (= transcript clock):
  slides      file-name times + --slide-offset (default 0; true offset unknown,
              see notes/Timeline and synchronisation.md)
  whiteboard  stroke times + --whiteboard-offset (default -20.2 s, measured from
              4 drawers in the video)

Screen timeline - one entry per run of identical slide captures, carrying:
  type      CLIP coarse type (slide / screenshot / blank) + confidence
  app       read from the window title in the OCR text (Outlook, Excel, ...)
  text      OCR text (EasyOCR by default)
plus explicit "no_capture" entries for the gaps, so "nothing captured" is never
confused with "nothing on screen".

Whiteboard - drawing sessions (strokes grouped by gaps > 15 s). Drawings stay
on the board after the pen stops, so each segment also gets how many strokes
exist so far and how long since the last one.

Brute-force vague-word flag: every word whose normalised form is in
config/vague_terms.json gets "vague": <its type> (the baseline detector).

Linking, for each transcript source:
  segment  every screen / whiteboard session it overlaps, with seconds and share
  word     the single screen showing at that word's start time (word times are
           seconds from meeting start, like everything else here)

Outputs, in outputs/timeline/<meeting>/:
  screen_timeline.json      screens, gaps and whiteboard sessions
  <source>.linked.json      segments with words, each linked to the timeline
  <source>.segments.csv     one row per segment, for a quick look in Excel

Usage:
    python scripts/build_timeline.py --meetings ES2002a
    python scripts/build_timeline.py --meetings ES2002a --sources reference
    python scripts/build_timeline.py --slide-offset -20
"""

import argparse
import csv
import json
import re
from pathlib import Path

APPS = [("outlook", "email"), ("excel", "spreadsheet"), ("microsoft word", "document"),
        ("powerpoint", "presentation_editor"), ("internet explorer", "web_browser")]


# ----------------------------------------------------------------- loading --
def read_csv(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def times(name: str) -> tuple[float, float]:
    a, b = Path(name).stem.split("__")
    return float(a), float(b)


def detect_app(text: str) -> str | None:
    head = " ".join(text.lower().splitlines()[:4])  # window title is near the top
    return next((app for key, app in APPS if key in head), None)


def build_screens(meeting: str, groups: list[dict], ocr: dict, clip: dict,
                  offset: float, meeting_end: float) -> list[dict]:
    screens = []
    for g in (g for g in groups if g["meeting"] == meeting):
        members = g["members"].split(";")
        # contiguous runs of member files form one on-screen interval
        runs, cur = [], None
        for name in members:
            s, e = times(name)
            if cur and s - cur["end"] <= 1.0:
                cur["end"], cur["files"] = e, cur["files"] + [name]
            else:
                cur = {"start": s, "end": e, "files": [name]}
                runs.append(cur)
        text = ocr.get(g["group_id"], {}).get("text", "")
        c = clip.get(g["group_id"], {})
        for run in runs:
            screens.append({
                "kind": "capture", "group_id": g["group_id"],
                "start": round(run["start"] + offset, 2), "end": round(run["end"] + offset, 2),
                "file_start": run["start"], "file_end": run["end"], "files": run["files"],
                "type": c.get("pred_coarse"), "type_confidence": float(c["coarse_conf"]) if c else None,
                "app": detect_app(text) if c.get("pred_coarse") == "screenshot" else None,
                "text": text,
            })
    screens.sort(key=lambda s: s["start"])
    # explicit gaps
    out, t = [], 0.0
    for s in screens:
        if s["start"] - t > 1.0:
            out.append({"kind": "no_capture", "start": round(t, 2), "end": s["start"]})
        out.append(s)
        t = max(t, s["end"])
    if meeting_end - t > 1.0:
        out.append({"kind": "no_capture", "start": round(t, 2), "end": round(meeting_end, 2)})
    for i, s in enumerate(out):
        s["screen_id"] = f"{meeting}.S{i:02d}"
    return out


def build_whiteboard(path: Path, offset: float, gap: float = 15.0) -> list[dict]:
    if not path.exists():
        return []
    xml = path.read_text(encoding="latin-1")
    strokes = sorted((float(a) + offset, float(b) + offset, c) for c, a, b in re.findall(
        r'<Stroke colour="([^"]*)" start_time="([\d.]+)" end_time="([\d.]+)"', xml))
    sessions = []
    for s, e, colour in strokes:
        if sessions and s - sessions[-1]["end"] <= gap:
            ses = sessions[-1]
            ses["end"] = max(ses["end"], e)
            ses["n_strokes"] += 1
            ses["colours"].add(colour)
        else:
            sessions.append({"start": s, "end": e, "n_strokes": 1, "colours": {colour}})
    for i, ses in enumerate(sessions):
        ses.update(kind="whiteboard_drawing", wb_id=f"WB{i:02d}",
                   start=round(ses["start"], 2), end=round(ses["end"], 2),
                   colours=sorted(ses["colours"]))
    return sessions, [s for s, _, _ in strokes]


def load_transcript(source: str, meeting: str, tr_root: Path, ref_root: Path):
    base = ref_root if source == "reference" else tr_root / source
    segs = read_csv(base / f"{meeting}.segments.csv")
    words = read_csv(base / f"{meeting}.words.csv")
    by_seg = {}
    for w in words:
        by_seg.setdefault(w["segment_id"], []).append(w)
    return segs, by_seg


# ----------------------------------------------------------------- linking --
def overlap(a0, a1, b0, b1) -> float:
    return max(0.0, min(a1, b1) - max(a0, b0))


CONTRACTION = re.compile(r"'(s|ll|d|re|ve|m)$")


def vague_key(word: str) -> str:
    """Normalise a transcript word for the vague-term check: "That's," -> "that"."""
    w = re.sub(r"[^\w']", "", word.lower()).strip("'")
    return CONTRACTION.sub("", w)


def link(segs, by_seg, screens, wb_sessions, wb_times, vague: dict):
    captures = [s for s in screens if s["kind"] == "capture"]
    out = []
    for seg in segs:
        s0, s1 = float(seg["start"]), float(seg["end"])
        dur = max(s1 - s0, 1e-6)
        on = []
        for sc in screens:
            ov = overlap(s0, s1, sc["start"], sc["end"])
            if ov > 0:
                on.append({"screen_id": sc["screen_id"], "kind": sc["kind"],
                           "group_id": sc.get("group_id"), "type": sc.get("type"),
                           "app": sc.get("app"), "seconds": round(ov, 2),
                           "share": round(ov / dur, 3)})
        wb = [{"wb_id": w["wb_id"], "seconds": round(overlap(s0, s1, w["start"], w["end"]), 2)}
              for w in wb_sessions if overlap(s0, s1, w["start"], w["end"]) > 0]
        before = [t for t in wb_times if t <= s0]
        words = []
        for w in by_seg.get(seg["segment_id"], []):
            t = float(w["start"]) if w.get("start") else None
            sc = next((c for c in captures if t is not None and c["start"] <= t < c["end"]), None)
            words.append({"word": w["word"], "start": t,
                          "end": float(w["end"]) if w.get("end") else None,
                          "speaker": w.get("speaker"),
                          "screen_id": sc["screen_id"] if sc else None,
                          "vague": vague.get(vague_key(w["word"]))})
        out.append({
            "segment_id": seg["segment_id"], "start": s0, "end": s1,
            "speaker": seg.get("speaker"), "text": seg.get("text", ""),
            "screens": on,
            "primary_screen": max(on, key=lambda x: x["seconds"])["screen_id"] if on else None,
            "whiteboard_drawing": wb,
            "whiteboard_strokes_so_far": len(before),
            "seconds_since_last_stroke": round(s0 - before[-1], 1) if before else None,
            "n_vague": sum(1 for x in words if x["vague"]),
            "words": words,
        })
    return out


# -------------------------------------------------------------------- main --
def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--meetings", nargs="+", default=["ES2002a"])
    p.add_argument("--sources", nargs="+", default=["large-v3-turbo", "reference"],
                   help="ASR model folder name(s) in outputs/transcripts, and/or 'reference'")
    p.add_argument("--slide-offset", type=float, default=0.0)
    p.add_argument("--whiteboard-offset", type=float, default=-20.2)
    p.add_argument("--type-source", choices=["clip", "labels"], default="clip",
                   help="screen type from CLIP (programmatic, default) or from the "
                        "hand-checked labels/screen_types.csv (for evaluation)")
    p.add_argument("--labels", type=Path, default=Path("labels/screen_types.csv"))
    p.add_argument("--ocr-engine", default="easyocr")
    p.add_argument("--data", type=Path, default=Path("data/ami/meetings"))
    p.add_argument("--groups", type=Path, default=Path("outputs/slides/slide_groups.csv"))
    p.add_argument("--clip", type=Path, default=Path("outputs/slides/screen_types_clip.csv"))
    p.add_argument("--ocr-dir", type=Path, default=Path("outputs/slides/ocr"))
    p.add_argument("--transcripts", type=Path, default=Path("outputs/transcripts"))
    p.add_argument("--reference", type=Path, default=Path("data/reference"))
    p.add_argument("--vague-terms", type=Path, default=Path("config/vague_terms.json"),
                   help="word list for the brute-force vague-word flag on every word")
    p.add_argument("--out", type=Path, default=Path("outputs/timeline"))
    args = p.parse_args()
    vague = (json.loads(args.vague_terms.read_text())["words"]
             if args.vague_terms.exists() else {})

    groups = read_csv(args.groups)
    if args.type_source == "labels":
        clip = {r["group_id"]: {"pred_coarse": r["coarse_type"], "coarse_conf": 1.0}
                for r in read_csv(args.labels)}
    else:
        clip = {r["group_id"]: r for r in read_csv(args.clip)} if args.clip.exists() else {}
    ocr_json = args.ocr_dir / f"{args.ocr_engine}.json"
    ocr = {r["group_id"]: r for r in json.loads(ocr_json.read_text())["results"]}

    for m in args.meetings:
        sources = []
        for src in args.sources:
            try:
                sources.append((src, *load_transcript(src, m, args.transcripts, args.reference)))
            except FileNotFoundError:
                print(f"{m}: no '{src}' transcript yet, skipping that source")
        if not sources:
            continue
        meeting_end = max(float(s["end"]) for _, segs, _ in sources for s in segs)
        screens = build_screens(m, groups, ocr, clip, args.slide_offset, meeting_end)
        wb_sessions, wb_times = build_whiteboard(
            args.data / m / "whiteboard" / f"{m}.strokes.xml", args.whiteboard_offset) or ([], [])

        out_dir = args.out / m
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "screen_timeline.json").write_text(json.dumps({
            "meeting": m, "clock": "audio (seconds from start of Mix-Headset.wav)",
            "slide_offset_s": args.slide_offset, "whiteboard_offset_s": args.whiteboard_offset,
            "ocr_engine": args.ocr_engine,
            "type_source": "CLIP zero-shot, coarse" if args.type_source == "clip"
                           else "hand-checked labels",
            "screens": screens, "whiteboard_sessions": wb_sessions}, indent=1))

        n_cap = sum(1 for s in screens if s["kind"] == "capture")
        print(f"\n{m}: {n_cap} screen intervals, {len(screens) - n_cap} no-capture gaps, "
              f"{len(wb_sessions)} whiteboard sessions (slide offset {args.slide_offset:+g} s, "
              f"types from {args.type_source})")

        for src, segs, by_seg in sources:
            linked = link(segs, by_seg, screens, wb_sessions, wb_times, vague)
            (out_dir / f"{src}.linked.json").write_text(json.dumps(
                {"meeting": m, "source": src, "segments": linked}, indent=1))
            with open(out_dir / f"{src}.segments.csv", "w", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                w.writerow(["segment_id", "start", "end", "speaker", "primary_screen",
                            "primary_type", "app", "n_screens", "whiteboard_drawing",
                            "whiteboard_strokes_so_far", "text"])
                kinds = {s["screen_id"]: s for s in screens}
                for s in linked:
                    ps = kinds.get(s["primary_screen"], {})
                    w.writerow([s["segment_id"], s["start"], s["end"], s["speaker"],
                                s["primary_screen"],
                                ps.get("type") if ps.get("kind") == "capture" else "no_capture",
                                ps.get("app") or "", len(s["screens"]),
                                "yes" if s["whiteboard_drawing"] else "",
                                s["whiteboard_strokes_so_far"], s["text"]])

            # coverage report
            speech = sum(s["end"] - s["start"] for s in linked)
            cap = sum(x["seconds"] for s in linked for x in s["screens"] if x["kind"] == "capture")
            by_type = {}
            for s in linked:
                for x in s["screens"]:
                    if x["kind"] == "capture":
                        by_type[x["type"]] = by_type.get(x["type"], 0) + x["seconds"]
            words = [w for s in linked for w in s["words"]]
            timed = [w for w in words if w["start"] is not None]
            with_screen = sum(1 for w in timed if w["screen_id"])
            multi = sum(1 for s in linked if sum(x["kind"] == "capture" for x in s["screens"]) > 1)
            print(f"  {src}: {len(linked)} segments, {speech / 60:.1f} min of speech")
            print(f"    speech time with a screen capture: {100 * cap / speech:.0f}%  "
                  + ", ".join(f"{k} {100 * v / speech:.0f}%" for k, v in sorted(by_type.items())))
            print(f"    words with a screen at their timestamp: {with_screen}/{len(timed)} "
                  f"({100 * with_screen / max(len(timed), 1):.0f}%)")
            print(f"    segments spanning 2+ different captures: {multi}")
            print(f"    segments during whiteboard drawing: "
                  f"{sum(1 for s in linked if s['whiteboard_drawing'])}")


if __name__ == "__main__":
    main()
