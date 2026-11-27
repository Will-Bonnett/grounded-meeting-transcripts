# OCR testing (slide captures)

## Setup
- **Images:** 101 slide captures across ES2002a–d grouped into 45 visually distinct screens
  (`scripts/slide_manifest.py`; consecutive near-identical images merged).
- **Test sample:** 12 of the 45, drawn at random (seed 2026), ground truth typed by hand
  (`labels/ocr/`). Types (from `labels/screen_types.csv`, drafted by eye and checked):
  8 presentation slides, 4 desktop screenshots (Outlook ×2, Excel, PowerPoint editor in a
  non-maximised window). No ES2002a image and no diagram happened to be drawn.
- **Ground-truth rules:** one line per on-screen line; title and footer included, logo not;
  screenshots – main document/email body only, no menus or toolbars.
- **Engines** (`scripts/run_ocr.py`), all CPU, on the same laptop:

| Engine | What it is | Time for 45 images |
|---|---|---|
| Tesseract (raw) | Classic OCR engine, image as captured | 48.5 s |
| Tesseract (preprocessed) | Greyscale, inverted if mostly dark, upscaled 2× | 54.6 s |
| EasyOCR | Deep-learning text detector + recogniser | 124.2 s (incl. model load) |

- **Metrics** (`scripts/score_ocr.py`): character error rate (CER), word error rate (WER),
  word recall (share of truth words found, any order) and precision (share of OCR words that
  are in the truth). Both sides lower-cased, quotes/dashes unified, bullet glyphs at line
  start removed (Tesseract reads "•" as "e"/"o"). Totals pooled over images, so long texts
  weigh more.

## Results

![OCR error rates, all images pooled](figures/ocr_overall.png)

![OCR error rates by image type](figures/ocr_by_type.png)

| Subset | Engine | CER | WER | Recall | Precision |
|---|---|---|---|---|---|
| All 12 | Tesseract (raw) | 35.2 % | 48.5 % | 80.4 % | 66.9 % |
| | Tesseract (prep) | 45.2 % | 51.9 % | 88.5 % | 66.9 % |
| | EasyOCR | 43.8 % | 63.4 % | 76.6 % | 58.8 % |
| Slides (8) | Tesseract (raw) | 0.9 % | 2.3 % | 98.6 % | 97.7 % |
| | Tesseract (prep) | 0.6 % | 2.3 % | 98.6 % | 97.7 % |
| | EasyOCR | 2.7 % | 8.0 % | 96.7 % | 92.4 % |
| Screenshots (4) | Tesseract (raw) | 54.3 % | 77.2 % | 69.0 % | 52.2 % |
| | Tesseract (prep) | 70.0 % | 82.7 % | 82.2 % | 54.1 % |
| | EasyOCR | 66.6 % | 98.0 % | 64.0 % | 43.8 % |

Per-image scores: `outputs/slides/ocr_scores.csv`.

## Findings
- **Presentation slides are essentially solved.** All three engines read them almost
  perfectly: Tesseract 0.6–0.9 % CER, EasyOCR 2.7 %. EasyOCR's extra errors are almost all
  outside the slide content – it reads the "RR" logo as text ("RR Real Reactz") and drops
  dashes ("3 Discuss" for "3 - Discuss"). EasyOCR's output *looks* cleaner (no bullet
  junk), but once bullets are stripped, Tesseract is more accurate word for word.
- **Screenshots are poor for every engine, and they drive the overall numbers.** They
  have long texts, so they dominate the pooled totals; the "All 12" row says more about
  screenshots than about slides.
- **Low precision on screenshots is partly the ground-truth rule.** The engines read menu
  bars, toolbars, the taskbar and window titles, which the truth leaves out by design. On
  the non-maximised PowerPoint window (ES2002d 1009 s) all three found 100 % of the slide
  words, but CER goes above 100 % because the OCR also read the whole window around it.
  Small UI text is where all engines genuinely fail.
- **Preprocessing helps a little on slides and hurts on screenshots.** Inverting and
  upscaling makes dark slides marginally cleaner (CER 0.9 → 0.6 %), but on screenshots
  it picks up more junk text (CER 54 → 70 %) while finding more of the true words (recall
  69 → 82 %).
- **Accuracy is not the same as readability.** Where Tesseract fails it produces symbol
  soup (e.g. `8 x | cf -| Ww Ba .` from toolbar icons); EasyOCR's failures are mostly
  still readable words. For text that a person or another model will read later, that
  matters more than the 2-point CER gap on slides – which is almost entirely the logo and
  missing dashes, not slide content. Not yet measured: a "junk rate" (share of output
  tokens that aren't words) would quantify this, and Tesseract's per-word confidence could
  be used to drop the junk.
- **Consistency check:** G026 and G032 are the same "User Interface" slide shown twice.
  EasyOCR gave identical text both times; Tesseract (raw) differed by one stray character
  ("|" before the footer).

## What this means for Task 2
- On accuracy alone, **Tesseract (raw)** wins: most accurate on slides, fastest, no
  deep-learning dependency. On readability, **EasyOCR** wins, at a small, measured cost on
  slides. Choice to be made on which matters more downstream.
- For screenshots, treat OCR as **keywords, not text** – recall (what words are on screen)
  matters more for linking speech to the screen than exact CER, and recall is 60–80 %.
- Tag every screen with its **type** (slide / screenshot / blank, plus the app for
  screenshots), since the reliability of its text depends on it. Being tested
  programmatically with zero-shot CLIP (`scripts/classify_screens.py`) so the pipeline
  doesn't depend on this meeting's slide template.

## Limitations
- 12 images; screenshots n=4 – per-type numbers for those are rough, not estimates.
- Ground truth typed by one person, once; small typing slips count against all engines
  equally (e.g. "2-Identify" typed where the slide shows "2 - Identify").
- Types assigned by eye (drafted, then checked); one correction made – two images first
  labelled "photo of a screen" are a PowerPoint window that isn't maximised.
