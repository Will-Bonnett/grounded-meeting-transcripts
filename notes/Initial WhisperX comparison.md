# Initial WhisperX comparison

## Run 1 – WhisperX `small`, ES2002a (25 Nov 2026)

### Setup
| Setting | Value |
|---|---|
| Model | WhisperX `small`, int8, batch 4 |
| Diarisation | pyannote `speaker-diarization-community-1`, speaker count not given |
| Hardware | AMD Ryzen (Family 25 Model 68), 16 threads, CPU only (AMD GPU not usable – CTranslate2 is CUDA-only) |
| Audio | `ES2002a.Mix-Headset.wav`, 1272.6 s (21.2 min) |
| Versions | torch 2.8.0+cpu, Python 3.11.18 |

### Time taken
| Stage | Seconds | Share |
|---|---|---|
| Model load (one-off, includes first download) | 252 | – |
| Transcribe | 141 | 19 % |
| Align | 72 | 10 % |
| Diarise | 526 | 71 % |
| **Total (excl. load)** | **738** | **0.58× real time** |

Diarisation, not transcription, is the bottleneck on CPU.

### Output
- 46 chunks from transcription → 213 sentence segments after alignment, 2,094 words.
- pyannote found 4 speakers (correct, without being told).
- 17 / 213 segments contain words assigned to more than one speaker.

### WER (`scripts/compare.py`)
| Measure | Value |
|---|---|
| Reference words (span 50.4–1109.5 s) | 2,623 (normalised) |
| ASR words inside reference span | 2,065 |
| ASR words outside reference span | 41 (not counted in WER) |
| Substitutions / Deletions / Additions | 133 / 587 / 29 |
| Number-format matches ("25" = "twenty five") | 23 |
| **WER** | **28.6 %** |
| **WER excluding automatic C0** | **20.7 %** |

Automatic C0 tags: filler 157, truncated 43, spelling 5 (+ outside_reference 41).
Ungraded errors left for hand grading: 544.

### Speaker attribution
Model labels mapped one-to-one to the reference person they share the most aligned words with:

| Model label | Reference speaker |
|---|---|
| SPEAKER_00 | MEE006 (Industrial Designer) |
| SPEAKER_01 | MEE007 (User Interface) |
| SPEAKER_02 | MEE008 (Marketing) |
| SPEAKER_03 | FEE005 (Project Manager) |

Wrong speaker (SPK) on **45 of 2,036 aligned words (2.2 %)**. Counted separately from WER.

### First observations
- Deletions dominate (587 of 749 errors). Fillers explain 157; most of the rest are runs of
  dropped speech where several people talk at once – e.g. ~135–145 s, Whisper skips
  ~10 s of three-way crosstalk ("about what the project is… Designing… a remote control…
  That's about it…"). 21 runs of 6+ consecutive deletions cover 254 words.
- Most-deleted non-filler words: "yeah" 43, "okay" 17 – short backchannels.
- 12 blocks are reference-only (Whisper produced nothing); 0 are ASR-only inside the reference span.

### Grading
Put on hold (Session 2): diminishing returns for the time budget. Automatic C0 tags kept;
manual C1/C2 grading moved to "tried and dropped / would do with more time".

## Run 2 – WhisperX `large-v3-turbo`, ES2002a (26 Nov 2026)

Same settings, hardware and diarisation as Run 1. The diarisation output (`.rttm`) is
byte-for-byte identical to Run 1 – pyannote doesn't depend on the ASR model, so it can be
cached and reused for further model runs.

### Time taken
| Stage | small | large-v3-turbo |
|---|---|---|
| Model load (incl. first download) | 252 s | 622 s |
| Transcribe | 141 s | 505 s |
| Align | 72 s | 62 s |
| Diarise | 526 s | 541 s |
| **Total (excl. load)** | **738 s (0.58× RT)** | **1108 s (0.87× RT)** |

### Results side by side
| Measure | small | large-v3-turbo |
|---|---|---|
| ASR words in reference span | 2,065 | 2,154 |
| ASR words outside span | 41 | 50 |
| Substitutions | 133 | 114 |
| Deletions | 587 | 507 |
| Additions | 29 | 38 |
| Number-format matches | 23 | 26 |
| **WER** | **28.6 %** | **25.1 %** |
| **WER excl. auto-C0** | **20.7 %** | **18.0 %** |
| Wrong speaker (aligned words) | 2.2 % (45 / 2,036) | 2.3 % (48 / 2,116) |
| Fillers written by the model | 1 | 14 |
| Runs of 6+ consecutive deletions | 21 (254 words) | 18 (201 words) |

- Turbo cuts WER by 3.5 points, mostly fewer deletions (−80): fewer dropped passages and a few more fillers kept.
- Transcription is 3.6× slower; end-to-end only 1.5× slower because diarisation dominates.
- Speaker attribution is unchanged – same diarisation, so differences come only from word timing.
- Most common real substitution in both: "gonna" → "going to" (8–9 times) – a contraction, arguably C0.

## Run 3 – WhisperX `medium`, ES2002a (26 Nov 2026)

Same settings and hardware. Diarisation **reused** from the large-v3-turbo run
(`scripts/transcribe.py` now does this automatically, since pyannote's output doesn't
depend on the ASR model); its original 541 s is added back for the full-pipeline figure
so all three models are compared on the same footing.

### All three models

![WER vs processing speed](figures/asr_wer_vs_speed_ES2002a.png)

| Measure | small | medium | large-v3-turbo |
|---|---|---|---|
| Transcribe | 141 s | 460 s | 505 s |
| Align | 72 s | 72 s | 62 s |
| Diarise | 526 s | (541 s, reused) | 541 s |
| **Full pipeline** | **738 s (0.58×)** | **1072 s (0.84×)** | **1108 s (0.87×)** |
| Model load (one-off, incl. download) | 252 s | 428 s | 622 s |
| Substitutions / Deletions / Additions | 133 / 587 / 29 | 122 / 529 / 27 | 114 / 507 / 38 |
| **WER** | **28.6 %** | **25.9 %** | **25.1 %** |
| **WER excl. auto-C0** | **20.7 %** | **18.1 %** | **18.0 %** |
| Wrong speaker (aligned words) | 2.2 % | 2.1 % | 2.3 % |

### Observations
- **large-v3-turbo beats medium on both axes that matter.** It is only 4 % slower end to
  end (transcription 505 s vs 460 s) and 0.8 points more accurate. Turbo is a large-v3
  encoder with a cut-down decoder, so it runs at roughly medium's cost.
- **The only real speed saving is small**, at a cost of ~3 WER points (~90 more errors on
  this meeting).
- **Excluding the automatic C0s, medium and turbo are level** (18.1 % vs 18.0 %): turbo's
  headline advantage is mostly in the C0 categories, e.g. keeping more fillers.
- **Diarisation dominates the CPU budget** (49–71 % of the full pipeline), so a faster ASR
  model barely changes total time. Reusing diarisation across models was the bigger saving.
- **Speaker attribution is unaffected by model choice** (2.1–2.3 %) – same diarisation;
  differences come only from word timing.
- **Choice for the pipeline: large-v3-turbo.**
- Caveat: one meeting, ~2,600 reference words. A 0.8-point gap is 19 words (678 vs 659 errors) – plausible
  noise; the small vs large gap (~3.5 points) is the robust finding.

### Known limitations of the comparison
- Number words: "1250" → "twelve fifty" (price style); "€12.50" would become
  "twelve point five zero euros" (not seen in ES2002a yet).
- Compound splits ("kick-off" vs "kickoff") and contractions ("gonna" vs "going to")
  are not auto-graded – they show up as SUB + ADD/DEL and need a human.
- Overlapping reference speakers inside a block are ordered by utterance, so
  interleaved crosstalk can add a few errors on top of genuine misses.
