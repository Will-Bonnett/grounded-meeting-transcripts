# Task 3 – labelling plan

## Detection rule (human)
> A phrase where the speaker refers to something present in the meeting, on screen,
> on the whiteboard, or physically in the room, that the transcript alone doesn't identify.

| Example | Decision |
|---|---|
| "this one here" (pen at the whiteboard) | In |
| "that one's prog" (button on a shown image) | In |
| "that idea you mentioned" | Out – the transcript identifies it |
| "this meeting", "this week" | Out – named |
| "something like that" (figure of speech) | Out |
| Can't tell what it refers to | In, confidence 1, with a note |

## How candidates are found
Watching the meeting with the transcript alongside (`labelling/<meeting>.html`, built by
`scripts/make_label_page.py`), noting every phrase that meets the rule. Chosen over
reviewing machine-generated candidates because:
- context (tone, who is moving, what came before) is needed to judge a reference;
- labels found independently of any detector let the detector be scored for what it
  **misses** as well as what it gets wrong – labelling only a detector's candidates
  can't measure misses.
The automatic detector (glossary of patterns) is built and run only after labelling.

## Scope
- ES2002c in full (most screen coverage, presentations, whiteboard, prototypes).
- ES2002b first ~11 min (web-browser presentation) and ES2002a from 13.5 min if more are
  needed. Include some references during "no capture" stretches.
- Target 30–60 labels (brief).

## Columns
Hand-filled: time, speaker, utterance, trigger, refers_to, category (left blank until
groups emerge from the data), confidence (1–3), pass, notes.
Filled automatically by the page (not judged by hand): screen group/file and type at that
moment, slide offset used, whiteboard drawing yes/no, transcript source.

## Self-consistency
Next day, re-label ~10 items without looking at pass 1 (pass = 2), compare.
