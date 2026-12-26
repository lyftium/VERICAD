"""Deterministic structural & engineering consistency verifier (no ground truth needed)."""

from __future__ import annotations

import math
import re

from vericad_bench.schema import BomDefect, DrawingRecord, VerifierResult

_DWG_RE = re.compile(r"^SYN-\d{4}-\d{4}$")
_VALID_UNITS = {"mm", "in"}
_VALID_STANDARDS = {"ASME Y14.5", "ISO 1101"}
_VALID_GDT_SYMBOLS = {
    "position",
    "perpendicularity",
    "flatness",
    "parallelism",
    "concentricity",
}
_DATUM_RE = re.compile(r"^[A-Z]$")


def compute_implied_bom_defects(record: DrawingRecord) -> list[BomDefect]:
    """Deterministically cross-check BOM row quantities against callout balloon counts."""
    bom_qty_by_item: dict[int, int] = {}
    for row in record.bom_rows:
        bom_qty_by_item[row.item_no] = bom_qty_by_item.get(row.item_no, 0) + row.qty
    bal_cnt_by_item: dict[int, int] = {}
    for bal in record.balloons:
        bal_cnt_by_item[bal.item_no] = bal_cnt_by_item.get(bal.item_no, 0) + 1

    defects: list[BomDefect] = []
    all_items = sorted(set(bom_qty_by_item) | set(bal_cnt_by_item))
    for item_no in all_items:
        b_qty = bom_qty_by_item.get(item_no, 0)
        c_cnt = bal_cnt_by_item.get(item_no, 0)
        if b_qty > 0 and c_cnt == 0:
            defects.append(
                BomDefect(
                    defect_type="missing_balloon",
                    item_no=item_no,
                    bom_qty=b_qty,
                    balloon_count=0,
                )
            )
        elif b_qty == 0 and c_cnt > 0:
            defects.append(
                BomDefect(
                    defect_type="orphan_balloon",
                    item_no=item_no,
                    bom_qty=0,
                    balloon_count=c_cnt,
                )
            )
        elif b_qty != c_cnt:
            defects.append(
                BomDefect(
                    defect_type="qty_mismatch",
                    item_no=item_no,
                    bom_qty=b_qty,
                    balloon_count=c_cnt,
                )
            )
    return defects


def verify_drawing(record: DrawingRecord) -> VerifierResult:
    """Run all 5 deterministic engineering checks on a DrawingRecord."""
    errors: list[str] = []
    tb = record.title_block

    # 1. Schema validity
    schema_ok = True
    if not _DWG_RE.match(tb.drawing_number):
        schema_ok = False
        errors.append(f"invalid_drawing_number:{tb.drawing_number!r}")
    if not tb.revision.strip():
        schema_ok = False
        errors.append("missing_revision")
    if tb.unit not in _VALID_UNITS:
        schema_ok = False
        errors.append(f"invalid_unit:{tb.unit!r}")
    if tb.standard not in _VALID_STANDARDS:
        schema_ok = False
        errors.append(f"invalid_standard:{tb.standard!r}")
    if len(record.dimensions) == 0:
        schema_ok = False
        errors.append("no_dimensions")
    if len(record.bom_rows) == 0:
        schema_ok = False
        errors.append("no_bom_rows")

    # 2. Unit consistency
    unit_ok = tb.unit in _VALID_UNITS
    if unit_ok:
        for dim in record.dimensions:
            if dim.unit != tb.unit:
                unit_ok = False
                errors.append(f"dim_unit_mismatch:{dim.unit}!={tb.unit}")
        for frame in record.gdt_frames:
            if frame.unit != tb.unit:
                unit_ok = False
                errors.append(f"gdt_unit_mismatch:{frame.unit}!={tb.unit}")
    else:
        errors.append("unit_unverifiable")

    # 3. Tolerance bounds validity (lower <= upper, nominal > 0, zone > 0)
    tol_ok = len(record.dimensions) > 0
    for dim in record.dimensions:
        if not (
            math.isfinite(dim.nominal)
            and math.isfinite(dim.lower_tol)
            and math.isfinite(dim.upper_tol)
        ):
            tol_ok = False
            errors.append(
                f"non_finite_dimension:{dim.nominal}/{dim.lower_tol}/{dim.upper_tol}"
            )
            continue
        if dim.nominal <= 0.0:
            tol_ok = False
            errors.append(f"non_positive_nominal:{dim.nominal}")
        if dim.lower_tol > dim.upper_tol:
            tol_ok = False
            errors.append(f"inverted_tolerance:{dim.lower_tol}>{dim.upper_tol}")
    for frame in record.gdt_frames:
        if not math.isfinite(frame.tolerance_zone) or frame.tolerance_zone <= 0.0:
            tol_ok = False
            errors.append(f"invalid_gdt_zone:{frame.tolerance_zone}")

    # 4. BOM-balloon cross-check self-consistency
    implied = compute_implied_bom_defects(record)
    implied_set = {
        (d.defect_type, d.item_no, d.bom_qty, d.balloon_count) for d in implied
    }
    declared_set = {
        (d.defect_type, d.item_no, d.bom_qty, d.balloon_count)
        for d in record.bom_defects
    }
    non_pos_qty = any(row.qty <= 0 for row in record.bom_rows)
    if non_pos_qty:
        errors.append("non_positive_bom_qty")
    bom_ok = (len(record.bom_rows) > 0) and (not non_pos_qty) and (implied_set == declared_set)
    if not bom_ok and not non_pos_qty:
        errors.append("bom_defect_declaration_mismatch")

    # 5. GD&T datum reference integrity
    gdt_ok = len(record.gdt_frames) > 0
    if not gdt_ok:
        errors.append("no_gdt_frames")
    for frame in record.gdt_frames:
        if frame.symbol not in _VALID_GDT_SYMBOLS:
            gdt_ok = False
            errors.append(f"invalid_gdt_symbol:{frame.symbol!r}")
        if len(frame.datums) != len(set(frame.datums)):
            gdt_ok = False
            errors.append(f"duplicate_datums:{frame.datums}")
        declared_datums = set(record.datum_labels)
        for d in frame.datums:
            if not _DATUM_RE.match(d):
                gdt_ok = False
                errors.append(f"invalid_datum_letter:{d!r}")
            elif declared_datums and d not in declared_datums:
                gdt_ok = False
                errors.append(f"undeclared_datum:{d!r}")
        if frame.symbol == "flatness" and len(frame.datums) > 0:
            gdt_ok = False
            errors.append("flatness_must_not_have_datums")
        if frame.symbol != "flatness" and len(frame.datums) == 0:
            gdt_ok = False
            errors.append(f"missing_datums_for_{frame.symbol}")

    passed = schema_ok and unit_ok and tol_ok and bom_ok and gdt_ok
    return VerifierResult(
        sheet_id=record.sheet_id,
        schema_valid=schema_ok,
        unit_consistent=unit_ok,
        tolerance_bounds_valid=tol_ok,
        bom_balloon_consistent=bom_ok,
        gdt_datum_integrity=gdt_ok,
        passed=passed,
        errors=errors,
    )
