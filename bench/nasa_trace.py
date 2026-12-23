"""Reproduce the public portfolio example. Regions are specific to NASA Figure 34."""

import json
from pathlib import Path

import pymupdf

ROOT = Path(__file__).resolve().parents[1]
SECTION = pymupdf.Rect(78, 157, 228, 347)


def extract(page):
    words = page.get_text("words")
    rows = []
    for x, y, _, _, item, *_ in words:
        if not (308 <= x < 315 and 258 <= y < 332 and item.isdecimal()):
            continue

        def column(left, right):
            matches = [
                w[4] for w in words if left <= w[0] < right and abs(w[1] - y) < 2
            ]
            if len(matches) != 1:
                raise ValueError(f"Ambiguous cell at item {item}")
            return matches[0]

        points = [
            [
                round(100 * ((w[0] + w[2]) / 2 - SECTION.x0) / SECTION.width, 2),
                round(100 * ((w[1] + w[3]) / 2 - SECTION.y0) / SECTION.height, 2),
            ]
            for w in words
            if w[4] == item and SECTION.contains(pymupdf.Rect(w[:4]))
        ]
        rows.append(
            dict(
                item=int(item),
                quantity=int(column(318, 327)),
                part=column(332, 365),
                points=points,
            )
        )
    return sorted(rows, key=lambda row: row["item"])


if __name__ == "__main__":
    with pymupdf.open(ROOT / "examples/public_cad/NASA_GSFC-X-673-64-1F.pdf") as pdf:
        rows = extract(pdf[91])
    gold = json.loads(
        Path(__file__).with_name("gold_nasa_p092_part_numbers.json").read_text()
    )
    if [row["item"] for row in rows] != list(range(1, 15)) or [
        row["part"] for row in rows
    ] != gold["part_numbers"]:
        raise SystemExit("Item or part number mismatch")
    print(json.dumps(rows, indent=2))
