# Initial WhisperX comparison

## Run 1 – WhisperX `small`, ES2002a (25 Nov 2026)

### Setup

| Setting     | Value                                                                                                |
| ----------- | ---------------------------------------------------------------------------------------------------- |
| Model       | WhisperX `small`, int8, batch 4                                                                      |
| Diarisation | pyannote `speaker-diarization-community-1`, speaker count not given                                  |
| Hardware    | AMD Ryzen (Family 25 Model 68), 16 threads, CPU only (AMD GPU not usable – CTranslate2 is CUDA-only) |
| Audio       | `ES2002a.Mix-Headset.wav`, 1272.6 s (21.2 min)                                                       |
| Versions    | torch 2.8.0+cpu, Python 3.11.18                                                                      |

### Time taken

| Stage                                         | Seconds | Share               |
| --------------------------------------------- | ------- | ------------------- |
| Model load (one-off, includes first download) | 252     | –                   |
| Transcribe                                    | 141     | 19 %                |
| Align                                         | 72      | 10 %                |
| Diarise                                       | 526     | 71 %                |
| **Total (excl. load)**                        | **738** | **0.58× real time** |

Diarisation, not transcription, is the bottleneck on CPU.

### Output

- 46 chunks from transcription → 213 sentence segments after alignment, 2,094 words.
- pyannote found 4 speakers (correct, without being told).
- 17 / 213 segments contain words assigned to more than one speaker.

### WER (`scripts/compare.py`)

| Measure                                      | Value                   |
| -------------------------------------------- | ----------------------- |
| Reference words (span 50.4–1109.5 s)         | 2,623 (normalised)      |
| ASR words inside reference span              | 2,065                   |
| ASR words outside reference span             | 41 (not counted in WER) |
| Substitutions / Deletions / Additions        | 133 / 587 / 29          |
| Number-format matches ("25" = "twenty five") | 23                      |
| **WER**                                      | **28.6 %**              |
| **WER excluding automatic C0**               | **20.7 %**              |

Automatic C0 tags: filler 157, truncated 43, spelling 5 (+ outside_reference 41).
Ungraded errors left for hand grading: 544.

### Speaker attribution

Model labels mapped one-to-one to the reference person they share the most aligned words with:

| Model label | Reference speaker            |
| ----------- | ---------------------------- |
| SPEAKER_00  | MEE006 (Industrial Designer) |
| SPEAKER_01  | MEE007 (User Interface)      |
| SPEAKER_02  | MEE008 (Marketing)           |
| SPEAKER_03  | FEE005 (Project Manager)     |

Wrong speaker (SPK) on **45 of 2,036 aligned words (2.2 %)**. Counted separately from WER.

### First observations

- Deletions dominate (587 of 749 errors). Fillers explain 157; most of the rest are runs of
  dropped speech where several people talk at once – e.g. ~135–145 s, Whisper skips
  ~10 s of three-way crosstalk ("about what the project is… Designing… a remote control…
  That's about it…"). 21 runs of 6+ consecutive deletions cover 254 words.
- Most-deleted non-filler words: "yeah" 43, "okay" 17 – short backchannels.
- 12 blocks are reference-only (Whisper produced nothing); 0 are ASR-only inside the reference span.

### Grading

_To do – hand grade a sample from `outputs/comparison/small/ES2002a.errors.csv`._

### Known limitations of the comparison

- Number words: "1250" → "twelve fifty" (price style); "€12.50" would become
  "twelve point five zero euros" (not seen in ES2002a yet).
- Compound splits ("kick-off" vs "kickoff") and contractions ("gonna" vs "going to")
  are not auto-graded – they show up as SUB + ADD/DEL and need a human.
- Overlapping reference speakers inside a block are ordered by utterance, so
  interleaved crosstalk can add a few errors on top of genuine misses.
