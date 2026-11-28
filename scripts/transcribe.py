"""Transcribe AMI meeting audio with WhisperX (ASR + word alignment + diarisation).

For each meeting this writes, to outputs/transcripts/<model>/:
  <m>.raw.json       WhisperX's own output, untouched (for inspection)
  <m>.segments.csv   segment_id, start, end, speaker, text      (same columns as
  <m>.words.csv      start, end, speaker, word, segment_id, score  data/reference)
  <m>.rttm           diarisation turns, for DER scoring
  <m>.run.json       settings, versions, audio length and time taken per stage

Speakers come out as anonymous labels (SPEAKER_00 ...). Mapping them to AMI
IDs is done at scoring time, by time overlap.

Needs a Hugging Face read token for the pyannote diarisation model, either in
the HF_TOKEN environment variable or in a .env file (HF_TOKEN=hf_...).

Usage:
    python scripts/transcribe.py --meetings ES2002a
    python scripts/transcribe.py --meetings ES2002a --model small
    python scripts/transcribe.py --device cpu                 # all four meetings
    python scripts/transcribe.py --meetings ES2002a --no-diarize
"""

import argparse
import csv
import gc
import inspect
import json
import os
import platform
import time
from pathlib import Path

SAMPLE_RATE = 16000  # whisperx.load_audio always resamples to 16 kHz


def load_hf_token() -> str | None:
    if os.environ.get("HF_TOKEN"):
        return os.environ["HF_TOKEN"]
    env = Path(".env")
    if env.exists():
        for line in env.read_text().splitlines():
            key, _, value = line.partition("=")
            if key.strip() == "HF_TOKEN":
                return value.strip().strip('"').strip("'")
    return None


def free_gpu() -> None:
    import torch
    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()


def make_diarizer(token: str, device: str):
    """Build the diarisation pipeline across WhisperX API versions."""
    try:
        from whisperx.diarize import DiarizationPipeline
    except ImportError:
        from whisperx import DiarizationPipeline
    params = inspect.signature(DiarizationPipeline.__init__).parameters
    key = "token" if "token" in params else "use_auth_token"
    return DiarizationPipeline(**{key: token}, device=device)


def find_cached_diarization(root: Path, model: str, meeting: str,
                            num_speakers: int | None):
    """Reuse a diarisation from another model's run of the same meeting.

    pyannote only sees the audio, so its output doesn't depend on the ASR
    model (confirmed: small and large-v3-turbo RTTMs were byte-identical).
    Only reuses a run made with the same --num-speakers setting.
    Returns (rows, {"model", "seconds"}) or None.
    """
    for run_json in sorted(root.glob(f"*/{meeting}.run.json")):
        src = run_json.parent.name
        rttm = run_json.parent / f"{meeting}.rttm"
        if src == model or not rttm.exists():
            continue
        info = json.loads(run_json.read_text())
        secs = info.get("stage_seconds", {}).get("diarize")
        if secs is None or info.get("num_speakers") != num_speakers:
            continue  # itself a reused run, or different speaker setting
        rows = []
        for line in rttm.read_text().splitlines():
            f = line.split()
            start, dur = float(f[3]), float(f[4])
            rows.append({"start": start, "end": start + dur, "speaker": f[7]})
        return rows, {"model": src, "seconds": secs}
    return None


def to_rows(result: dict, meeting: str) -> tuple[list[dict], list[dict]]:
    """Flatten WhisperX output into our segment and word tables."""
    segments, words = [], []
    for i, seg in enumerate(result["segments"]):
        seg_id = f"{meeting}.asr.{i}"
        segments.append({
            "segment_id": seg_id,
            "start": seg.get("start"),
            "end": seg.get("end"),
            "speaker": seg.get("speaker", ""),
            "text": seg.get("text", "").strip(),
        })
        for w in seg.get("words", []):
            # Words the aligner can't place (often digits like "40") have no times.
            words.append({
                "start": w.get("start"),
                "end": w.get("end"),
                "speaker": w.get("speaker", seg.get("speaker", "")),
                "word": w.get("word", "").strip(),
                "segment_id": seg_id,
                "score": w.get("score"),
            })
    return segments, words


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow({k: (f"{v:.3f}" if isinstance(v, float) else ("" if v is None else v))
                        for k, v in r.items()})


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--meetings", nargs="+",
                   default=["ES2002a", "ES2002b", "ES2002c", "ES2002d"])
    p.add_argument("--audio-dir", type=Path, default=Path("data/ami/meetings"))
    p.add_argument("--out", type=Path, default=Path("outputs/transcripts"))
    p.add_argument("--model", default="large-v3-turbo",
                   help="tiny, base, small, medium, large-v3, large-v3-turbo (default)")
    p.add_argument("--device", default="auto", choices=["auto", "cuda", "cpu"])
    p.add_argument("--compute-type", default="auto",
                   help="float16 / int8_float16 / int8 (default: float16 on GPU, int8 on CPU)")
    p.add_argument("--batch-size", type=int, default=None,
                   help="ASR batch size (default 16 on GPU, 4 on CPU; lower if out of memory)")
    p.add_argument("--threads", type=int, default=os.cpu_count(),
                   help="CPU threads for ASR (default: all cores; WhisperX's own default is 4)")
    p.add_argument("--no-diarize", action="store_true")
    p.add_argument("--fresh-diarization", action="store_true",
                   help="always run pyannote, even if another model's run of this meeting "
                        "already has a diarisation to reuse")
    p.add_argument("--num-speakers", type=int, default=None,
                   help="tell pyannote the exact speaker count (uses oracle knowledge; "
                        "off by default)")
    args = p.parse_args()

    import torch
    import whisperx

    device = ("cuda" if torch.cuda.is_available() else "cpu") if args.device == "auto" else args.device
    compute_type = args.compute_type if args.compute_type != "auto" else (
        "float16" if device == "cuda" else "int8")
    batch_size = args.batch_size or (16 if device == "cuda" else 4)
    gpu = torch.cuda.get_device_name(0) if device == "cuda" else None
    print(f"Device: {device}{f' ({gpu})' if gpu else f', {args.threads} threads'}, "
          f"model {args.model}, {compute_type}, batch {batch_size}")
    if device == "cpu":
        torch.set_num_threads(args.threads)  # alignment + pyannote run on torch

    out_dir = args.out / args.model
    out_dir.mkdir(parents=True, exist_ok=True)

    # Load models once and reuse across meetings.
    t = time.perf_counter()
    load_kw = {}
    if "threads" in inspect.signature(whisperx.load_model).parameters:
        load_kw["threads"] = args.threads
    asr = whisperx.load_model(args.model, device, compute_type=compute_type,
                              language="en", **load_kw)
    align_model, align_meta = whisperx.load_align_model(language_code="en", device=device)
    load_time = time.perf_counter() - t
    print(f"Models loaded in {load_time:.0f}s")
    diarizer = None  # loaded on first meeting that needs a fresh diarisation

    for m in args.meetings:
        wav = args.audio_dir / m / "audio" / f"{m}.Mix-Headset.wav"
        if not wav.exists():
            print(f"\n{m}: no audio at {wav}, skipping")
            continue
        print(f"\n{m}")
        timings = {}
        audio = whisperx.load_audio(str(wav))
        duration = len(audio) / SAMPLE_RATE

        t = time.perf_counter()
        result = asr.transcribe(audio, batch_size=batch_size, language="en")
        timings["transcribe"] = time.perf_counter() - t
        print(f"  transcribe  {timings['transcribe']:.0f}s  ({len(result['segments'])} segments)")
        free_gpu()

        t = time.perf_counter()
        result = whisperx.align(result["segments"], align_model, align_meta, audio, device,
                                return_char_alignments=False)
        timings["align"] = time.perf_counter() - t
        print(f"  align       {timings['align']:.0f}s")
        free_gpu()

        diar_rows, reused = [], None
        if not args.no_diarize:
            import pandas as pd
            cached = None if args.fresh_diarization else find_cached_diarization(
                args.out, args.model, m, args.num_speakers)
            t = time.perf_counter()
            if cached:
                diar_rows, reused = cached
                diar = pd.DataFrame(diar_rows)
                print(f"  diarize     reused from {reused['model']} "
                      f"(originally {reused['seconds']:.0f}s)")
            else:
                if diarizer is None:
                    token = load_hf_token()
                    if not token:
                        raise SystemExit("No HF_TOKEN found (env var or .env). "
                                         "Add one, or run with --no-diarize.")
                    diarizer = make_diarizer(token, device)
                kw = {"num_speakers": args.num_speakers} if args.num_speakers else {}
                diar = diarizer(audio, **kw)
                diar_rows = diar[["start", "end", "speaker"]].to_dict("records")
            result = whisperx.assign_word_speakers(diar, result)
            timings["assign_speakers" if cached else "diarize"] = time.perf_counter() - t
            n_spk = len({r["speaker"] for r in diar_rows})
            if not cached:
                print(f"  diarize     {timings['diarize']:.0f}s  ({n_spk} speakers found)")
            free_gpu()

        segments, words = to_rows(result, m)
        (out_dir / f"{m}.raw.json").write_text(json.dumps(result, indent=1, default=float))
        write_csv(out_dir / f"{m}.segments.csv", segments,
                  ["segment_id", "start", "end", "speaker", "text"])
        write_csv(out_dir / f"{m}.words.csv", words,
                  ["start", "end", "speaker", "word", "segment_id", "score"])
        if diar_rows:
            with open(out_dir / f"{m}.rttm", "w", newline="\n") as f:
                for r in diar_rows:
                    f.write(f"SPEAKER {m} 1 {r['start']:.3f} {r['end'] - r['start']:.3f} "
                            f"<NA> <NA> {r['speaker']} <NA> <NA>\n")

        total = sum(timings.values())
        # Full-pipeline time as if diarisation had been run fresh (for fair comparison).
        full = total + (reused["seconds"] if reused else 0)
        run = {
            "meeting": m, "model": args.model, "device": device, "gpu": gpu,
            "compute_type": compute_type, "batch_size": batch_size,
            "threads": args.threads if device == "cpu" else None,
            "cpu": platform.processor(),
            "diarize": not args.no_diarize, "num_speakers": args.num_speakers,
            "diarize_reused_from": reused["model"] if reused else None,
            "diarize_seconds_original": round(reused["seconds"], 1) if reused else None,
            "audio_seconds": round(duration, 2), "model_load_seconds": round(load_time, 1),
            "stage_seconds": {k: round(v, 1) for k, v in timings.items()},
            "total_seconds": round(total, 1),
            "realtime_factor": round(total / duration, 3),
            "full_pipeline_seconds": round(full, 1),
            "realtime_factor_full_pipeline": round(full / duration, 3),
            "versions": {"whisperx": getattr(whisperx, "__version__", "unknown"),
                         "torch": torch.__version__, "python": platform.python_version()},
        }
        (out_dir / f"{m}.run.json").write_text(json.dumps(run, indent=2))
        print(f"  {duration / 60:.1f} min of audio in {total:.0f}s "
              f"({run['realtime_factor']:.2f}x real time) -> {out_dir}")


if __name__ == "__main__":
    main()
