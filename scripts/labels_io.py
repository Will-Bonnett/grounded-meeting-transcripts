"""Read the hand-label CSVs robustly.

Handles column padding added by editors that align CSV columns (e.g. VS Code
Rainbow CSV "Align"), a UTF-8 byte-order mark (Excel), and blank lines.
"""

import csv
from pathlib import Path


def read_labels(path: Path) -> list[dict]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f, skipinitialspace=True))
    if not rows:
        return []
    head = [h.strip() for h in rows[0]]
    return [dict(zip(head, (c.strip() for c in r))) for r in rows[1:] if any(c.strip() for c in r)]


def read_all(folder: Path) -> list[dict]:
    out = []
    for f in sorted(folder.glob("*_labels*.csv")):
        out += read_labels(f)
    return out
