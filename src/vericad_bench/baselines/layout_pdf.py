"""Header-driven extraction for the vector PDF benchmark.

Only positioned text is used. A second header, a competing value or an
incomplete row leaves the table unresolved rather than guessing a column.
"""

from __future__ import annotations

import re
import tempfile
from dataclasses import replace
from pathlib import Path

from PIL import Image

from vericad_bench.baselines.ocr_tesseract import TesseractOcrBaseline, _ocr_png_to_spans
from vericad_bench.baselines.deterministic_pdf import _group_spans_by_row, parse_spans_to_record
from vericad_bench.pdf_writer import PdfTextSpan, extract_pdf_text_spans
from vericad_bench.schema import BomRow, DrawingRecord, PredictorInput
from vericad_bench.verifier import compute_implied_bom_defects

_COLUMNS = {
    "ITEM": "item",
    "NO": "item",
    "ITEM NO": "item",
    "PART NAME": "part",
    "DESCRIPTION": "part",
    "COMPONENT": "part",
    "QTY": "qty",
    "COUNT": "qty",
    "QUANTITY": "qty",
    "MATERIAL": "material",
    "MATL": "material",
}
_LABELS = {
    "REV": ("REV", r"[A-Z0-9]{1,3}"),
    "UNIT": ("UNITS", r"MM|IN"),
    "SCALE": ("SCALE", r"\d+:\d+"),
}
_INLINE = re.compile(r"^(ISSUE|DIM IN|RATIO)\s*:?\s+(.+)$", re.I)
_ALIASES = {"ISSUE": "REV", "DIM IN": "UNIT", "RATIO": "SCALE"}


def _name(s: str) -> str:
    return " ".join(s.upper().replace(".", "").split()).rstrip(":")


def _table(spans: list[PdfTextSpan]) -> list[BomRow]:
    headers: list[dict[str, PdfTextSpan]] = []
    for row in _group_spans_by_row(spans, y_tol=3):
        candidates = [s for s in row if _name(s.text) in _COLUMNS]
        cols = {_COLUMNS[_name(s.text)]: s for s in candidates}
        if len(cols) == 4:
            if len(candidates) != 4:
                return []
            headers.append(cols)
    if len(headers) != 1:
        return []
    cols = headers[0]
    height = max(9.0, min(c.font_size for c in cols.values()))
    top = max(c.y for c in cols.values())
    below = [
        s
        for s in spans
        if s.y > top + 0.6 * height and any(abs(s.x - c.x) <= height for c in cols.values())
    ]
    rows: list[BomRow] = []
    previous = top
    seen: set[int] = set()
    for line in _group_spans_by_row(below, y_tol=0.4 * height):
        if line[0].y - previous > 3.8 * height:
            break
        cells: dict[str, str] = {}
        for s in line:
            keys = [k for k, c in cols.items() if abs(s.x - c.x) <= height]
            if len(keys) != 1 or keys[0] in cells or not s.text.strip():
                return []
            cells[keys[0]] = s.text.strip()
        if cells.keys() != cols.keys():
            return []
        if not all(re.fullmatch(r"[0-9]{1,8}", cells[k]) for k in ("item", "qty")):
            return []
        item, qty = int(cells["item"]), int(cells["qty"])
        if item in seen or not item or not qty:
            return []
        rows.append(BomRow(item, cells["part"], qty, cells["material"]))
        seen.add(item)
        previous = line[0].y
    return rows


def _stacked_labels(spans: list[PdfTextSpan]) -> list[PdfTextSpan]:
    """Resolve short labels inline or by the unique value directly below."""
    result = []
    for s in spans:
        name = _name(s.text)
        inline = _INLINE.fullmatch(s.text.strip())
        if inline:
            name = _ALIASES[inline[1].upper()]
            values = [inline[2].strip().upper()]
        elif name in _LABELS:
            values = [
                p.text.strip().upper()
                for p in spans
                if abs(p.x - s.x) <= s.font_size and s.font_size < p.y - s.y < 3.5 * s.font_size
            ]
        else:
            continue
        label, pattern = _LABELS[name]
        if len(values) == 1 and re.fullmatch(pattern, values[0]):
            result.append(replace(s, text=f"{label}: {values[0]}"))
    return result


class LayoutPdfBaseline:
    """Vector text only. No template selection by layout ID or filename."""

    name = "layout_pdf"

    def is_available(self) -> bool:
        return True

    def predict(self, entry: PredictorInput) -> DrawingRecord:
        _, _, spans = extract_pdf_text_spans(Path(entry.pdf_path))
        return _read(entry, spans)


def _read(entry: PredictorInput, spans: list[PdfTextSpan]) -> DrawingRecord:
    record = parse_spans_to_record(entry, spans + _stacked_labels(spans))
    rows = _table(spans)
    draft = replace(record, bom_rows=rows, bom_defects=[])
    return replace(draft, bom_defects=compute_implied_bom_defects(draft)) if rows else draft


def _recover_table(image: Path, spans: list[PdfTextSpan], scale: float) -> list[PdfTextSpan]:
    """Retry an unresolved table below its unique title on a rule-free crop.

    Bounds are in points for the synthetic table format. Keep the original
    spans unless the crop independently yields complete, unambiguous rows.
    """
    titles = [s for s in spans if _name(s.text) == "BILL OF MATERIALS"]
    if len(titles) != 1 or _table(spans):
        return spans
    title = titles[0]
    left, top = title.x - 4, title.y + 13
    right, bottom = left + 368, top + 198
    with tempfile.TemporaryDirectory() as directory:
        crop = Path(directory) / "table.png"
        with Image.open(image) as page:
            bounds = (
                round(left * scale),
                round(top * scale),
                round(right * scale),
                round(bottom * scale),
            )
            if min(bounds) < 0 or bounds[2] > page.width or bounds[3] > page.height:
                return spans
            table = page.crop(bounds).convert("L")
        # Horizontal separators can merge with glyphs in the Tesseract TSV.
        for y in range(table.height):
            strip = table.crop((0, y, table.width, y + 1))
            if sum(strip.histogram()[:130]) > table.width * 0.77:
                table.paste(255, (0, y, table.width, y + 1))
        table.save(crop)
        retry = _ocr_png_to_spans(crop, png_scale=scale)
    if not _table(retry):
        return spans
    rest = [s for s in spans if not (left <= s.x <= right and top <= s.y <= bottom)]
    return rest + [replace(s, x=left + s.x, y=top + s.y) for s in retry]


class LayoutOcrBaseline(TesseractOcrBaseline):
    """Use only the rendered sheet. No PDF text or filename-based routing."""

    name = "layout_ocr"

    def predict(self, entry: PredictorInput) -> DrawingRecord:
        image = Path(entry.png_path)
        spans = _ocr_png_to_spans(image, png_scale=self._png_scale)
        return _read(entry, _recover_table(image, spans, self._png_scale))
