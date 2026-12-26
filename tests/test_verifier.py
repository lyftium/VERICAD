"""Unit tests for deterministic verifier invariants."""

from __future__ import annotations

from vericad_bench.schema import (
    BalloonCallout,
    BomDefect,
    BomRow,
    DimensionSpec,
    DrawingRecord,
    GdtFrame,
    TitleBlock,
)
from vericad_bench.verifier import compute_implied_bom_defects, verify_drawing


def _valid_record() -> DrawingRecord:
    return DrawingRecord(
        sheet_id="SYN-2026-0001",
        layout_family="L1_ansi_bottom_right",
        split="train",
        title_block=TitleBlock(
            drawing_number="SYN-2026-0001",
            revision="A",
            unit="mm",
            scale="1:1",
            standard="ASME Y14.5",
            general_tolerance="UNLESS OTHERWISE SPECIFIED: +/-0.10 mm",
        ),
        dimensions=[
            DimensionSpec(
                dim_type="linear",
                nominal=45.0,
                upper_tol=0.10,
                lower_tol=-0.10,
                unit="mm",
                tol_style="bilateral",
            )
        ],
        gdt_frames=[
            GdtFrame(
                symbol="position",
                tolerance_zone=0.05,
                diameter_zone=True,
                modifier="MMC",
                datums=["A", "B"],
                unit="mm",
            )
        ],
        bom_rows=[
            BomRow(item_no=1, part_name="Hex Nut M8", qty=4, material="SS 304"),
        ],
        balloons=[
            BalloonCallout(item_no=1, x=100.0, y=100.0),
            BalloonCallout(item_no=1, x=140.0, y=100.0),
        ],
        bom_defects=[
            BomDefect(
                defect_type="qty_mismatch",
                item_no=1,
                bom_qty=4,
                balloon_count=2,
            )
        ],
        datum_labels=["A", "B"],
    )


def test_valid_record_with_two_labels_four_nuts_passes_verifier() -> None:
    rec = _valid_record()
    res = verify_drawing(rec)
    assert res.passed
    assert res.errors == []


def test_verifier_catches_undeclared_bom_mismatch() -> None:
    rec = _valid_record()
    bad = DrawingRecord(
        sheet_id=rec.sheet_id,
        layout_family=rec.layout_family,
        split=rec.split,
        title_block=rec.title_block,
        dimensions=rec.dimensions,
        gdt_frames=rec.gdt_frames,
        bom_rows=rec.bom_rows,
        balloons=rec.balloons,
        bom_defects=[],
    )
    res = verify_drawing(bad)
    assert not res.passed
    assert not res.bom_balloon_consistent
    implied = compute_implied_bom_defects(bad)
    assert len(implied) == 1
    assert implied[0].defect_type == "qty_mismatch"


def test_verifier_catches_inverted_tolerance_and_flatness_datum() -> None:
    rec = _valid_record()
    bad = DrawingRecord(
        sheet_id=rec.sheet_id,
        layout_family=rec.layout_family,
        split=rec.split,
        title_block=rec.title_block,
        dimensions=[
            DimensionSpec(
                dim_type="linear",
                nominal=20.0,
                upper_tol=-0.05,
                lower_tol=0.05,
                unit="mm",
            )
        ],
        gdt_frames=[
            GdtFrame(
                symbol="flatness",
                tolerance_zone=0.02,
                diameter_zone=False,
                modifier=None,
                datums=["A"],
                unit="mm",
            )
        ],
        bom_rows=rec.bom_rows,
        balloons=rec.balloons,
        bom_defects=rec.bom_defects,
    )
    res = verify_drawing(bad)
    assert not res.passed
    assert not res.tolerance_bounds_valid
    assert not res.gdt_datum_integrity


def test_verifier_rejects_nan_inf_and_undeclared_datums() -> None:
    import math
    from vericad_bench.schema import (
        BalloonCallout,
        BomRow,
        DimensionSpec,
        DrawingRecord,
        GdtFrame,
        TitleBlock,
    )
    from vericad_bench.verifier import verify_drawing

    base_tb = TitleBlock(
        drawing_number="SYN-2026-0001",
        revision="A",
        unit="mm",
        scale="1:1",
        standard="ASME Y14.5",
        general_tolerance="UNLESS OTHERWISE SPECIFIED: +/- 0.1 mm",
    )
    bom = [BomRow(item_no=1, part_name="BRACKET", qty=1, material="AL 6061-T6")]
    bal = [BalloonCallout(item_no=1, x=100.0, y=100.0)]

    # 1. NaN tolerance
    rec_nan = DrawingRecord(
        sheet_id="SYN-2026-0001",
        layout_family="L1_standard_asme",
        split="train",
        title_block=base_tb,
        dimensions=[DimensionSpec("linear", 20.0, math.nan, -0.1, "mm", "bilateral", "")],
        gdt_frames=[GdtFrame("position", 0.05, True, "MMC", ["A"], "mm")],
        bom_rows=bom,
        balloons=bal,
        bom_defects=[],
        datum_labels=["A"],
    )
    assert not verify_drawing(rec_nan).tolerance_bounds_valid

    # 2. inf upper tolerance
    rec_inf = DrawingRecord(
        sheet_id="SYN-2026-0001",
        layout_family="L1_standard_asme",
        split="train",
        title_block=base_tb,
        dimensions=[DimensionSpec("linear", 20.0, math.inf, -0.1, "mm", "bilateral", "")],
        gdt_frames=[GdtFrame("position", 0.05, True, "MMC", ["A"], "mm")],
        bom_rows=bom,
        balloons=bal,
        bom_defects=[],
        datum_labels=["A"],
    )
    assert not verify_drawing(rec_inf).tolerance_bounds_valid

    # 3. NaN GD&T zone
    rec_gdt_nan = DrawingRecord(
        sheet_id="SYN-2026-0001",
        layout_family="L1_standard_asme",
        split="train",
        title_block=base_tb,
        dimensions=[DimensionSpec("linear", 20.0, 0.1, -0.1, "mm", "bilateral", "")],
        gdt_frames=[GdtFrame("position", math.nan, True, "MMC", ["A"], "mm")],
        bom_rows=bom,
        balloons=bal,
        bom_defects=[],
        datum_labels=["A"],
    )
    assert not verify_drawing(rec_gdt_nan).tolerance_bounds_valid

    # 4. Undeclared datum Q, Z
    rec_bad_datum = DrawingRecord(
        sheet_id="SYN-2026-0001",
        layout_family="L1_standard_asme",
        split="train",
        title_block=base_tb,
        dimensions=[DimensionSpec("linear", 20.0, 0.1, -0.1, "mm", "bilateral", "")],
        gdt_frames=[GdtFrame("position", 0.05, True, "MMC", ["Q", "Z"], "mm")],
        bom_rows=bom,
        balloons=bal,
        bom_defects=[],
        datum_labels=["A"],
    )
    assert not verify_drawing(rec_bad_datum).gdt_datum_integrity


def test_scorer_missing_pred_and_item_level_defect_f1() -> None:
    from vericad_bench.schema import (
        BalloonCallout,
        BomDefect,
        BomRow,
        DimensionSpec,
        DrawingRecord,
        GdtFrame,
        TitleBlock,
    )
    from vericad_bench.scorer import score_split

    tb = TitleBlock("SYN-2026-0001", "A", "mm", "1:1", "ASME Y14.5", "UOS +/-0.1")
    gt = DrawingRecord(
        sheet_id="SYN-2026-0001",
        layout_family="L5_stacked_header_bom",
        split="test_unseen_layout",
        title_block=tb,
        dimensions=[DimensionSpec("linear", 20.0, 0.1, -0.1, "mm", "bilateral", "")],
        gdt_frames=[GdtFrame("position", 0.05, True, "MMC", ["A"], "mm")],
        bom_rows=[BomRow(1, "PART", 2, "AL")],
        balloons=[BalloonCallout(1, 10.0, 10.0)],
        bom_defects=[BomDefect("qty_mismatch", 1, 2, 1)],
        datum_labels=["A"],
    )
    # Missing prediction does not raise KeyError; precision=0.0 when 0 defects flagged
    m_missing = score_split("test_unseen_layout", [gt], [])
    assert m_missing.bom_defect_precision == 0.0
    assert m_missing.bom_defect_f1 == 0.0

    # Wrong defect type/item must score 0.0 F1 (not 1.0 sheet-level presence)
    pred_wrong = DrawingRecord(
        sheet_id="SYN-2026-0001",
        layout_family="L5_stacked_header_bom",
        split="test_unseen_layout",
        title_block=tb,
        dimensions=gt.dimensions,
        gdt_frames=gt.gdt_frames,
        bom_rows=gt.bom_rows,
        balloons=gt.balloons,
        bom_defects=[BomDefect("orphan_balloon", 9, 0, 1)],
        datum_labels=["A"],
    )
    m_wrong = score_split("test_unseen_layout", [gt], [pred_wrong])
    assert m_wrong.bom_defect_f1 == 0.0


def test_unilateral_signed_tolerances_and_predictor_input_isolation() -> None:
    from vericad_bench.baselines.deterministic_pdf import PdfTextSpan, parse_spans_to_record
    from vericad_bench.schema import ManifestEntry

    entry = ManifestEntry(
        sheet_id="SYN-2026-0001",
        drawing_number="SYN-2026-0001",
        layout_family="L1_standard_asme",
        split="train",
        pdf_path="/tmp/a.pdf",
        png_path="/tmp/a.png",
        gt_path="/tmp/gt.json",
        has_bom_defect=True,
    )
    pin = entry.to_predictor_input()
    assert not hasattr(pin, "gt_path")
    assert not hasattr(pin, "has_bom_defect")

    tb_line = "DWG NO: SYN-2026-0001  REV: A  UNIT: mm  SCALE: 1:1  STD: ASME Y14.5"
    spans = [
        PdfTextSpan(x=10.0, y=10.0, text=tb_line, font_size=10.0),
        PdfTextSpan(x=10.0, y=40.0, text="DIM: DIA 20.00 +0.035/+0.022", font_size=10.0),
        PdfTextSpan(x=10.0, y=60.0, text="DIM: DIA 20.00 -0.020/-0.041", font_size=10.0),
    ]
    rec = parse_spans_to_record(pin, spans)
    assert len(rec.dimensions) == 2
    assert (rec.dimensions[0].upper_tol, rec.dimensions[0].lower_tol) == (0.035, 0.022)
    assert (rec.dimensions[1].upper_tol, rec.dimensions[1].lower_tol) == (-0.02, -0.041)
