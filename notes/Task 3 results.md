# Task 3 – results so far

Hand labels: `labels/deixis/ES2002{b,c,d}_labels.csv` – all of ES2002b and ES2002c,
ES2002d 6:50–21:00 (`labels/deixis/watched_spans.json`). 43 labelled references,
1 excluded (after the meeting ended) → **42 scored**. Detection rule and plan:
`Task 3 labelling.md`.

## Labelling scheme (DRAFT definitions – edit)
Categories emerged from the labels, not from a starting list.

| Category | n | One-line definition |
|---|---|---|
| On Screen Element | 10 | A specific part of what's projected (an image, a button on it, a spreadsheet row, a table) rather than the screen as a whole. |
| On Screen Slide | 3 | The projected slide or screen as a whole. |
| Whiteboard: Entire Drawing | 2 | The drawing on the whiteboard as a whole. |
| Whiteboard: Element of Drawing | 5 | A specific part or position within a whiteboard drawing. |
| Physical Object | 11 | An object or place in the room – a cable, plug, prototype, camera, where someone is standing. |
| Gesture / Action | 4 | A movement or action the speaker is demonstrating or doing. |
| Recording Set-up | 7 | The meeting's own recording / screen-sharing equipment ("is it working?"). |
| Excluded | 1 | Looked like a reference but falls outside the scored meeting (e.g. after it ended). |

## 1. Detection – brute-force baseline

Flag every *this, that, these, those, here, there, it, one, ones* in the transcript
(`config/vague_terms.json`, flag stored on every word by `scripts/build_timeline.py`,
scored by `scripts/score_deixis.py`, AMI reference transcript, watched stretches only).

| Measure | Value |
|---|---|
| Words flagged | 1,335 |
| …that are part of a labelled reference | 51 → **word precision 3.8 %** |
| Segments flagged / with a reference | 434 / 39 → **segment precision 9.0 %** |
| Labelled references caught | 40 / 42 → **recall 95 %** |

| Word | Flagged | In a reference | Precision |
|---|---|---|---|
| that | 478 | 14 | 2.9 % |
| it | 453 | 8 | 1.8 % |
| this | 127 | 10 | 7.9 % |
| one | 95 | 4 | 4.2 % |
| there | 94 | 2 | 2.1 % |
| **here** | 37 | 11 | **29.7 %** |
| these / those / ones | 51 | 2 | 3.9 % |

![Every brute-force flag against the hand labels](figures/flags_bruteforce.png)

- These words are so common in ordinary speech – pointing back at earlier talk, ideas,
  figures of speech – that on their own they barely indicate a visual reference.
- "here" is ten times more reliable than "that" or "it".
- Hits cluster where something visual is happening (ES2002b slides/browser 5–7 min,
  ES2002c whiteboard 28 and 35–38 min) – supports a "visual mode" detector.
- Misses: "into **the diagram** first" (no vague word, just a noun) and "**somewhere**"
  (a place word not on the list).
- ES2002d 17–21 min: plenty of flags during whiteboard drawing but no references –
  they said aloud what they were drawing, so nothing needed resolving.

## 2. Resolution – "whatever was on screen at that moment"

`scripts/resolve_deixis.py`. The right answer per label comes from `true_screen` (the
screen group they meant, `not found` if never captured, `n/a` otherwise) and the
category (whiteboard categories → the whiteboard).

| What the label refers to | Labels |
|---|---|
| Nothing in the data – physical object 11, recording set-up 7, gesture 4 | 22 |
| The whiteboard | 7 |
| A screen that was captured | 9 |
| A screen that was never captured ("Not Found") | 4 |

**Baseline: 0 / 42 correct.** Why it fails, for every label:

| Reason | Labels |
|---|---|
| No data source (physical object, recording set-up, gesture) | 22 |
| Referent is the whiteboard | 7 |
| Capture late – the right screen appears 1–37 s after the words | 6 |
| Slide never captured | 4 |
| Wrong screen – the right one had been shown earlier | 3 |

More than half the references point at things the data can't see at all; of the 9 on a
captured screen, 6 are let down by the capture running late.

## 3. Improvements (same 42 labels)

| Method | Correct /42 | Correct of the 9 screen labels | Notes |
|---|---|---|---|
| Baseline: screen at that moment | 0 | 0 | |
| Screen 10 / 20 / **30** / 60 s later | 1 / 3 / **4** / 2 | 1 / 3 / 4 / 2 | 60 s overshoots onto the next slide |
| **Next update** – first new capture after the words | 6 | **6** | adapts to the delay (1–37 s here) |
| Next update within 60 s, else current screen | 6 | 6 | handles long-held screens |
| Text match (OCR vs utterance), window 30 s | 1 | 1 | tried, fails – see below |
| Whiteboard check alone | 7 | – | all 7 whiteboard references |
| **Whiteboard check → next update (60 s) → abstain** | **13** | 6 | 14 abstentions, all with nothing to point at |

**Next update.** Captures lag, and a presenter often says "oh, this one" and then moves
to that slide – so the first capture after the words is more often the right one than
the one showing. Fixes both cases a fixed delay couldn't: "that example" (right screen
1 s later – 30 s overshoots) and "this first part here" (37 s later – 30 s falls short).

**Whiteboard check.** You can't refer to a drawing that doesn't exist yet: answer
"whiteboard" only if strokes are already on the board **and** either someone drew in the
last 5 minutes or the sentence mentions the board/drawing ("this board here", "you drew
that"). The second condition stops every later "this" being sent to the board – the
gestures at 35 min aren't caught.

**Abstaining.** If there's no screen now or within 60 s and the whiteboard rule doesn't
apply, answer "can't resolve" rather than guess. All 14 abstentions were references with
nothing in the data to point at.

**Text matching – why it fails.** It picks the nearby screen whose OCR text shares most
words with the utterance. At 5:15 ("that one's perg and that one's prog") it chose the
*Findings* slide (G007), whose text says "Confusing labelling is bad eg PROG/PRG", instead
of the photo of the remotes (G008) being pointed at. Pictures contain no text for OCR, so
text matching finds the slide that is *about* the topic, not the image being *pointed at*.

### Sensitivity: does G012 count?
At ES2002b 6:55 and 7:14 the label says G008 (browser window); G012 is the same two
remotes shown full screen. If either counts (`G008|G012`):

| Method | Strict | G008 or G012 |
|---|---|---|
| Baseline | 0 | 2 |
| 30 s later | 4 | 7 |
| Next update within 60 s, else current | 6 | **9 of 9** |
| Whiteboard → next update → abstain | 13 | 16 |

## Caveats
- Only 9 references are to a captured screen – a strong pattern, not proof.
- "Next update" assumes the right screen is the upcoming one. True for all 9 here
  (every screen reference was made while the capture lagged); it would be wrong when
  someone talks about the slide genuinely on screen just before the presenter moves on.
- The whiteboard thresholds (5 minutes, the drawing words) were chosen looking at these
  same labels, so its numbers are optimistic.
- 22 of 42 references have no data source at all – no screen rule can resolve them.
  That's a recording problem, not a modelling one (→ Task 4).

## Still to do
- Confirm / edit the category definitions above.
- Re-label ~10 items a day later (pass 2) and report self-consistency.
