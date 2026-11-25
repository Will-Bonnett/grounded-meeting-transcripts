"""Download the AMI Meeting Corpus files needed for the exercise.

Fetches, for each meeting (default ES2002a-d):
  - audio/<meeting>.Mix-Headset.wav   (all headset mics mixed to one track)
  - slidesBackUp/                     (slide captures, named <start>__<end>.jpg)
  - whiteboard/, pens/, shared-doc/   (small, optional extras)
  - video/<meeting>.Overhead.avi      (only with --video)
plus the AMI manual annotations v1.6.2 zip (reference transcripts etc.).

Standard library only. Re-running skips files that are already downloaded.

Usage:
    python scripts/download_data.py                 # ES2002a-d into ./data/ami
    python scripts/download_data.py --video         # also grab the overhead video
    python scripts/download_data.py --meetings ES2002a ES2002b
"""

import argparse
import re
import sys
import time
import urllib.request
import zipfile
from pathlib import Path

MIRROR = "https://groups.inf.ed.ac.uk/ami/AMICorpusMirror/amicorpus"
ANNOTATIONS_URL = (
    "https://groups.inf.ed.ac.uk/ami/AMICorpusAnnotations/ami_public_manual_1.6.2.zip"
)
EXTRA_FOLDERS = ["slidesBackUp", "whiteboard", "pens", "shared-doc"]
HREF_RE = re.compile(r'href="([^"?/][^"]*)"')


def fetch(url: str, dest: Path) -> None:
    """Download url to dest unless it already exists."""
    if dest.exists() and dest.stat().st_size > 0:
        print(f"  skip  {dest.name} (already have it)")
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    print(f"  get   {url}")
    with urllib.request.urlopen(url, timeout=120) as r, open(tmp, "wb") as f:
        while chunk := r.read(1 << 20):
            f.write(chunk)
    tmp.replace(dest)
    time.sleep(0.2)  # be polite to the university server


def list_dir(url: str) -> list[str]:
    """Return entry names from an Apache-style directory listing."""
    with urllib.request.urlopen(url, timeout=60) as r:
        html = r.read().decode("utf-8", errors="replace")
    return [h for h in HREF_RE.findall(html) if not h.startswith("http")]


def mirror_folder(url: str, dest: Path) -> None:
    """Recursively download a mirror folder."""
    try:
        entries = list_dir(url)
    except Exception as e:  # folder may not exist for every meeting
        print(f"  warn  could not list {url}: {e}")
        return
    if not entries:
        print(f"  note  {url} is empty")
    for name in entries:
        if name.endswith("/"):
            mirror_folder(f"{url}{name}", dest / name.rstrip("/"))
        else:
            fetch(f"{url}{name}", dest / name)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--meetings", nargs="+",
                   default=["ES2002a", "ES2002b", "ES2002c", "ES2002d"])
    p.add_argument("--out", type=Path, default=Path("data/ami"))
    p.add_argument("--video", action="store_true",
                   help="also download the low-res overhead video")
    args = p.parse_args()
    out: Path = args.out

    print("Annotations (reference transcripts)")
    zip_path = out / "ami_public_manual_1.6.2.zip"
    fetch(ANNOTATIONS_URL, zip_path)
    ann_dir = out / "annotations"
    if not (ann_dir / "words").exists():
        print("  unzip annotations")
        with zipfile.ZipFile(zip_path) as z:
            z.extractall(ann_dir)

    for m in args.meetings:
        print(f"\n{m}")
        base = f"{MIRROR}/{m}"
        mdir = out / "meetings" / m
        fetch(f"{base}/audio/{m}.Mix-Headset.wav", mdir / "audio" / f"{m}.Mix-Headset.wav")
        for folder in EXTRA_FOLDERS:
            mirror_folder(f"{base}/{folder}/", mdir / folder)
        if args.video:
            fetch(f"{base}/video/{m}.Overhead.avi", mdir / "video" / f"{m}.Overhead.avi")

    print(f"\nDone. Data is in {out.resolve()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
