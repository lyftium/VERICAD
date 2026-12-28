"""Scorer for Task 1 (field extraction), Task 2 (BOM consistency), Task 3 (tolerances)."""

from __future__ import annotations

from dataclasses import asdict, dataclass

from vericad_bench.schema import (
    BomRow,
    DimensionSpec,
    DrawingRecord,
    GdtFrame,
)
from vericad_bench.verifier import verify_drawing


def _dim_key(d: DimensionSpec) -> tuple[str, float, float, float]:
    return (
        d.dim_type,
        round(d.nominal_mm, 2),
        round(d.upper_tol_mm, 3),
        round(d.lower_tol_mm, 3),
    )


def _gdt_key(g: GdtFrame) -> tuple[str, float, bool, str | None, tuple[str, ...]]:
    return (
        g.symbol,
        round(g.tolerance_zone, 3),
        g.diameter_zone,
        g.modifier,
        tuple(g.datums),
    )


def _bom_key(b: BomRow) -> tuple[int, str, int, str]:
    return (b.item_no, b.part_name.strip().lower(), b.qty, b.material.strip().lower())


def _multiset_f1(gt_keys: list[object], pred_keys: list[object]) -> tuple[float, bool]:
    """Compute multiset F1 and exact-match boolean."""
    if not gt_keys and not pred_keys:
        return 1.0, True
    if not gt_keys or not pred_keys:
        return 0.0, False
    gt_counts: dict[object, int] = {}
    for k in gt_keys:
        gt_counts[k] = gt_counts.get(k, 0) + 1
    pred_counts: dict[object, int] = {}
    for k in pred_keys:
        pred_counts[k] = pred_counts.get(k, 0) + 1
    tp = 0
    for k, cnt in pred_counts.items():
        tp += min(cnt, gt_counts.get(k, 0))
    prec = tp / len(pred_keys)
    rec = tp / len(gt_keys)
    f1 = (2.0 * prec * rec / (prec + rec)) if (prec + rec) > 0.0 else 0.0
    exact = gt_counts == pred_counts
    return f1, exact


@dataclass(frozen=True)
class SplitMetrics:
    split: str
    n_sheets: int
    # Task 1: Title block per-field accuracy
    dwg_no_acc: float
    revision_acc: float
    unit_acc: float
    standard_acc: float
    title_block_exact: float
    # Task 1: Structured elements
    balloon_id_f1: float
    balloon_id_exact: float
    bom_row_f1: float
    bom_exact: float
    full_sheet_exact: float
    # Task 2: BOM callout <-> quantity consistency
    bom_defect_precision: float
    bom_defect_recall: float
    bom_defect_f1: float
    bom_defect_exact_type_acc: float
    # Task 3: Tolerance & GD&T parsing (unified mm)
    dim_tolerance_f1: float
    dim_tolerance_exact: float
    gdt_frame_f1: float
    gdt_frame_exact: float
    # Deterministic verifier
    verifier_pass_rate: float

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def score_split(
    split_name: str,
    gt_records: list[DrawingRecord],
    pred_records: list[DrawingRecord],
) -> SplitMetrics:
    """Compute Task 1, Task 2, Task 3, and Verifier metrics over a split."""
    n = len(gt_records)
    if n == 0:
        return SplitMetrics(
            split=split_name,
            n_sheets=0,
            dwg_no_acc=0.0,
            revision_acc=0.0,
            unit_acc=0.0,
            standard_acc=0.0,
            title_block_exact=0.0,
            balloon_id_f1=0.0,
            balloon_id_exact=0.0,
            bom_row_f1=0.0,
            bom_exact=0.0,
            full_sheet_exact=0.0,
            bom_defect_precision=0.0,
            bom_defect_recall=0.0,
            bom_defect_f1=0.0,
            bom_defect_exact_type_acc=0.0,
            dim_tolerance_f1=0.0,
            dim_tolerance_exact=0.0,
            gdt_frame_f1=0.0,
            gdt_frame_exact=0.0,
            verifier_pass_rate=0.0,
        )

    pred_by_id = {p.sheet_id: p for p in pred_records}

    dwg_ok = 0
    rev_ok = 0
    unit_ok = 0
    std_ok = 0
    tb_exact = 0
    balloon_f1_sum = 0.0
    balloon_ex = 0
    bom_f1_sum = 0.0
    bom_ex = 0
    dim_f1_sum = 0.0
    dim_ex = 0
    gdt_f1_sum = 0.0
    gdt_ex = 0
    full_ex = 0
    ver_pass = 0

    # Task 2 defect detection counts (sheet-level defective detection + exact defect-type match)
    def_tp = 0
    def_fp = 0
    def_fn = 0
    def_exact_type = 0

    for gt in gt_records:
        pred = pred_by_id.get(gt.sheet_id)
        if pred is None:
            gt_def_set = {(d.defect_type, d.item_no) for d in gt.bom_defects}
            def_fn += len(gt_def_set)
            continue
        gt_tb = gt.title_block
        pr_tb = pred.title_block

        m_dwg = pr_tb.drawing_number.strip() == gt_tb.drawing_number.strip()
        m_rev = pr_tb.revision.strip().upper() == gt_tb.revision.strip().upper()
        m_unit = pr_tb.unit.strip().lower() == gt_tb.unit.strip().lower()
        m_std = pr_tb.standard.strip().upper() == gt_tb.standard.strip().upper()

        dwg_ok += int(m_dwg)
        rev_ok += int(m_rev)
        unit_ok += int(m_unit)
        std_ok += int(m_std)
        m_tb = m_dwg and m_rev and m_unit and m_std
        tb_exact += int(m_tb)

        b_f1, b_exact = _multiset_f1(
            [_bom_key(b) for b in gt.bom_rows],
            [_bom_key(b) for b in pred.bom_rows],
        )
        bom_f1_sum += b_f1
        bom_ex += int(b_exact)

        d_f1, d_exact = _multiset_f1(
            [_dim_key(d) for d in gt.dimensions],
            [_dim_key(d) for d in pred.dimensions],
        )
        dim_f1_sum += d_f1
        dim_ex += int(d_exact)

        g_f1, g_exact = _multiset_f1(
            [_gdt_key(g) for g in gt.gdt_frames],
            [_gdt_key(g) for g in pred.gdt_frames],
        )
        gdt_f1_sum += g_f1
        gdt_ex += int(g_exact)

        gt_def_set = {(d.defect_type, d.item_no) for d in gt.bom_defects}
        pr_def_set = {(d.defect_type, d.item_no) for d in pred.bom_defects}
        def_tp += len(gt_def_set & pr_def_set)
        def_fp += len(pr_def_set - gt_def_set)
        def_fn += len(gt_def_set - pr_def_set)
        m_def = gt_def_set == pr_def_set
        def_exact_type += int(m_def)

        # Keep repeated item IDs. A parts-list row can have several callouts.
        id_f1, id_exact = _multiset_f1(
            [b.item_no for b in gt.balloons], [b.item_no for b in pred.balloons]
        )
        balloon_f1_sum += id_f1
        balloon_ex += int(id_exact)
        if m_tb and b_exact and d_exact and g_exact and m_def and id_exact:
            full_ex += 1

        if verify_drawing(pred).passed:
            ver_pass += 1

    if (def_tp + def_fp) > 0:
        def_prec = def_tp / (def_tp + def_fp)
    else:
        def_prec = 1.0 if (def_tp + def_fn) == 0 else 0.0
    def_rec = def_tp / (def_tp + def_fn) if (def_tp + def_fn) > 0 else 1.0
    def_f1 = (
        (2.0 * def_prec * def_rec / (def_prec + def_rec))
        if (def_prec + def_rec) > 0.0
        else 0.0
    )

    return SplitMetrics(
        split=split_name,
        n_sheets=n,
        dwg_no_acc=round(dwg_ok / n, 4),
        revision_acc=round(rev_ok / n, 4),
        unit_acc=round(unit_ok / n, 4),
        standard_acc=round(std_ok / n, 4),
        title_block_exact=round(tb_exact / n, 4),
        balloon_id_f1=round(balloon_f1_sum / n, 4),
        balloon_id_exact=round(balloon_ex / n, 4),
        bom_row_f1=round(bom_f1_sum / n, 4),
        bom_exact=round(bom_ex / n, 4),
        full_sheet_exact=round(full_ex / n, 4),
        bom_defect_precision=round(def_prec, 4),
        bom_defect_recall=round(def_rec, 4),
        bom_defect_f1=round(def_f1, 4),
        bom_defect_exact_type_acc=round(def_exact_type / n, 4),
        dim_tolerance_f1=round(dim_f1_sum / n, 4),
        dim_tolerance_exact=round(dim_ex / n, 4),
        gdt_frame_f1=round(gdt_f1_sum / n, 4),
        gdt_frame_exact=round(gdt_ex / n, 4),
        verifier_pass_rate=round(ver_pass / n, 4),
    )
