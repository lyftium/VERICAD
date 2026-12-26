"""CPU Tesseract CLI baseline over rendered PNG sheets.

Uses 'tesseract <png> stdout --psm 6 tsv' via stdlib subprocess so no heavy
ML or Python OCR dependencies are required in core CI. Gracefully reports
is_available() == False when the tesseract binary is absent.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from vericad_bench.baselines.deterministic_pdf import parse_spans_to_record
from vericad_bench.pdf_writer import PdfTextSpan
from vericad_bench.schema import DrawingRecord, PredictorInput


def _ocr_png_to_spans(png_path: Path, png_scale: float = 1.5) -> list[PdfTextSpan]:
    """Run tesseract TSV on a rendered PNG and merge adjacent words into spans."""
    proc = subprocess.run(
        ["tesseract", str(png_path), "stdout", "--psm", "6", "tsv"],
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    if proc.returncode != 0:
        return []

    words: list[tuple[int, int, int, int, float, float, float, float, str]] = []
    for line in proc.stdout.splitlines()[1:]:
        parts = line.split("\t")
        if len(parts) < 12:
            continue
        txt = parts[11].strip()
        if not txt:
            continue
        try:
            block = int(parts[2])
            par = int(parts[3])
            lnum = int(parts[4])
            left = float(parts[6]) / png_scale
            top = float(parts[7]) / png_scale
            width = float(parts[8]) / png_scale
            height = float(parts[9]) / png_scale
            conf = float(parts[10])
        except ValueError:
            continue
        if conf < 15.0:
            continue
        words.append((block, par, lnum, 0, left, top, width, height, txt))

    if not words:
        return []

    words.sort(key=lambda w: (w[5], w[4]))
    rows: list[list[tuple[float, float, float, float, str]]] = []
    for _b, _p, _l, _z, x, y, w, h, txt in words:
        if not rows or abs(y - rows[-1][0][1]) > 10.0:
            rows.append([(x, y, w, h, txt)])
        else:
            rows[-1].append((x, y, w, h, txt))

    spans: list[PdfTextSpan] = []
    for row in rows:
        row.sort(key=lambda item: item[0])
        cur_x, cur_y, cur_w, cur_h, cur_txt = row[0]
        cur_end = cur_x + cur_w
        for x, y, w, h, txt in row[1:]:
            gap = x - cur_end
            if gap <= 18.0:
                cur_txt = f"{cur_txt} {txt}"
                cur_end = x + w
            else:
                spans.append(
                    PdfTextSpan(
                        text=cur_txt,
                        x=round(cur_x, 2),
                        y=round(cur_y + cur_h * 0.5, 2),
                        font_size=round(cur_h, 1),
                    )
                )
                cur_x, cur_y, cur_w, cur_h, cur_txt = x, y, w, h, txt
                cur_end = x + w
        spans.append(
            PdfTextSpan(
                text=cur_txt,
                x=round(cur_x, 2),
                y=round(cur_y + cur_h * 0.5, 2),
                font_size=round(cur_h, 1),
            )
        )
    return spans


class TesseractOcrBaseline:
    """CPU-only Tesseract CLI baseline over rendered PNG sheets."""

    name: str = "ocr_tesseract"

    def __init__(self, png_scale: float = 1.5) -> None:
        self._png_scale = png_scale

    def is_available(self) -> bool:
        return shutil.which("tesseract") is not None

    def predict(self, entry: PredictorInput) -> DrawingRecord:
        spans = _ocr_png_to_spans(Path(entry.png_path), png_scale=self._png_scale)
        return parse_spans_to_record(entry, spans)
