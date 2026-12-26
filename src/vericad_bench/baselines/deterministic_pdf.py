"""Deterministic vector-PDF baseline tuned on the training layout families (L1-L4).

Intentionally uses inline key-value label rules and standard BOM column order
observed in the training split so that unseen layout families (L5-L6) measure
genuine out-of-distribution layout generalization.
"""

from __future__ import annotations

import re
from pathlib import Path

from vericad_bench.pdf_writer import PdfTextSpan, extract_pdf_text_spans
from vericad_bench.schema import (
    BalloonCallout,
    BomRow,
    DimensionSpec,
    DrawingRecord,
    GdtFrame,
    PredictorInput,
    TitleBlock,
)
from vericad_bench.verifier import compute_implied_bom_defects

# Train-family title-block inline label patterns (L1-L4)
_DWG_RE = re.compile(
    r"(?:DWG\.?\s*NO\.?|DRAWING\s+NO|DOC\s+ID)\s*:\s*(SYN-\d{4}-\d{4})",
    re.IGNORECASE,
)
_REV_RE = re.compile(
    r"(?:REV\.?|REVISION)\s*:\s*([A-Z0-9]{1,3})\b",
    re.IGNORECASE,
)
_UNIT_RE = re.compile(
    r"(?:UNITS?|MEAS\s+UNIT)\s*:\s*(mm|in)\b",
    re.IGNORECASE,
)
_SCALE_RE = re.compile(
    r"SCALE\s*:\s*(\d+:\d+)",
    re.IGNORECASE,
)
_STD_RE = re.compile(
    r"(?:STD|STANDARD|SPEC)\s*:\s*(ASME\s+Y14\.5|ISO\s+1101)",
    re.IGNORECASE,
)
_GEN_TOL_RE = re.compile(r"(UNLESS\s+OTHERWISE\s+SPECIFIED:.*)", re.IGNORECASE)
_DWG_FALLBACK_RE = re.compile(r"\b(SYN-\d{4}-\d{4})\b")
_STD_FALLBACK_RE = re.compile(r"\b(ASME\s+Y14\.5|ISO\s+1101)\b", re.IGNORECASE)

# Dimension callouts
_DIM_BILAT_RE = re.compile(
    r"DIM:\s*(DIA\s+|R)?(\d+(?:\.\d+)?)(?:\s+DEG)?\s*\+/-\s*(\d+(?:\.\d+)?)",
    re.IGNORECASE,
)
_DIM_ASYM_RE = re.compile(
    r"DIM:\s*(DIA\s+|R)?(\d+(?:\.\d+)?)(?:\s+DEG)?\s*"
    r"([+-]\d+(?:\.\d+)?)/([+-]\d+(?:\.\d+)?)",
    re.IGNORECASE,
)
_DIM_LIMIT_RE = re.compile(
    r"DIM:\s*(DIA\s+|R)?(\d+(?:\.\d+)?)/(\d+(?:\.\d+)?)(\s+DEG)?",
    re.IGNORECASE,
)

# Balloon callouts (B1..B9)
_BALLOON_RE = re.compile(r"^B(\d{1,2})$")

# GD&T symbol codes
_CODE_TO_SYM: dict[str, str] = {
    "POS": "position",
    "PERP": "perpendicularity",
    "FLAT": "flatness",
    "PARA": "parallelism",
    "CONC": "concentricity",
}
_GDT_ZONE_RE = re.compile(
    r"^(DIA\s+)?(\d+(?:\.\d+)?)(?:\s+(MMC|LMC))?$",
    re.IGNORECASE,
)


def _infer_dim_type(prefix: str | None, text: str) -> str:
    if "DEG" in text.upper():
        return "angular"
    if prefix:
        p = prefix.strip().upper()
        if p == "DIA":
            return "diameter"
        if p == "R":
            return "radius"
    return "linear"


def _group_spans_by_row(
    spans: list[PdfTextSpan], y_tol: float = 8.0
) -> list[list[PdfTextSpan]]:
    """Group text spans with similar y-coordinates into left-to-right rows."""
    if not spans:
        return []
    ordered = sorted(spans, key=lambda s: (s.y, s.x))
    rows: list[list[PdfTextSpan]] = [[ordered[0]]]
    for sp in ordered[1:]:
        if abs(sp.y - rows[-1][0].y) <= y_tol:
            rows[-1].append(sp)
        else:
            rows.append([sp])
    for row in rows:
        row.sort(key=lambda s: s.x)
    return rows


def parse_spans_to_record(
    entry: PredictorInput,
    spans: list[PdfTextSpan],
) -> DrawingRecord:
    """Parse positioned text spans (from vector PDF or OCR) into a DrawingRecord."""
    full_lines = [" ".join(sp.text for sp in row) for row in _group_spans_by_row(spans)]
    joined = "\n".join(full_lines)

    # --- 1. Title block (inline rules tuned on L1-L4) ---
    m_dwg = _DWG_RE.search(joined) or _DWG_FALLBACK_RE.search(joined)
    m_rev = _REV_RE.search(joined)
    m_unit = _UNIT_RE.search(joined)
    m_scale = _SCALE_RE.search(joined)
    m_std = _STD_RE.search(joined) or _STD_FALLBACK_RE.search(joined)
    m_gtol = _GEN_TOL_RE.search(joined)

    unit = m_unit.group(1).lower() if m_unit else ""
    tb = TitleBlock(
        drawing_number=m_dwg.group(1) if m_dwg else "",
        revision=m_rev.group(1).upper() if m_rev else "",
        unit=unit,
        scale=m_scale.group(1) if m_scale else "",
        standard=re.sub(r"\s+", " ", m_std.group(1).upper()) if m_std else "",
        general_tolerance=m_gtol.group(1).strip() if m_gtol else "",
    )

    dim_unit = unit if unit in ("mm", "in") else "mm"

    # --- 2. Dimensions & tolerances ---
    dims: list[DimensionSpec] = []
    for sp in spans:
        txt = sp.text.strip()
        if not txt.upper().startswith("DIM:"):
            continue
        m_b = _DIM_BILAT_RE.search(txt)
        if m_b:
            dtype = _infer_dim_type(m_b.group(1), txt)
            nom = float(m_b.group(2))
            tol = float(m_b.group(3))
            dims.append(
                DimensionSpec(
                    dim_type=dtype,
                    nominal=nom,
                    upper_tol=tol,
                    lower_tol=-tol,
                    unit=dim_unit,
                    tol_style="bilateral",
                    raw_text=txt,
                )
            )
            continue
        m_a = _DIM_ASYM_RE.search(txt)
        if m_a:
            dtype = _infer_dim_type(m_a.group(1), txt)
            dims.append(
                DimensionSpec(
                    dim_type=dtype,
                    nominal=float(m_a.group(2)),
                    upper_tol=float(m_a.group(3)),
                    lower_tol=float(m_a.group(4)),
                    unit=dim_unit,
                    tol_style="asymmetric",
                    raw_text=txt,
                )
            )
            continue
        m_l = _DIM_LIMIT_RE.search(txt)
        if m_l:
            dtype = _infer_dim_type(m_l.group(1), txt)
            hi = float(m_l.group(2))
            lo = float(m_l.group(3))
            nom = round((hi + lo) / 2.0, 4)
            up = round(hi - nom, 4)
            dn = round(lo - nom, 4)
            dims.append(
                DimensionSpec(
                    dim_type=dtype,
                    nominal=nom,
                    upper_tol=up,
                    lower_tol=dn,
                    unit=dim_unit,
                    tol_style="limit",
                    raw_text=txt,
                )
            )

    # --- 3. GD&T Feature Control Frames ---
    rows = _group_spans_by_row(spans, y_tol=8.0)
    gdt_frames: list[GdtFrame] = []
    for row in rows:
        for i, sp in enumerate(row):
            code = sp.text.strip().upper()
            if code in _CODE_TO_SYM and i + 1 < len(row):
                zone_sp = row[i + 1]
                if 20.0 <= (zone_sp.x - sp.x) <= 160.0:
                    mz = _GDT_ZONE_RE.match(zone_sp.text.strip())
                    if mz:
                        is_dia = mz.group(1) is not None
                        zone_val = float(mz.group(2))
                        mod = mz.group(3).upper() if mz.group(3) else None
                        datums: list[str] = []
                        prev_x = zone_sp.x
                        for d_sp in row[i + 2:i + 6]:
                            if d_sp.x - prev_x > 165.0:
                                break
                            dt = d_sp.text.strip().upper()
                            if dt in ("A", "B", "C", "D", "E"):
                                datums.append(dt)
                                prev_x = d_sp.x
                            elif dt == "-":
                                prev_x = d_sp.x
                                break
                        gdt_frames.append(
                            GdtFrame(
                                symbol=_CODE_TO_SYM[code],
                                tolerance_zone=zone_val,
                                diameter_zone=is_dia,
                                modifier=mod,
                                datums=datums,
                                unit=dim_unit,
                            )
                        )

    # --- 4. BOM table (standard train column order: ITEM | PART NAME | QTY | MATERIAL) ---
    bom_rows: list[BomRow] = []
    bom_hdr_box: tuple[float, float, float] | None = None
    for row in rows:
        row_upper = [s.text.strip().upper() for s in row]
        if "ITEM" in row_upper and "PART NAME" in row_upper and "QTY" in row_upper:
            min_x = min(s.x for s in row) - 20.0
            max_x = max(s.x for s in row) + 160.0
            bom_hdr_box = (min_x, max_x, row[0].y)
            break

    if bom_hdr_box is not None:
        bx0, bx1, by_hdr = bom_hdr_box
        for row in rows:
            ry = row[0].y
            if ry <= by_hdr + 8.0 or ry > by_hdr + 200.0:
                continue
            cells = [s for s in row if bx0 <= s.x <= bx1]
            if len(cells) >= 4:
                c0 = cells[0].text.strip()
                c1 = cells[1].text.strip()
                c2 = cells[2].text.strip()
                c3 = cells[3].text.strip()
                if c0.isdigit() and c2.isdigit():
                    bom_rows.append(
                        BomRow(
                            item_no=int(c0),
                            part_name=c1,
                            qty=int(c2),
                            material=c3,
                        )
                    )

    # --- 5. Callout balloons ---
    balloons: list[BalloonCallout] = []
    for sp in spans:
        mb = _BALLOON_RE.match(sp.text.strip().upper())
        if mb:
            balloons.append(
                BalloonCallout(item_no=int(mb.group(1)), x=sp.x, y=sp.y)
            )

    draft = DrawingRecord(
        sheet_id=entry.sheet_id,
        layout_family=entry.layout_family,
        split=entry.split,
        title_block=tb,
        dimensions=dims,
        gdt_frames=gdt_frames,
        bom_rows=bom_rows,
        balloons=balloons,
        bom_defects=[],
    )
    defects = compute_implied_bom_defects(draft) if bom_rows else []
    return DrawingRecord(
        sheet_id=draft.sheet_id,
        layout_family=draft.layout_family,
        split=draft.split,
        title_block=draft.title_block,
        dimensions=draft.dimensions,
        gdt_frames=draft.gdt_frames,
        bom_rows=draft.bom_rows,
        balloons=draft.balloons,
        bom_defects=defects,
    )


class DeterministicPdfBaseline:
    """Pure-Python vector PDF positional parser baseline."""

    name: str = "deterministic_pdf"

    def is_available(self) -> bool:
        return True

    def predict(self, entry: PredictorInput) -> DrawingRecord:
        _w, _h, spans = extract_pdf_text_spans(Path(entry.pdf_path))
        return parse_spans_to_record(entry, spans)
