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
