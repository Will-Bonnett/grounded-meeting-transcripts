"""Group near-identical slide captures and draw a random OCR test sample.

The capture system often saved the same screen several times in a row
(e.g. ES2002c "Market Research Findings" x7). Consecutive images within a
meeting whose mean pixel difference (64x48 greyscale) is below a threshold
are merged into one group; the first image represents the group.

Outputs:
  outputs/slides/slide_groups.csv   one row per distinct group
  labels/ocr/sample.csv             random sample for hand-typed ground truth
  labels/ocr/<meeting>/<image>.txt  empty ground-truth files to fill in
                                    (existing files are never overwritten)

Usage:
    python scripts/slide_manifest.py
    python scripts/slide_manifest.py --sample 12 --seed 2026
"""

import argparse
import csv
import random
from pathlib import Path

import numpy as np
from PIL import Image


def slide_times(path: Path) -> tuple[float, float]:
    start, end = path.stem.split("__")
    return float(start), float(end)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--meetings", nargs="+",
                   default=["ES2002a", "ES2002b", "ES2002c", "ES2002d"])
    p.add_argument("--data", type=Path, default=Path("data/ami/meetings"))
    p.add_argument("--threshold", type=float, default=3.0,
                   help="mean abs pixel difference (0-255) below which images are 'the same'")
    p.add_argument("--sample", type=int, default=12)
    p.add_argument("--seed", type=int, default=2026)
    p.add_argument("--out", type=Path, default=Path("outputs/slides"))
    p.add_argument("--labels", type=Path, default=Path("labels/ocr"))
    p.add_argument("--resample", action="store_true",
                   help="draw a new OCR sample even if labels/ocr/sample.csv exists")
    args = p.parse_args()

    groups = []
    for m in args.meetings:
        files = sorted((args.data / m / "slidesBackUp").glob("*.jpg"),
                       key=lambda f: slide_times(f)[0])
        prev = None
        for f in files:
            img = np.asarray(Image.open(f).convert("L").resize((64, 48)), dtype=np.float32)
            same = prev is not None and np.abs(img - prev).mean() < args.threshold
            if same:
                groups[-1]["members"].append(f)
            else:
                groups.append({"meeting": m, "members": [f]})
            prev = img  # compare with the previous image, so slow drift still splits

    rows = []
    for i, g in enumerate(groups):
        first, last = g["members"][0], g["members"][-1]
        rows.append({
            "group_id": f"G{i:03d}",
            "meeting": g["meeting"],
            "image": first.name,
            "start": f"{slide_times(first)[0]:.2f}",
            "end": f"{slide_times(last)[1]:.2f}",
            "n_images": len(g["members"]),
            "members": ";".join(f.name for f in g["members"]),
            "path": str(first),
        })

    args.out.mkdir(parents=True, exist_ok=True)
    with open(args.out / "slide_groups.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    total = sum(r["n_images"] for r in rows)
    print(f"{total} images -> {len(rows)} distinct groups -> {args.out / 'slide_groups.csv'}")
    if (args.labels / "sample.csv").exists() and not args.resample:
        print(f"Keeping existing {args.labels / 'sample.csv'} (use --resample to draw a new one)")
        return

    sample = sorted(random.Random(args.seed).sample(rows, args.sample),
                    key=lambda r: (r["meeting"], float(r["start"])))
    args.labels.mkdir(parents=True, exist_ok=True)
    with open(args.labels / "sample.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["group_id", "meeting", "image", "start", "end",
                                          "n_images", "path", "truth_file"])
        w.writeheader()
        for r in sample:
            truth = args.labels / r["meeting"] / (Path(r["image"]).stem + ".txt")
            truth.parent.mkdir(parents=True, exist_ok=True)
            if not truth.exists():
                truth.write_text("", encoding="utf-8")
            w.writerow({k: r[k] for k in ["group_id", "meeting", "image", "start", "end",
                                          "n_images", "path"]} | {"truth_file": str(truth)})

    print(f"Random sample of {args.sample} (seed {args.seed}) -> {args.labels / 'sample.csv'}")
    for r in sample:
        print(f"  {r['group_id']}  {r['meeting']}  {r['image']}  (x{r['n_images']})")


if __name__ == "__main__":
    main()
