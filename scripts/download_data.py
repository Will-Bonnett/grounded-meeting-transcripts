"""Download the AMI Meeting Corpus files needed for the exercise.

Fetches, for each meeting (default ES2002a-d):
  - audio/<meeting>.Mix-Headset.wav   (all headset mics mixed to one track)
  - slidesBackUp/                     (slide captures, named <start>__<end>.jpg)
  - whiteboard/, pens/, shared-doc/   (small, optional extras)
  - video/<meeting>.<View>.avi        (only with --video; low-res, 40-60 MB each)
plus the AMI manual annotations v1.6.2 zip (reference transcripts etc.).

Standard library only. Re-running skips files that are already downloaded.

Usage:
    python scripts/download_data.py                        # ES2002a-d into ./data/ami
    python scripts/download_data.py --video                # + Corner and Overhead video
    python scripts/download_data.py --video Corner --meetings ES2002a
    python scripts/download_data.py --video Corner --video-orig   # full resolution
    python scripts/download_data.py --meetings ES2002a ES2002b
"""

import argparse
import re
import sys
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

MIRROR = "https://groups.inf.ed.ac.uk/ami/AMICorpusMirror/amicorpus"
ANNOTATIONS_URL = (
    "https://groups.inf.ed.ac.uk/ami/AMICorpusAnnotations/ami_public_manual_1.6.2.zip"
)
EXTRA_FOLDERS = ["slidesBackUp", "whiteboard", "pens", "shared-doc"]
VIDEO_VIEWS = ["Corner", "Overhead", "Closeup1", "Closeup2", "Closeup3", "Closeup4"]
HREF_RE = re.compile(r'href="([^"?/][^"]*)"')
RETRY_CODES = {429, 500, 502, 503, 504}
MAX_TRIES = 6
POLITE_DELAY = 1.0  # seconds between requests; the server rate-limits bursts
FAILED: list[str] = []


def urlopen_retry(url: str, timeout: int):
    """urlopen with exponential backoff on rate-limit / server errors."""
    for attempt in range(1, MAX_TRIES + 1):
        try:
            return urllib.request.urlopen(url, timeout=timeout)
        except urllib.error.HTTPError as e:
            if e.code not in RETRY_CODES or attempt == MAX_TRIES:
                raise
            reason = f"HTTP {e.code}"
        except (urllib.error.URLError, TimeoutError) as e:
            if attempt == MAX_TRIES:
                raise
            reason = str(e)
        wait = 5 * 2 ** (attempt - 1)  # 5, 10, 20, 40, 80 s
        print(f"  wait  {reason}, retrying in {wait}s ({attempt}/{MAX_TRIES - 1})")
        time.sleep(wait)


def fetch(url: str, dest: Path) -> None:
    """Download url to dest unless it already exists. Never raises."""
    if dest.exists() and dest.stat().st_size > 0:
        print(f"  skip  {dest.name} (already have it)")
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    print(f"  get   {url}")
    try:
        with urlopen_retry(url, timeout=120) as r, open(tmp, "wb") as f:
            while chunk := r.read(1 << 20):
                f.write(chunk)
        tmp.replace(dest)
    except Exception as e:
        print(f"  FAIL  {url}: {e}")
        FAILED.append(url)
        tmp.unlink(missing_ok=True)
    time.sleep(POLITE_DELAY)


def list_dir(url: str) -> list[str]:
    """Return entry names from an Apache-style directory listing."""
    with urlopen_retry(url, timeout=60) as r:
        html = r.read().decode("utf-8", errors="replace")
    time.sleep(POLITE_DELAY)
    return [h for h in HREF_RE.findall(html) if not h.startswith("http")]


def mirror_folder(url: str, dest: Path) -> None:
    """Recursively download a mirror folder.

    The folder listing is cached in dest/.listing.txt so re-runs don't
    need to ask the server for it again.
    """
    cache = dest / ".listing.txt"
    if cache.exists():
        entries = [e for e in cache.read_text().splitlines() if e]
    else:
        try:
            entries = list_dir(url)
        except Exception as e:  # server down, or folder missing for this meeting
            print(f"  FAIL  could not list {url}: {e}")
            FAILED.append(url)
            return
        dest.mkdir(parents=True, exist_ok=True)
        cache.write_text("\n".join(entries))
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
    p.add_argument("--video", nargs="*", choices=VIDEO_VIEWS, default=None,
                   help="also download room video (low-res). No value = Corner + Overhead; "
                        "or name views, e.g. --video Corner")
    p.add_argument("--video-orig", action="store_true",
                   help="full-resolution video instead (~340 MB per file)")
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

    # Most important first: audio for every meeting, then slides, then extras.
    def mdir(m: str) -> Path:
        return out / "meetings" / m

    print("\nAudio")
    for m in args.meetings:
        fetch(f"{MIRROR}/{m}/audio/{m}.Mix-Headset.wav",
              mdir(m) / "audio" / f"{m}.Mix-Headset.wav")

    for folder in EXTRA_FOLDERS:
        print(f"\n{folder}")
        for m in args.meetings:
            mirror_folder(f"{MIRROR}/{m}/{folder}/", mdir(m) / folder)

    if args.video is not None:
        views = args.video or ["Corner", "Overhead"]
        suffix = "_orig" if args.video_orig else ""
        print(f"\nVideo ({', '.join(views)}{', full resolution' if suffix else ''})")
        for m in args.meetings:
            for view in views:
                name = f"{m}.{view}{suffix}.avi"
                fetch(f"{MIRROR}/{m}/video/{name}", mdir(m) / "video" / name)

    print(f"\nData is in {out.resolve()}")
    if FAILED:
        print(f"\n{len(FAILED)} file(s) failed - just run the script again to retry them:")
        for u in FAILED:
            print(f"  {u}")
        return 1
    print("All files downloaded.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
