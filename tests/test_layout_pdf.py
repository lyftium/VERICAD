"""Regression and negative controls for role-based parts lists and callout scoring."""

import json
from dataclasses import replace
from itertools import permutations
from pathlib import Path

import pytest

from vericad_bench.baselines.layout_pdf import LayoutPdfBaseline, _table
from vericad_bench.generator import font_receipt, generate_dataset
from vericad_bench.pdf_writer import PdfTextSpan
from vericad_bench.schema import BomRow, DrawingRecord
from vericad_bench.scorer import score_split


def _cells() -> list[PdfTextSpan]:
    return [
        PdfTextSpan(t, x, y, 11)
        for x, h, v in [
            (60, "ITEM", "7"),
            (119, "PART NAME", "Nut M8"),
            (255, "MATERIAL", "Steel"),
            (351, "QTY", "3"),
        ]
        for y, t in [(30, h), (59, v)]
    ]


def test_column_order_and_unrelated_text() -> None:
    for xs in permutations([32, 102, 220, 305]):
        spans = [replace(s, x=xs[i // 2]) for i, s in enumerate(_cells())]
        spans.append(PdfTextSpan("4", 525, 60, 11))
        assert _table(spans[::-1]) == [BomRow(7, "Nut M8", 3, "Steel")]


def test_duplicate_quantity_missing_and_conflicting_cells() -> None:
    spans = _cells()
    assert _table(spans[:-1]) == []
    assert _table(spans + [replace(spans[-1], text="2")]) == []
    assert _table(spans + [replace(spans[-2], x=440)]) == []
    assert _table(spans[:-1] + [replace(spans[-1], text="3?")]) == []
    assert _table(spans + [replace(s, y=s.y + 180) for s in spans]) == []


def test_reparse_with_blind_metadata_and_remove_callouts(tmp_path: Path) -> None:
    for e in generate_dataset(tmp_path, num_sheets=20, seed=9791):
        ref = DrawingRecord.from_dict(json.loads(Path(e.gt_path).read_text()))
        masked = replace(e.to_predictor_input(), drawing_number="", layout_family="", split="")
        out = LayoutPdfBaseline().predict(masked)
        m = score_split(e.split, [ref], [out])
        assert m.bom_row_f1 == m.title_block_exact == m.full_sheet_exact == 1
        assert out.balloons
        for damaged in [[], out.balloons[1:], out.balloons + out.balloons[:1]]:
            m = score_split(e.split, [ref], [replace(out, balloons=damaged)])
            assert m.balloon_id_f1 < 1
            assert m.balloon_id_exact == m.full_sheet_exact == 0


def test_declared_font_must_exist(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("VERICAD_BENCH_FONT_DIR", str(tmp_path))
    with pytest.raises(FileNotFoundError, match="DejaVuSans"):
        font_receipt()


def test_ocr_retry_requires_a_complete_table(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from PIL import Image
    from vericad_bench.baselines import layout_pdf

    path = tmp_path / "sheet.png"
    Image.new("L", (800, 500), color=255).save(path)
    title = PdfTextSpan("BILL OF MATERIALS", 10, 10, 9)
    data = [replace(s, x=s.x - 54, y=65) for s in _cells()[1::2]]
    header = [replace(s, x=s.x - 60, y=10) for s in _cells()[::2]]
    monkeypatch.setattr(
        layout_pdf,
        "_ocr_png_to_spans",
        lambda *a, **kw: header + [replace(s, x=s.x - 6, y=39) for s in data],
    )
    spans = [title, *data]
    assert _table(layout_pdf._recover_table(path, spans, 1.5)) == [BomRow(7, "Nut M8", 3, "Steel")]
    header.pop()
    assert layout_pdf._recover_table(path, spans, 1.5) == spans
    assert layout_pdf._recover_table(path, data, 1.5) == data
