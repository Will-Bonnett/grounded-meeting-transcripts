# Reference transcript findings (ES2002a–d)

Source: AMI manual annotations v1.6.2, `words/` and `corpusResources/meetings.xml`.
Reproduce with `python scripts/explore_reference.py data/ami/annotations`.

## Format

- One file per speaker per meeting: `words/ES2002a.A.words.xml` … `.D.`. Speaker = file, not a field on each line.
- Each `<w>` has `starttime` / `endtime` (seconds). Every spoken word in ES2002 has times (0 missing, 0 zero-length).
- Punctuation is its own token with `punc="true"` – must be dropped before WER.
- Other elements: `<vocalsound>` (laugh/cough/other, 420), `<disfmarker>` (461), `<gap>` (40). Not words – drop.
- `trunc="true"` marks cut-off words ("lo", "u", "y") – ~350 across the series. Whisper will usually skip or complete them → inflates WER unless handled.
- `segments/` groups words into utterances (transcriber start/end + word id range).

## Numbers per meeting

| Meeting | Words | Speech span          | Fillers | Words overlapping another speaker |
| ------- | ----- | -------------------- | ------- | --------------------------------- |
| ES2002a | 2,600 | 50–1109 s (17.7 min) | 6.0 %   | 17.7 %                            |
| ES2002b | 6,993 | 15–2166 s (35.9 min) | 5.7 %   | 18.5 %                            |
| ES2002c | 7,774 | 0–2406 s (40.1 min)  | 4.8 %   | 16.3 %                            |
| ES2002d | 7,722 | 2–2401 s (40.0 min)  | 5.3 %   | 24.1 %                            |

## Things that will bite (candidate "surprises")

1. **Fillers are transcribed.** "um" alone is 700 tokens across the series; with uh / mm-hmm / mm etc. ~5–6 % of all words. Whisper tends to drop these → report WER with and without fillers.
2. **Speaker letters are not stable across meetings.** In ES2002a–c, C = User Interface (MEE007) and D = Marketing (MEE008). In ES2002d they swap: D = UI, C = Marketing. Same people, different letters. Anything that tracks speakers across meetings must use `global_name`, not the letter.
3. **Heavy overlap.** 16–24 % of words are spoken while another speaker is also talking. Diarisation models that assign one speaker at a time will lose these; DER will be hurt most in ES2002d.
4. **Normalisation mismatches with Whisper output:**
   - No digits anywhere – numbers are spelled out ("forty-ish"). Whisper writes "40", "25 euros".
   - Spelled acronyms written as `T_V_`, `L_C_D_`, `D_V_D_`, `T_V_'s` → must map to "tv", "lcd".
   - British spelling ("colour") vs Whisper's frequent US spelling.
   - Hyphenation ("kick-off", "mm-hmm") – split or join consistently on both sides.
5. **Metadata duration ≠ transcribed span.** ES2002a is listed as 1242 s but speech ends at 1109 s; ES2002d listed as 2701 s, speech ends at 2401 s. Check against actual audio length once downloaded – may mean untranscribed audio at the end (Whisper would produce "insertions" there).
6. **ES2002a is short and lopsided** – B (Project Manager) + D speak 88 % of words; C says only 82 words. Fine for a first test, but diarisation scores on it won't generalise.

## Speakers (same four people throughout)

| Global ID | Role                | Letter a–c | Letter d |
| --------- | ------------------- | ---------- | -------- |
| FEE005    | Project Manager     | B          | B        |
| MEE006    | Industrial Designer | A          | A        |
| MEE007    | User Interface      | C          | **D**    |
| MEE008    | Marketing Expert    | D          | **C**    |

## Deictic word counts (raw, before any filtering)

"that" 491, "it" 454, "this" 173, "one" 115, "there" 85, "here" 53, "these" 34, "those" 21. Plenty of candidates for Task 3, though most "it"/"that" will be non-visual.
