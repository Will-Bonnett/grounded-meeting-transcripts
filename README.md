# Cadillac F1 – AI Aero technical exercise

Resolving deictic references ("this one", "that bit there") in engineering-style
meetings, using the AMI Meeting Corpus (scenario series ES2002a–d).

## Setup (Windows, Anaconda)

Run these in an **Anaconda Prompt**, from the project folder.

```bat
:: 1. Separate environment so WhisperX's pinned packages don't touch anything else
conda create -n cadillac python=3.11 -y
conda activate cadillac

:: 2. ffmpeg (needed to read audio)
conda install -c conda-forge ffmpeg -y

:: 3. WhisperX (pulls in CPU PyTorch 2.8 on Windows)
pip install whisperx

:: 4. Check it imports
python -c "import whisperx, torch; print('ok', torch.__version__)"
```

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

## Pipeline

```bat
python scripts\download_data.py        :: AMI audio, slides, annotations -> data\ami
python scripts\build_reference.py      :: merge 4 speaker files -> data\reference
python scripts\transcribe.py --meetings ES2002a   :: WhisperX -> outputs\transcripts
python scripts\compare.py --model small --meetings ES2002a   :: WER -> outputs\comparison
```

| Script | What it does |
|---|---|
| `scripts/download_data.py` | Downloads the AMI files used (re-run to resume) |
| `scripts/explore_reference.py` | Summary statistics of the reference transcripts |
| `scripts/build_reference.py` | One time-ordered reference per meeting (words, utterances, RTTM) |
| `scripts/transcribe.py` | WhisperX ASR + alignment + diarisation, with timings |
| `scripts/compare.py` | Time-blocked alignment against the reference; WER, error list for grading |

## Data

Data is not included in this repo. Files used, from the
[AMI Meeting Corpus](https://groups.inf.ed.ac.uk/ami/corpus/) (CC BY 4.0):

- AMI manual annotations v1.6.2 (`words/`, `segments/`, `corpusResources/`)
- `ES2002{a,b,c,d}/audio/ES2002x.Mix-Headset.wav`
- `ES2002{a,b,c,d}/slidesBackUp/`, `whiteboard/`, `pens/`, `shared-doc/`
