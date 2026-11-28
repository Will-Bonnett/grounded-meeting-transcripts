"""Run the whole pipeline, skipping stages that are already done, and show progress.

Stages (in order), each checked by whether its outputs exist:
   1  data            audio + slide captures present (download with scripts/download_data.py)
   2  reference       merged AMI reference transcript         scripts/build_reference.py
   3  transcribe      WhisperX transcript + speaker turns     scripts/transcribe.py
   4  wer             WER against the reference               scripts/compare.py
   5  der             diarisation error rate                  scripts/score_der.py
   6  slide groups    near-identical captures grouped         scripts/slide_manifest.py
   7  ocr             text from every distinct screen         scripts/run_ocr.py
   8  screen types    CLIP slide / screenshot / blank         scripts/classify_screens.py
   9  timeline        screens + whiteboard linked to words    scripts/build_timeline.py
  10  timeline chart                                          scripts/plot_timeline.py
  11  task 3 scoring  only if hand labels exist               scripts/score_deixis.py,
                                                              resolve_deixis.py, plot_flags.py
Stages 2, 4, 5 and 11 need the AMI reference / hand labels; on a meeting without
them they are reported as "n/a" and skipped.

Usage:
    python scripts/run_pipeline.py --status                  # where am I up to? (runs nothing)
    python scripts/run_pipeline.py                           # run whatever is missing
    python scripts/run_pipeline.py --meetings ES2002a --dry-run
    python scripts/run_pipeline.py --force timeline          # redo one stage (and keep going)
    python scripts/run_pipeline.py --data D:/meetings --meetings MyMeeting01
"""

import argparse
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--meetings", nargs="+", default=["ES2002a", "ES2002b", "ES2002c", "ES2002d"])
    p.add_argument("--model", default="large-v3-turbo")
    p.add_argument("--data", type=Path, default=Path("data/ami/meetings"),
                   help="folder with one sub-folder per meeting: <m>/audio/<m>.Mix-Headset.wav, "
                        "<m>/slidesBackUp/*.jpg, <m>/whiteboard/")
    p.add_argument("--type-source", choices=["clip", "labels"], default="clip",
                   help="screen types for the timeline: CLIP (automatic) or the checked labels")
    p.add_argument("--status", action="store_true", help="only show progress, run nothing")
    p.add_argument("--dry-run", action="store_true", help="show the commands that would run")
    p.add_argument("--force", nargs="+", default=[], metavar="STAGE",
                   help="re-run these stages even if their outputs exist (e.g. timeline ocr)")
    args = p.parse_args()
    M, model = args.meetings, args.model
    py = [sys.executable]

    def run(script, *a):
        return py + [str(HERE / script), *map(str, a)]

    has_ann = Path("data/ami/annotations/words").exists()
    has_labels = any(Path("labels/deixis").glob("*_labels*.csv"))
    tr = Path("outputs/transcripts") / model

    stages = [
        ("data", None,
         [args.data / m / "audio" / f"{m}.Mix-Headset.wav" for m in M], True),
        ("reference", [run("build_reference.py", "--meetings", *M)],
         [Path("data/reference") / f"{m}.words.csv" for m in M], has_ann),
        ("transcribe", [run("transcribe.py", "--meetings", *M, "--model", model,
                            "--audio-dir", args.data)],
         [tr / f"{m}.words.csv" for m in M], True),
        ("wer", [run("compare.py", "--model", model, "--meetings", *M)],
         [Path("outputs/comparison") / model / f"{m}.summary.json" for m in M], has_ann),
        ("der", [run("score_der.py", "--model", model, "--meetings", *M)],
         [Path("outputs/diarisation") / f"der_{model}.json"], has_ann),
        ("slide groups", [run("slide_manifest.py", "--meetings", *M, "--data", args.data)],
         [Path("outputs/slides/slide_groups.csv")], True),
        ("ocr", [run("run_ocr.py", "--engines", "easyocr")],
         [Path("outputs/slides/ocr/easyocr.json")], True),
        ("screen types", [run("classify_screens.py")],
         [Path("outputs/slides/screen_types_clip.csv")], True),
        ("timeline", [run("build_timeline.py", "--meetings", *M, "--data", args.data,
                          "--type-source", args.type_source,
                          "--sources", model, *(["reference"] if has_ann else []))],
         [Path("outputs/timeline") / m / f"{model}.linked.json" for m in M], True),
        ("timeline chart", [run("plot_timeline.py", "--meetings", *M,
                                "--source", "reference" if has_ann else model)],
         [Path("notes/figures/timeline_overview.png")], True),
        ("task 3 scoring", [run("score_deixis.py"), run("resolve_deixis.py"), run("plot_flags.py")],
         [Path("outputs/deixis/bruteforce_reference.json"),
          Path("outputs/deixis/resolution_summary.json")], has_labels and has_ann),
    ]

    status = []
    failed = False
    for name, cmds, outputs, applicable in stages:
        missing = [o for o in outputs if not o.exists()]
        if not applicable:
            status.append((name, "n/a", "needs AMI reference / hand labels"))
            continue
        if name == "data":
            status.append((name, "done" if not missing else "MISSING",
                           f"{len(outputs) - len(missing)}/{len(outputs)} meetings' audio"
                           + ("" if not missing else " - run scripts/download_data.py")))
            if missing and not args.status:
                failed = True
            continue
        done = not missing and name not in args.force
        if args.status or failed:
            status.append((name, "done" if not missing else "to do",
                           "" if not missing else f"{len(missing)} output(s) missing"))
            continue
        if done:
            status.append((name, "done", "skipped (outputs exist)"))
            continue
        for cmd in cmds:
            print(f"\n=== {name}: {' '.join(Path(c).name if c.endswith('.py') else c for c in cmd[1:])}")
            if args.dry_run:
                continue
            if subprocess.run(cmd).returncode != 0:
                failed = True
                break
        if args.dry_run:
            status.append((name, "would run", ""))
        elif failed:
            status.append((name, "FAILED", "stopped here - fix and re-run"))
        else:
            status.append((name, "done", "ran now"))

    marks = {"done": "✓", "to do": "✗", "MISSING": "✗", "FAILED": "✗", "n/a": "-", "would run": "→"}
    print(f"\nPipeline status – meetings {', '.join(M)}, model {model}\n")
    for i, (name, st, note) in enumerate(status, 1):
        print(f"  {marks.get(st, ' ')} {i:>2}  {name:<16}{st:<11}{note}")
    print()


if __name__ == "__main__":
    main()
