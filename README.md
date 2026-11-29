# Cadillac F1 – AI Aero technical exercise

Resolving deictic references ("this one", "that bit there") in engineering-style
meetings, using the AMI Meeting Corpus (scenario series ES2002a–d).

Working notes for every stage: `notes/` · hand labels: `labels/`.

## Setup (Windows, Anaconda)

Run these in an **Anaconda Prompt**, from the project folder.

```bat
:: 1. Separate environment so WhisperX's pinned packages don't touch anything else
conda create -n cadillac python=3.11 -y
conda activate cadillac

:: 2. ffmpeg (needed to read audio)
conda install -c conda-forge ffmpeg -y

:: 3. Tesseract (OCR engine), then the Python packages at the versions used here
conda install -c conda-forge tesseract -y
pip install -r requirements.txt

:: 4. Check it imports
python -c "import whisperx, easyocr, torch; print('ok', torch.__version__)"
```

**Without conda:** install [ffmpeg](https://ffmpeg.org/download.html) and
[Tesseract](https://github.com/tesseract-ocr/tesseract) yourself (they aren't Python
packages) and make sure both are on your PATH, then, in a Python 3.11 virtual environment:

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

`requirements.txt` pins the packages the scripts use, at the versions this project was run
with (Python 3.11.18, CPU PyTorch 2.8.0). `requirements-full.txt` is the complete snapshot
of that environment, for an exact reproduction: `pip install -r requirements-full.txt`.

Runs on CPU. WhisperX's speech recognition uses CTranslate2, which only
supports NVIDIA GPUs, so an AMD GPU is not used. On an NVIDIA machine,
install the CUDA build of torch before step 3:
`pip install torch==2.8.0 torchvision==0.23.0 torchaudio==2.8.0 --index-url https://download.pytorch.org/whl/cu128`

Every new terminal: `conda activate cadillac` before running anything.

### Hugging Face token (speaker diarisation)

1. Create a free account, then a **read** token at <https://huggingface.co/settings/tokens>.
2. Accept the terms on <https://huggingface.co/pyannote/speaker-diarization-community-1>.
3. Create a file called `.env` in the project folder containing `HF_TOKEN=hf_yourtoken`.
   `.env` is git-ignored, so the token is never committed.

## Running it

```bat
python scripts\download_data.py              :: AMI audio, slides, annotations -> data\ami (re-run to resume)
python scripts\run_pipeline.py --status      :: where am I up to? (runs nothing)
python scripts\run_pipeline.py               :: run every stage that isn't done yet
```

`run_pipeline.py` checks each stage's outputs, runs only what's missing, and ends with a
checklist:

```
  ✓  1  data            done       4/4 meetings' audio
  ✓  2  reference       done       skipped (outputs exist)
  ✓  3  transcribe      done       skipped (outputs exist)
  ✗  4  wer             to do      4 output(s) missing
  ...
```

| # | Stage | Script | Output |
|---|---|---|---|
| 1 | data | `download_data.py` | `data/ami/` |
| 2 | reference | `build_reference.py` – merge AMI's 4 per-speaker files | `data/reference/` |
| 3 | transcribe | `transcribe.py` – WhisperX + pyannote (diarisation reused across models) | `outputs/transcripts/<model>/` |
| 4 | wer | `compare.py` – time-blocked alignment, WER, auto-C0 tags, wrong-speaker rate | `outputs/comparison/<model>/` |
| 5 | der | `score_der.py` – diarisation error rate | `outputs/diarisation/` |
| 6 | slide groups | `slide_manifest.py` – 101 captures → 45 distinct screens | `outputs/slides/slide_groups.csv` |
| 7 | ocr | `run_ocr.py` – EasyOCR (Tesseract optional) | `outputs/slides/ocr/` |
| 8 | screen types | `classify_screens.py` – zero-shot CLIP slide / screenshot / blank | `outputs/slides/screen_types_clip.csv` |
| 9 | timeline | `build_timeline.py` – screens + whiteboard on the audio clock, linked to every segment and word, vague-word flag | `outputs/timeline/<meeting>/` |
| 10 | timeline chart | `plot_timeline.py` | `notes/figures/timeline_overview.png` |
| 11 | task 3 scoring | `score_deixis.py`, `resolve_deixis.py`, `plot_flags.py` | `outputs/deixis/`, `notes/figures/` |

Options: `--meetings ES2002a`, `--model small`, `--force timeline` (redo a stage),
`--dry-run`, `--type-source labels` (use the hand-checked screen types instead of CLIP),
`--data <folder>` (any folder laid out as `<meeting>/audio/<meeting>.Mix-Headset.wav`,
`<meeting>/slidesBackUp/*.jpg`, `<meeting>/whiteboard/`). Stages 2, 4, 5 and 11 need the AMI
reference or hand labels and are skipped (n/a) for meetings without them.

Settings that matter: slide offset 0 s and whiteboard offset −20.2 s (`build_timeline.py
--slide-offset / --whiteboard-offset`, see `notes/Timeline and synchronisation.md`); vague
words in `config/vague_terms.json`.

## Other scripts

| Script | What it does |
|---|---|
| `scripts/explore_reference.py` | Summary statistics of the reference transcripts |
| `scripts/plot_asr.py` | WER (with / without auto-C0) vs processing speed, one point per model |
| `scripts/make_av_check.py` | Side-by-side Corner/Overhead video with meeting audio and clock, for sync checks |
| `scripts/score_ocr.py`, `plot_ocr.py` | OCR CER / WER / recall / precision against hand-typed slide text, charts |
| `scripts/screen_sheet.py` | Picture sheet of each meeting's screens with group IDs |
| `scripts/make_label_page.py` | Task 3 labelling page (playback, scrolling transcript, current screen, label form, CSV export) |
| `scripts/labels_io.py` | Reads the hand-label CSVs (tolerates editor column padding) |

## Hand labels

- `labels/deixis/ES2002{b,c,d}_labels.csv` – 43 references found by watching the meetings
  (all labels are my own; no model proposed candidates), with `watched_spans.json`.
- `labels/screen_types.csv` – screen type for all 45 distinct screens (drafted, then checked).
- `labels/ocr/` – hand-typed text for 12 randomly sampled screens.

## Data

Data is not included in this repo. Files used, from the
[AMI Meeting Corpus](https://groups.inf.ed.ac.uk/ami/corpus/) (CC BY 4.0):

- AMI manual annotations v1.6.2 (`words/`, `segments/`, `corpusResources/`)
- `ES2002{a,b,c,d}/audio/ES2002x.Mix-Headset.wav`
- `ES2002{a,b,c,d}/slidesBackUp/`, `whiteboard/`, `pens/`, `shared-doc/`
- Optional: `ES2002{a,b,c,d}/video/ES2002x.Corner.avi`, `ES2002x.Overhead.avi` (sync checks only)
