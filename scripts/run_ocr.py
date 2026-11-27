"""Run OCR engines over the distinct slide images.

Engines / configurations:
  tesseract_raw   Tesseract on the image as captured
  tesseract_prep  Tesseract after preprocessing: greyscale, invert if the image
                  is mostly dark (light-on-dark slides), upscale 2x
  easyocr         EasyOCR (deep-learning detector + recogniser) on the raw image

Reads outputs/slides/slide_groups.csv (from scripts/slide_manifest.py) and runs
on one representative image per group (all 45), so Task 2 gets text for every
distinct screen; scripts/score_ocr.py then scores the hand-labelled sample.

Outputs, per engine:
  outputs/slides/ocr/<engine>/<meeting>/<image>.txt   recognised text, one line per line
  outputs/slides/ocr/<engine>.json                    all images: text, confidence, time

Usage:
    python scripts/run_ocr.py                          # all engines, all groups
    python scripts/run_ocr.py --engines tesseract_prep
    python scripts/run_ocr.py --sample-only            # just the 12 labelled images
"""

import argparse
import csv
import json
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

ENGINES = ["tesseract_raw", "tesseract_prep", "easyocr"]


# ----------------------------------------------------------------- helpers --
def preprocess(img: Image.Image) -> Image.Image:
    g = ImageOps.grayscale(img)
    if np.asarray(g).mean() < 110:          # mostly dark -> light text on dark
        g = ImageOps.invert(g)
    return g.resize((g.width * 2, g.height * 2), Image.LANCZOS)


def group_lines(boxes: list[dict]) -> list[str]:
    """Group word/phrase boxes into text lines by vertical position.

    boxes: {"text", "x", "y", "h"} with (x, y) the top-left corner.
    Two boxes are on the same line if their vertical centres are within
    half the median box height.
    """
    if not boxes:
        return []
    med_h = float(np.median([b["h"] for b in boxes])) or 1.0
    boxes = sorted(boxes, key=lambda b: b["y"] + b["h"] / 2)
    lines, cur, cur_y = [], [], None
    for b in boxes:
        yc = b["y"] + b["h"] / 2
        if cur and abs(yc - cur_y) > med_h / 2:
            lines.append(cur)
            cur = []
        cur.append(b)
        cur_y = np.mean([c["y"] + c["h"] / 2 for c in cur])
    lines.append(cur)
    return [" ".join(b["text"] for b in sorted(line, key=lambda b: b["x"])) for line in lines]


# ----------------------------------------------------------------- engines --
def run_tesseract(img: Image.Image) -> tuple[str, float | None]:
    import pytesseract
    d = pytesseract.image_to_data(img, lang="eng", config="--psm 3",
                                  output_type=pytesseract.Output.DICT)
    # Tesseract numbers block / paragraph / line - use its own line structure.
    lines, confs = {}, []
    for i, word in enumerate(d["text"]):
        word = word.strip()
        conf = float(d["conf"][i])
        if not word or conf < 0:
            continue
        key = (d["block_num"][i], d["par_num"][i], d["line_num"][i])
        lines.setdefault(key, []).append((d["left"][i], word))
        confs.append(conf)
    # order lines by their top position on the page
    tops = {}
    for i, word in enumerate(d["text"]):
        key = (d["block_num"][i], d["par_num"][i], d["line_num"][i])
        if key in lines:
            tops[key] = min(tops.get(key, 1e9), d["top"][i])
    text = "\n".join(" ".join(w for _, w in sorted(lines[k]))
                     for k in sorted(lines, key=lambda k: tops[k]))
    return text, (round(float(np.mean(confs)) / 100, 3) if confs else None)


_reader = None


def run_easyocr(img: Image.Image) -> tuple[str, float | None]:
    global _reader
    import easyocr
    if _reader is None:
        _reader = easyocr.Reader(["en"], gpu=False, verbose=False)
    results = _reader.readtext(np.asarray(img.convert("RGB")), detail=1, paragraph=False)
    boxes, confs = [], []
    for bbox, text, conf in results:
        xs = [p[0] for p in bbox]
        ys = [p[1] for p in bbox]
        boxes.append({"text": text, "x": min(xs), "y": min(ys), "h": max(ys) - min(ys)})
        confs.append(conf)
    return "\n".join(group_lines(boxes)), (round(float(np.mean(confs)), 3) if confs else None)


def run_engine(engine: str, img: Image.Image) -> tuple[str, float | None]:
    if engine == "tesseract_raw":
        return run_tesseract(img)
    if engine == "tesseract_prep":
        return run_tesseract(preprocess(img))
    if engine == "easyocr":
        return run_easyocr(img)
    raise ValueError(engine)


# -------------------------------------------------------------------- main --
def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--engines", nargs="+", default=ENGINES, choices=ENGINES)
    p.add_argument("--groups", type=Path, default=Path("outputs/slides/slide_groups.csv"))
    p.add_argument("--sample", type=Path, default=Path("labels/ocr/sample.csv"))
    p.add_argument("--sample-only", action="store_true")
    p.add_argument("--out", type=Path, default=Path("outputs/slides/ocr"))
    args = p.parse_args()

    with open(args.groups, encoding="utf-8") as f:
        groups = list(csv.DictReader(f))
    if args.sample_only:
        with open(args.sample, encoding="utf-8") as f:
            wanted = {r["group_id"] for r in csv.DictReader(f)}
        groups = [g for g in groups if g["group_id"] in wanted]

    for engine in args.engines:
        print(f"\n{engine}: {len(groups)} images")
        records, t_engine = [], time.perf_counter()
        for g in groups:
            img = Image.open(g["path"])
            t = time.perf_counter()
            text, conf = run_engine(engine, img)
            secs = time.perf_counter() - t
            txt = args.out / engine / g["meeting"] / (Path(g["image"]).stem + ".txt")
            txt.parent.mkdir(parents=True, exist_ok=True)
            txt.write_text(text, encoding="utf-8")
            records.append({k: g[k] for k in ["group_id", "meeting", "image", "start", "end"]}
                           | {"text": text, "mean_confidence": conf, "seconds": round(secs, 2)})
            first = text.splitlines()[0][:50] if text else ""
            print(f"  {g['group_id']} {g['meeting']} {g['image']:<24} {secs:5.1f}s  {first}")
        total = time.perf_counter() - t_engine
        (args.out / f"{engine}.json").write_text(
            json.dumps({"engine": engine, "images": len(records),
                        "total_seconds": round(total, 1), "results": records}, indent=1))
        print(f"  {engine}: {total:.0f}s total -> {args.out / engine}")


if __name__ == "__main__":
    main()
