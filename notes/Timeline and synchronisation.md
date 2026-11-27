# Timeline and synchronisation (ES2002)

Goal: put every source on one clock – the **audio clock** (same as the AMI
transcript and our WhisperX timestamps) – and record each correction explicitly.

## Summary

| Source | Clock | Correction to audio clock | Confidence | Evidence |
|---|---|---|---|---|
| Mix-Headset audio | reference | 0 | – | – |
| Corner / Overhead video | same start as audio | 0 (video simply ends ~24 s earlier) | High | Walk-up to whiteboard matches speech (below) |
| Whiteboard strokes | meeting seconds, lagging | **−20 s** (range 19.5–21.0, 4 checks, no drift) | High | 4 drawers, video vs log |
| Slide captures (file names) | meeting seconds | **Unknown – probably late by 0–50 s** | Low | 3 conflicting anchors (below) |
| Pens | wall clock, whole seconds, series-wide | Not usable | – | Dropped |

## Audio vs video
- Durations: audio 1272.6 s; Corner 1248.3 s; Overhead 1248.1 s. No start-time metadata in either file; AMI's metadata assumes every signal starts at 0.
- AMI's signals page says video was "trimmed or padded to synchronize the first video frame with the first audio sample" (stated for at least one site).
- Check (ES2002a, offset 0, `scripts/make_av_check.py`): Marketing seated at 165 s ("I will go" 166.7 s) → standing 172 s → walking to board 178 s ("This one here, right?" 181.4 s) → at board 192 s (silence 191.7–203.4 s) → drawing 200 s ("A beagle" 203.4 s). Frame strip: `data/av_check/ES2002a_corner_165-200s.png`.
- Tried and dropped: estimating the offset by correlating video motion with audio loudness – correlation ≈ 0.03, no usable peak.

## Whiteboard
Drawing seen in video (= audio clock) vs first logged stroke of each session:

| Person | Visibly drawing | Logged stroke | Delay |
|---|---|---|---|
| 1 | 193 s (3:13) | 213.5 s | 20.5 s |
| 2 | 257 s (4:17) | 276.8 s | 19.8 s |
| 3 | 296 s (4:56) | 315.5 s | 19.5 s |
| 4 | 363 s (6:03) | 384.0 s | 21.0 s |

Constant ~20.2 s, no drift over 3 min. Contradicts AMI's documentation, which says the
whiteboard PC was synchronised to the same MIDI time code as audio/video.

## Pens – dropped
- Each stroke is stamped with wall-clock time (e.g. `2004-12-13 10:47:45`), whole seconds only.
- The same 40 pen files sit in every meeting folder: ~10,700 strokes from 13 Dec 10:43 to 15 Dec, including individual work between meetings.
- No meeting start time in the metadata (`meetings.xml` startTime is empty).
- AMI lists "digital pen output not synchronized with rest of data" as an unresolved known problem.
- Also low value for deixis: personal paper notes that nobody else can see.
- Possible wall-clock anchors if ever needed: PM at ES2002a 977 s says next meeting is "in thirty minutes … about ten to twelve by my watch"; a pop-up on the projected laptop is stamped 11:19:50 (see slides). Both put ES2002a's start at roughly 11:03.

## Slides
### What exists
- Only the projector feed was captured (VGA capture card, new image on detected change, file name = start__end seconds). No laptop screens, no screen recording. The `slides/` folder (which should hold OCR text) is empty – the mirror links to a browser marked "Not available".
- AMI known problems: ES2002a kick-off PowerPoint not stored, "only two different slides captured".

### Coverage
| Meeting | Files | Covered | Not covered |
|---|---|---|---|
| ES2002a | 17 | 808–1171 s | first 13.5 min; 1150–1165 s |
| ES2002b | 11 | 277–678 s | everything after 678 s (meeting runs to ~2166 s) |
| ES2002c | 48 | 176–2443 s | 620–723 s; 902–982 s; 1915–2401 s |
| ES2002d | 25 | 451–2632 s | 987–1009 s; 1449–2403 s |

Speech refers to slides inside the gaps, e.g. ES2002b 1491 s "in this slide probably works better" – no capture exists.

### Content
101 images, ~45 visually distinct runs (consecutive near-identical images merged). Types:
- Presentation slides – light text on dark background, yellow "Real Reaction" footer.
- Desktop screenshots – PowerPoint edit view, Outlook Express inbox, Word, Excel, Internet Explorer.
- Diagrams (component block diagram), photos of example remotes.
- Long holds: ES2002c 1460–1915 s is a near-black screen (7.5 min); ES2002d 451–987 s is one Excel sheet (9 min).

### Offset – three anchors, not consistent
| Anchor | Audio time | File time | Implied file lag |
|---|---|---|---|
| ES2002a: change to PowerPoint edit view (lighter left bar) seen in Overhead video | ~1020 s | 1048.46 s | ~+28 s (low-res, uncertain) |
| ES2002a: "Warning: finish meeting NOW!" pop-up (stamped 11:19:50) – PM reacts "I got that little message a lot sooner than I thought" | ≤1039.1 s | 1088.52 s | ≥ +49 s |
| ES2002c: "what I'm suggesting in this slide here" | 476.3 s | slide starts 471.5 s | consistent with ~0 |

Both ES2002a anchors say the file times are late; the ES2002c one is ambiguous (a slide
starting 5 s before "this slide here" fits 0 lag and fits a lag if the slide had been up
for a while). **Plan: treat the slide offset as a parameter** and, in Task 3, score the
"what was on screen" baseline at 0, −10, −20, −30, −50 s against the hand labels – let
the labels pick the offset.

## Timeline overview (Task 2 output)

![Speech, screen capture and whiteboard timelines for ES2002a-d](figures/timeline_overview.png)

Built with `scripts/build_timeline.py --sources reference --type-source labels` and
`scripts/plot_timeline.py`. Coverage = share of the meeting's speech time (overlapping
speakers counted once) that falls inside a capture / a drawing session.

| Meeting | Speech | With a screen capture | During whiteboard drawing |
|---|---|---|---|
| ES2002a | 13.5 min | 32 % | 8 % |
| ES2002b | 32.3 min | 18 % | – (no strokes logged) |
| ES2002c | 34.6 min | 67 % (of which ~19 points a blank screen) | 1 % |
| ES2002d | 35.1 min | 38 % | 5 % |

- Across the series, most speech has no screen capture at all; ES2002b has none after
  minute 11 and ES2002d none between minutes 24 and 40.
- ES2002c's 7.5-minute blank screen (24–32 min) counts as "captured" but shows nothing.
- ES2002d's last captures (40–44 min) run past the end of the transcript.
- Whiteboard drawing is short in time, but drawings stay on the board afterwards –
  the linked output also records strokes-so-far per segment.

### Trust summary
The slide timeline is only weakly verified: no camera shows the projector screen or
the whiteboard, the low-resolution video only allows coarse checks, the two other logged
channels (whiteboard, pens) turned out to be offset or unsynchronised, and the three
slide-timing anchors disagree (0 to +50 s). The timeline is therefore used with the slide
offset as a parameter, tested against hand labels in Task 3.

Sources: [AMI – Pen, whiteboard and slide data](https://groups.inf.ed.ac.uk/ami/corpus/otherdata.shtml),
[AMI – Data problems](https://groups.inf.ed.ac.uk/ami/corpus/dataproblems.shtml),
[AMI – Signals](https://groups.inf.ed.ac.uk/ami/corpus/signals.shtml)
