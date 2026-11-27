"""Picture sheet of every distinct screen in a meeting, labelled with its group ID.

For filling in `true_screen` in the hand labels: find the screen they were
talking about and copy its ID (e.g. G008). Times are the slide file times
(no offset applied).

Writes outputs/slides/screen_sheet_<meeting>.jpg

Usage:
    python scripts/screen_sheet.py --meetings ES2002b ES2002c ES2002d
"""

import argparse
import csv
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def mmss(t: float) -> str:
    return f"{int(t // 60)}:{int(t % 60):02d}"


def font(size: int):
    for name in ("DejaVuSans-Bold.ttf", "arialbd.ttf", "Arial Bold.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--meetings", nargs="+", default=["ES2002a", "ES2002b", "ES2002c", "ES2002d"])
    p.add_argument("--groups", type=Path, default=Path("outputs/slides/slide_groups.csv"))
    p.add_argument("--out", type=Path, default=Path("outputs/slides"))
    args = p.parse_args()
    with open(args.groups, encoding="utf-8") as f:
        groups = list(csv.DictReader(f))
    big, small = font(22), font(16)
    W, H, cols, band = 420, 315, 4, 56

    for m in args.meetings:
        gs = [g for g in groups if g["meeting"] == m]
        if not gs:
            continue
        rows = (len(gs) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * W, rows * (H + band)), "white")
        d = ImageDraw.Draw(sheet)
        for i, g in enumerate(gs):
            x, y = (i % cols) * W, (i // cols) * (H + band)
            sheet.paste(Image.open(g["path"]).convert("RGB").resize((W - 8, H - 6)), (x + 4, y + band))
            d.text((x + 6, y + 4), g["group_id"], fill="#c0392b", font=big)
            d.text((x + 90, y + 8), f"{mmss(float(g['start']))}-{mmss(float(g['end']))}"
                   f"   ({float(g['start']):.0f}-{float(g['end']):.0f} s)", fill="#1f1f1f", font=small)
            d.text((x + 6, y + 32), f"{g['n_images']} capture(s)", fill="#6b6b6b", font=small)
        args.out.mkdir(parents=True, exist_ok=True)
        out = args.out / f"screen_sheet_{m}.jpg"
        sheet.save(out, quality=85)
        print(f"{m}: {len(gs)} screens -> {out}")


if __name__ == "__main__":
    main()
