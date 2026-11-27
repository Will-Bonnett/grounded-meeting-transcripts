"""Classify each distinct screen with CLIP (zero-shot) and score it against labels.

CLIP compares an image with text descriptions and says which description fits
best. No training: the categories are defined only by the prompts below, so
the same script works on other meetings / other companies' slides - change the
wording, not the code. Nothing here depends on the AMI slide template.

Each fine type has a few prompt wordings; their probabilities are summed
(prompt ensembling). Fine types roll up into coarse types:
  slide            <- slide, slide_diagram
  screenshot       <- slide_editor, email, document, spreadsheet, web_browser
  blank            <- blank

Outputs:
  outputs/slides/screen_types_clip.csv    prediction + confidence per group
  outputs/slides/screen_types_eval.json   accuracy + confusion (if labels exist)

Uses Hugging Face transformers (already installed with WhisperX); the CLIP
weights (~600 MB for ViT-B/32) download on first run.

Usage:
    python scripts/classify_screens.py
    python scripts/classify_screens.py --model openai/clip-vit-large-patch14
"""

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

PROMPTS = {
    "slide": ["a presentation slide with a title and bullet points",
              "a full-screen PowerPoint slide with text"],
    "slide_diagram": ["a presentation slide with a block diagram",
                      "a slide showing a flowchart of boxes and arrows"],
    "slide_editor": ["a screenshot of PowerPoint in editing mode with slide thumbnails",
                     "a screenshot of presentation software being edited"],
    "email": ["a screenshot of an email inbox",
              "a screenshot of an email program showing a message"],
    "document": ["a screenshot of a word processor document",
                 "a screenshot of a text document being typed"],
    "spreadsheet": ["a screenshot of a spreadsheet with rows and columns",
                    "a screenshot of an Excel spreadsheet"],
    "web_browser": ["a screenshot of a web browser showing a web page",
                    "a screenshot of a website with product photos"],
    "blank": ["a blank black screen", "an empty dark image"],
}
COARSE = {"slide": "slide", "slide_diagram": "slide", "slide_editor": "screenshot",
          "email": "screenshot", "document": "screenshot", "spreadsheet": "screenshot",
          "web_browser": "screenshot", "blank": "blank"}


def classify(images, model_name):
    import torch
    from PIL import Image
    from transformers import CLIPModel, CLIPProcessor

    model = CLIPModel.from_pretrained(model_name).eval()
    proc = CLIPProcessor.from_pretrained(model_name)
    texts, owner = [], []
    for t, ps in PROMPTS.items():
        texts += ps
        owner += [t] * len(ps)

    results = []
    for path in images:
        inputs = proc(text=texts, images=Image.open(path).convert("RGB"),
                      return_tensors="pt", padding=True)
        with torch.no_grad():
            probs = model(**inputs).logits_per_image.softmax(dim=-1)[0].tolist()
        per_type = defaultdict(float)
        for t, pr in zip(owner, probs):
            per_type[t] += pr
        ranked = sorted(per_type.items(), key=lambda kv: -kv[1])
        coarse = defaultdict(float)
        for t, pr in per_type.items():
            coarse[COARSE[t]] += pr
        results.append({"fine": ranked[0][0], "fine_conf": ranked[0][1],
                        "second": ranked[1][0], "second_conf": ranked[1][1],
                        "coarse": max(coarse, key=coarse.get),
                        "coarse_conf": max(coarse.values())})
    return results


def confusion(pairs):
    labels = sorted({a for a, _ in pairs} | {b for _, b in pairs})
    c = Counter(pairs)
    return {"labels": labels,
            "matrix (rows=true, cols=predicted)": [[c[(t, p)] for p in labels] for t in labels]}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--groups", type=Path, default=Path("outputs/slides/slide_groups.csv"))
    p.add_argument("--labels", type=Path, default=Path("labels/screen_types.csv"))
    p.add_argument("--model", default="openai/clip-vit-base-patch32")
    p.add_argument("--out", type=Path, default=Path("outputs/slides"))
    args = p.parse_args()

    with open(args.groups, encoding="utf-8") as f:
        groups = list(csv.DictReader(f))
    print(f"Classifying {len(groups)} screens with {args.model}")
    preds = classify([g["path"] for g in groups], args.model)

    truth = {}
    if args.labels.exists():
        with open(args.labels, encoding="utf-8") as f:
            truth = {r["group_id"]: r for r in csv.DictReader(f)}

    rows = []
    for g, pr in zip(groups, preds):
        t = truth.get(g["group_id"], {})
        rows.append({"group_id": g["group_id"], "meeting": g["meeting"], "image": g["image"],
                     "pred_fine": pr["fine"], "fine_conf": round(pr["fine_conf"], 3),
                     "second": pr["second"], "second_conf": round(pr["second_conf"], 3),
                     "pred_coarse": pr["coarse"], "coarse_conf": round(pr["coarse_conf"], 3),
                     "true_fine": t.get("fine_type", ""), "true_coarse": t.get("coarse_type", "")})
        mark = "" if not t else ("ok " if pr["fine"] == t["fine_type"] else
                                 "~  " if pr["coarse"] == t["coarse_type"] else "XX ")
        print(f"  {mark}{g['group_id']} {g['meeting']} {g['image']:<24} "
              f"{pr['fine']:<16} {pr['fine_conf']:.2f}   (true: {t.get('fine_type', '?')})")

    args.out.mkdir(parents=True, exist_ok=True)
    with open(args.out / "screen_types_clip.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    scored = [r for r in rows if r["true_fine"]]
    if scored:
        fine_acc = sum(r["pred_fine"] == r["true_fine"] for r in scored) / len(scored)
        coarse_acc = sum(r["pred_coarse"] == r["true_coarse"] for r in scored) / len(scored)
        ev = {"model": args.model, "n": len(scored),
              "fine_accuracy": round(fine_acc, 3), "coarse_accuracy": round(coarse_acc, 3),
              "majority_baseline_coarse": round(
                  Counter(r["true_coarse"] for r in scored).most_common(1)[0][1] / len(scored), 3),
              "coarse_confusion": confusion([(r["true_coarse"], r["pred_coarse"]) for r in scored]),
              "fine_confusion": confusion([(r["true_fine"], r["pred_fine"]) for r in scored])}
        (args.out / "screen_types_eval.json").write_text(json.dumps(ev, indent=2))
        print(f"\nFine accuracy   {100 * fine_acc:.0f}%  ({len(scored)} screens)")
        print(f"Coarse accuracy {100 * coarse_acc:.0f}%  "
              f"(always guessing the most common type would get "
              f"{100 * ev['majority_baseline_coarse']:.0f}%)")
        cm = ev["coarse_confusion"]
        print("\nCoarse confusion (rows = true, cols = predicted):")
        print(" " * 17 + "".join(f"{lab[:10]:>11}" for lab in cm["labels"]))
        for lab, row in zip(cm["labels"], cm["matrix (rows=true, cols=predicted)"]):
            print(f"  {lab:<15}" + "".join(f"{v:>11}" for v in row))


if __name__ == "__main__":
    main()
