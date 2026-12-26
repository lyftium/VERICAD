"""Unit tests for generator determinism, unseen-layout split, and PDF validity."""

from __future__ import annotations

import json
from pathlib import Path

from vericad_bench.generator import generate_dataset
from vericad_bench.layouts import TEST_UNSEEN_LAYOUTS, TRAIN_LAYOUTS
from vericad_bench.pdf_writer import extract_pdf_text_spans
from vericad_bench.schema import DrawingRecord
from vericad_bench.verifier import verify_drawing


def test_generator_determinism_and_disjoint_split(tmp_path: Path) -> None:
    d1 = tmp_path / "run1"
    d2 = tmp_path / "run2"

    e1 = generate_dataset(d1, num_sheets=20, seed=20261225)
    e2 = generate_dataset(d2, num_sheets=20, seed=20261225)

    assert len(e1) == 20
    assert len(e2) == 20

    train_fams = {e.layout_family for e in e1 if e.split == "train"}
    test_fams = {e.layout_family for e in e1 if e.split == "test_unseen_layout"}
    assert train_fams == set(TRAIN_LAYOUTS)
    assert test_fams == set(TEST_UNSEEN_LAYOUTS)
    assert train_fams.isdisjoint(test_fams)

    # Byte-identical ground truth JSON across identical seeds
    for a, b in zip(e1, e2):
        assert a.sheet_id == b.sheet_id
        assert a.layout_family == b.layout_family
        assert Path(a.gt_path).read_text(encoding="utf-8") == Path(
            b.gt_path
        ).read_text(encoding="utf-8")
        # Vector PDF contains readable text spans including drawing number
        _w, _h, spans = extract_pdf_text_spans(Path(a.pdf_path))
        joined = " ".join(s.text for s in spans)
        assert a.drawing_number in joined
        # Ground truth itself passes the deterministic verifier
        rec = DrawingRecord.from_dict(
            json.loads(Path(a.gt_path).read_text(encoding="utf-8"))
        )
        assert verify_drawing(rec).passed
