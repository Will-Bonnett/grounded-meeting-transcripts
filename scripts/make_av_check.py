"""Build a side-by-side check video: Corner | Overhead camera + meeting audio.

The AMI videos have no sound and are ~24 s shorter than the audio, with no
start-time metadata. This puts both camera views and the Mix-Headset audio in
one file, with the AUDIO clock (= transcript / slide-filename clock) burned
in, so you can judge by eye whether speech, gestures and whiteboard drawing
line up.

--offset shifts the video: a frame at video time v is shown at audio time
v + offset. Try 0 first; if things happen on screen too early, try a positive
offset (e.g. 24 = cameras started 24 s after the audio).

Needs ffmpeg on PATH (conda install -c conda-forge ffmpeg).

Usage:
    python scripts/make_av_check.py --meeting ES2002a
    python scripts/make_av_check.py --meeting ES2002a --offset 24
"""

import argparse
import subprocess
from pathlib import Path


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--meeting", default="ES2002a")
    p.add_argument("--offset", type=float, default=0.0,
                   help="seconds to delay the video relative to the audio")
    p.add_argument("--data", type=Path, default=Path("data/ami/meetings"))
    p.add_argument("--out", type=Path, default=Path("data/av_check"))
    args = p.parse_args()

    m = args.data / args.meeting
    corner = m / "video" / f"{args.meeting}.Corner.avi"
    overhead = m / "video" / f"{args.meeting}.Overhead.avi"
    audio = m / "audio" / f"{args.meeting}.Mix-Headset.wav"
    args.out.mkdir(parents=True, exist_ok=True)
    out = args.out / f"{args.meeting}_offset{args.offset:+g}.mp4"

    label = (f"drawtext=text='audio t = %{{pts\\:hms}}   (video offset {args.offset:+g} s)':"
             "x=8:y=8:fontsize=18:fontcolor=white:box=1:boxcolor=black@0.6")
    if args.offset >= 0:   # video starts later: hold its first frame for `offset` s
        shift = f"tpad=start_duration={args.offset}:start_mode=clone"
    else:                  # video starts earlier: drop its first |offset| s
        shift = f"trim=start={-args.offset},setpts=PTS-STARTPTS"
    filt = (f"[0:v]{shift}[c];[1:v]{shift}[o];"
            "[c][o]hstack=inputs=2,pad=iw:ih+40:0:40:black,"
            # hold the last frame so the video runs as long as the audio
            f"tpad=stop_mode=clone:stop_duration=120,{label}[v]")
    cmd = ["ffmpeg", "-v", "error", "-stats", "-y",
           "-i", str(corner), "-i", str(overhead), "-i", str(audio),
           "-filter_complex", filt, "-map", "[v]", "-map", "2:a",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "28",
           "-c:a", "aac", "-b:a", "96k", "-shortest", str(out)]
    print("Building", out)
    subprocess.run(cmd, check=True)
    print("Done:", out.resolve())


if __name__ == "__main__":
    main()
