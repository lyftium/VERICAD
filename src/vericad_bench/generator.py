"""Deterministic synthetic engineering drawing generator (vector PDF + PNG + JSON GT)."""

from __future__ import annotations

import hashlib
import json
import math
import os
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from vericad_bench.layouts import (
    LAYOUT_FAMILIES,
    TEST_UNSEEN_LAYOUTS,
    TRAIN_LAYOUTS,
    Box,
    LayoutSpec,
)
from vericad_bench.pdf_writer import VectorPdfCanvas
from vericad_bench.schema import (
    BalloonCallout,
    BomDefect,
    BomRow,
    DimensionSpec,
    DrawingRecord,
    GdtFrame,
    ManifestEntry,
    TitleBlock,
)

PARTS_CATALOG: tuple[tuple[str, str], ...] = (
    ("Bracket", "Al 6061-T6"),
    ("Flange", "Steel 4140"),
    ("Spacer", "SS 304"),
    ("Hex Nut M8", "SS 304"),
    ("Socket Bolt M8", "Steel 4140"),
    ("Washer", "Brass C360"),
    ("Shaft", "Ti-6Al-4V"),
    ("Housing", "Al 6061-T6"),
    ("Plate", "Steel 4140"),
    ("Pin", "SS 304"),
)

REVISIONS: tuple[str, ...] = ("A", "B", "C", "D", "01", "02")
SCALES: tuple[str, ...] = ("1:1", "1:2", "2:1", "1:5")
STANDARDS: tuple[str, ...] = ("ASME Y14.5", "ISO 1101")

GDT_SYMBOLS: tuple[tuple[str, str, bool], ...] = (
    ("position", "POS", True),
    ("perpendicularity", "PERP", False),
    ("flatness", "FLAT", False),
    ("parallelism", "PARA", False),
    ("concentricity", "CONC", True),
)

_FONT_REGULAR_CANDIDATES: tuple[str, ...] = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
)
_FONT_BOLD_CANDIDATES: tuple[str, ...] = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
)


def _font_path(bold: bool) -> Path | None:
    directory = os.getenv("VERICAD_BENCH_FONT_DIR")
    if directory:
        path = Path(directory) / ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")
        if not path.is_file():
            raise FileNotFoundError(f"Missing benchmark font: {path.name}")
        return path
    candidates = _FONT_BOLD_CANDIDATES if bold else _FONT_REGULAR_CANDIDATES
    return next((Path(p) for p in candidates if Path(p).is_file()), None)


def font_receipt() -> dict[str, str]:
    receipt = {}
    for key, bold in (("regular", False), ("bold", True)):
        path = _font_path(bold)
        receipt[key] = (f"{path.name} {hashlib.sha256(path.read_bytes()).hexdigest()}"
                        if path else "Pillow default (uncontrolled)")
    return receipt


def _load_font(
    size: int, bold: bool = False
) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    path = _font_path(bold)
    if path:
        return ImageFont.truetype(str(path), size=size)
    return ImageFont.load_default()


def _format_dimension(spec: DimensionSpec) -> str:
    """Format a DimensionSpec into an authentic CAD callout string."""
    prefix = ""
    suffix = ""
    if spec.dim_type == "diameter":
        prefix = "DIA "
    elif spec.dim_type == "radius":
        prefix = "R"
    elif spec.dim_type == "angular":
        suffix = " DEG"

    decimals = 3 if spec.unit == "in" and spec.dim_type != "angular" else 2
    if spec.dim_type == "angular":
        decimals = 1

    if spec.tol_style == "bilateral":
        return (
            f"{prefix}{spec.nominal:.{decimals}f}{suffix} "
            f"+/-{spec.upper_tol:.{decimals}f}"
        )
    if spec.tol_style == "asymmetric":
        return (
            f"{prefix}{spec.nominal:.{decimals}f}{suffix} "
            f"+{spec.upper_tol:.{decimals}f}/{spec.lower_tol:.{decimals}f}"
        )
    hi = round(spec.nominal + spec.upper_tol, decimals)
    lo = round(spec.nominal + spec.lower_tol, decimals)
    return f"{prefix}{hi:.{decimals}f}/{lo:.{decimals}f}{suffix}"


def _sample_dimensions(rng: random.Random, unit: str) -> list[DimensionSpec]:
    """Generate 4-5 diverse dimensions covering linear, diameter, radius, angular."""
    dim_types = ["linear", "diameter", "radius", "angular"]
    if rng.random() < 0.5:
        dim_types.append("linear")
    tol_styles = ["bilateral", "asymmetric", "limit"]
    specs: list[DimensionSpec] = []

    for idx, dtype in enumerate(dim_types):
        style = tol_styles[idx % len(tol_styles)]
        if dtype == "angular":
            nom = round(rng.choice([30.0, 45.0, 60.0, 90.0, 120.0]), 1)
            if style == "bilateral":
                up = rng.choice([0.5, 1.0])
                lo = -up
            elif style == "asymmetric":
                up = 0.5
                lo = -0.2
            else:
                up = 0.5
                lo = -0.5
            dim_unit = unit
        elif unit == "in":
            base_choices = [0.500, 0.750, 1.250, 1.500, 2.000, 2.500, 3.250]
            nom = rng.choice(base_choices)
            if dtype == "radius":
                nom = rng.choice([0.125, 0.250, 0.375, 0.500])
            if style == "bilateral":
                up = rng.choice([0.005, 0.010])
                lo = -up
            elif style == "asymmetric":
                up = 0.008
                lo = -0.003
            else:
                up = 0.005
                lo = -0.005
            dim_unit = "in"
        else:
            base_choices = [12.0, 18.5, 24.0, 32.0, 45.0, 64.0, 80.0, 110.0]
            nom = rng.choice(base_choices)
            if dtype == "radius":
                nom = rng.choice([4.0, 6.0, 8.5, 12.0])
            if style == "bilateral":
                up = rng.choice([0.05, 0.10, 0.20])
                lo = -up
            elif style == "asymmetric":
                up = 0.08
                lo = -0.03
            else:
                up = 0.05
                lo = -0.05
            dim_unit = "mm"

        tmp = DimensionSpec(
            dim_type=dtype,
            nominal=nom,
            upper_tol=up,
            lower_tol=lo,
            unit=dim_unit,
            tol_style=style,
            raw_text="",
        )
        specs.append(
            DimensionSpec(
                dim_type=tmp.dim_type,
                nominal=tmp.nominal,
                upper_tol=tmp.upper_tol,
                lower_tol=tmp.lower_tol,
                unit=tmp.unit,
                tol_style=tmp.tol_style,
                raw_text=_format_dimension(tmp),
            )
        )
    return specs


def _sample_gdt_frames(
    rng: random.Random, unit: str
) -> tuple[list[GdtFrame], list[str]]:
    """Generate 1-2 GD&T Feature Control Frames and matching datum letters."""
    count = rng.choice([1, 2])
    chosen = rng.sample(list(GDT_SYMBOLS), k=count)
    frames: list[GdtFrame] = []
    used_datums: list[str] = []
    datum_pool = ["A", "B", "C"]

    for sym_name, _code, is_dia in chosen:
        if unit == "in":
            zone = rng.choice([0.002, 0.005, 0.010])
        else:
            zone = rng.choice([0.02, 0.05, 0.10])
        if sym_name == "flatness":
            datums: list[str] = []
            modifier: str | None = None
        else:
            n_dat = rng.choice([1, 2]) if sym_name != "position" else rng.choice([2, 3])
            datums = datum_pool[:n_dat]
            modifier = rng.choice(["MMC", "LMC", None]) if is_dia else None
        for d in datums:
            if d not in used_datums:
                used_datums.append(d)
        frames.append(
            GdtFrame(
                symbol=sym_name,
                tolerance_zone=zone,
                diameter_zone=is_dia,
                modifier=modifier,
                datums=datums,
                unit=unit,
            )
        )
    if not used_datums:
        used_datums = ["A"]
    return frames, used_datums


def _sample_bom_and_balloons(
    rng: random.Random,
    part_box: Box,
    inject_defect: bool,
) -> tuple[list[BomRow], list[BalloonCallout], list[BomDefect]]:
    """Sample 3-4 BOM rows, numbered balloons, and optional controlled consistency defect."""
    n_items = rng.choice([3, 4])
    picked = rng.sample(list(PARTS_CATALOG), k=n_items)
    bom_rows: list[BomRow] = []
    for idx, (pname, mat) in enumerate(picked, start=1):
        qty = rng.choice([1, 2, 3, 4])
        bom_rows.append(BomRow(item_no=idx, part_name=pname, qty=qty, material=mat))

    # Determine target balloon counts per item
    counts: dict[int, int] = {row.item_no: row.qty for row in bom_rows}
    defects: list[BomDefect] = []

    if inject_defect:
        defect_kind = rng.choice(["qty_mismatch", "missing_balloon", "orphan_balloon"])
        if defect_kind == "qty_mismatch":
            # Prefer a row with qty >= 2 (the classic "two labels, four nuts" case)
            candidates = [r for r in bom_rows if r.qty >= 2]
            target = rng.choice(candidates) if candidates else bom_rows[0]
            if target.qty >= 2:
                new_cnt = max(1, target.qty - rng.choice([1, 2]))
                if new_cnt == target.qty:
                    new_cnt = target.qty - 1
            else:
                new_cnt = target.qty + 1
            counts[target.item_no] = new_cnt
            defects.append(
                BomDefect(
                    defect_type="qty_mismatch",
                    item_no=target.item_no,
                    bom_qty=target.qty,
                    balloon_count=new_cnt,
                )
            )
        elif defect_kind == "missing_balloon":
            target = rng.choice(bom_rows)
            counts[target.item_no] = 0
            defects.append(
                BomDefect(
                    defect_type="missing_balloon",
                    item_no=target.item_no,
                    bom_qty=target.qty,
                    balloon_count=0,
                )
            )
        else:
            orphan_item = n_items + 1
            counts[orphan_item] = 1
            defects.append(
                BomDefect(
                    defect_type="orphan_balloon",
                    item_no=orphan_item,
                    bom_qty=0,
                    balloon_count=1,
                )
            )

    # Place balloons cleanly around the perimeter of the part geometry inside part_box
    balloon_items: list[int] = []
    for item_no in sorted(counts):
        for _ in range(counts[item_no]):
            balloon_items.append(item_no)

    balloons: list[BalloonCallout] = []
    n_bal = len(balloon_items)
    if n_bal > 0:
        cx = part_box.x + part_box.w * 0.50
        cy = part_box.y + part_box.h * 0.50
        rx = part_box.w * 0.39
        ry = part_box.h * 0.37
        for i, item_no in enumerate(balloon_items):
            angle = -math.pi * 0.85 + (2.0 * math.pi * i) / max(n_bal, 1)
            bx = round(cx + rx * math.cos(angle), 1)
            by = round(cy + ry * math.sin(angle), 1)
            bx = max(part_box.x + 28.0, min(part_box.x + part_box.w - 28.0, bx))
            by = max(part_box.y + 28.0, min(part_box.y + part_box.h - 28.0, by))
            balloons.append(BalloonCallout(item_no=item_no, x=bx, y=by))

    return bom_rows, balloons, defects


class _DualRenderer:
    """Renders identical geometry and text to both a vector PDF and a Pillow PNG."""

    def __init__(self, width: float, height: float, png_scale: float = 1.5) -> None:
        self.width = width
        self.height = height
        self.scale = png_scale
        self.pdf = VectorPdfCanvas(width, height)
        self.img = Image.new(
            "RGB",
            (int(round(width * png_scale)), int(round(height * png_scale))),
            color=(255, 255, 255),
        )
        self.draw = ImageDraw.Draw(self.img)

    def _px(self, v: float) -> float:
        return v * self.scale

    def rect(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        line_width: float = 1.2,
        fill_gray: float | None = None,
    ) -> None:
        self.pdf.draw_rect(x, y, w, h, line_width=line_width, fill_gray=fill_gray)
        x0, y0 = self._px(x), self._px(y)
        x1, y1 = self._px(x + w), self._px(y + h)
        fill_rgb: tuple[int, int, int] | None = None
        if fill_gray is not None:
            g = int(round(fill_gray * 255))
            fill_rgb = (g, g, g)
        self.draw.rectangle(
            (x0, y0, x1, y1),
            fill=fill_rgb,
            outline=(0, 0, 0),
            width=max(1, int(round(line_width * self.scale))),
        )

    def line(
        self,
        x1: float,
        y1: float,
        x2: float,
        y2: float,
        line_width: float = 1.0,
    ) -> None:
        self.pdf.draw_line(x1, y1, x2, y2, line_width=line_width)
        self.draw.line(
            [self._px(x1), self._px(y1), self._px(x2), self._px(y2)],
            fill=(0, 0, 0),
            width=max(1, int(round(line_width * self.scale))),
        )

    def circle(
        self,
        cx: float,
        cy: float,
        r: float,
        line_width: float = 1.2,
        fill_gray: float | None = None,
    ) -> None:
        self.pdf.draw_circle(cx, cy, r, line_width=line_width, fill_gray=fill_gray)
        x0, y0 = self._px(cx - r), self._px(cy - r)
        x1, y1 = self._px(cx + r), self._px(cy + r)
        fill_rgb: tuple[int, int, int] | None = None
        if fill_gray is not None:
            g = int(round(fill_gray * 255))
            fill_rgb = (g, g, g)
        self.draw.ellipse(
            [x0, y0, x1, y1],
            fill=fill_rgb,
            outline=(0, 0, 0),
            width=max(1, int(round(line_width * self.scale))),
        )

    def text(
        self,
        x: float,
        y: float,
        txt: str,
        font_size: float = 11.0,
        bold: bool = False,
    ) -> None:
        # PDF y is baseline; Pillow draw.text uses top-left anchor, so offset by ~0.82*font_size
        self.pdf.draw_text(x, y, txt, font_size=font_size, bold=bold)
        font = _load_font(max(10, int(round(font_size * self.scale))), bold=bold)
        self.draw.text(
            (self._px(x), self._px(y - font_size * 0.85)),
            txt,
            fill=(0, 0, 0),
            font=font,
        )

    def save(self, pdf_path: Path, png_path: Path) -> None:
        self.pdf.save(pdf_path)
        png_path.parent.mkdir(parents=True, exist_ok=True)
        self.img.save(png_path, format="PNG")


def _render_title_block(
    r: _DualRenderer, layout: LayoutSpec, tb: TitleBlock
) -> None:
    box = layout.title_box
    r.rect(box.x, box.y, box.w, box.h, line_width=1.6)
    r.rect(box.x, box.y, box.w, 24.0, line_width=1.2, fill_gray=0.92)
    r.text(box.x + 10.0, box.y + 17.0, "TITLE BLOCK", font_size=11.0, bold=True)

    l_dwg, l_rev, l_unit, l_scale, l_std = layout.title_labels

    if layout.title_style == "strip_inline":
        y1 = box.y + 52.0
        y2 = box.y + 84.0
        r.text(box.x + 12.0, y1, f"{l_dwg} {tb.drawing_number}", font_size=12.0, bold=True)
        r.text(box.x + 310.0, y1, f"{l_rev} {tb.revision}", font_size=11.5)
        r.text(box.x + 460.0, y1, f"{l_unit} {tb.unit}", font_size=11.5)
        r.text(box.x + 620.0, y1, f"{l_scale} {tb.scale}", font_size=11.5)
        r.text(box.x + 780.0, y1, f"{l_std} {tb.standard}", font_size=11.5)
        r.line(box.x, box.y + 64.0, box.x + box.w, box.y + 64.0, line_width=0.8)
        r.text(box.x + 12.0, y2, tb.general_tolerance, font_size=10.5)
    elif layout.title_style == "stacked_two_line":
        # Unseen layout L5: header labels on one row, values directly below!
        cols = [
            box.x + 12.0,
            box.x + 195.0,
            box.x + 275.0,
            box.x + 355.0,
            box.x + 445.0,
        ]
        y_hdr = box.y + 50.0
        y_val = box.y + 78.0
        for cx, lbl in zip(cols, (l_dwg, l_rev, l_unit, l_scale, l_std)):
            r.text(cx, y_hdr, lbl, font_size=10.5, bold=True)
        r.line(box.x, box.y + 58.0, box.x + box.w, box.y + 58.0, line_width=0.8)
        for cx, val in zip(
            cols,
            (tb.drawing_number, tb.revision, tb.unit, tb.scale, tb.standard),
        ):
            r.text(cx, y_val, val, font_size=11.5, bold=(cx == cols[0]))
        r.line(box.x, box.y + 92.0, box.x + box.w, box.y + 92.0, line_width=0.8)
        r.text(box.x + 12.0, box.y + 118.0, tb.general_tolerance, font_size=10.5)
    else:
        # kv_inline or abbrev_kv
        rows = [
            (l_dwg, tb.drawing_number),
            (l_rev, tb.revision),
            (l_unit, tb.unit),
            (l_scale, tb.scale),
            (l_std, tb.standard),
        ]
        y = box.y + 48.0
        for lbl, val in rows:
            r.text(box.x + 12.0, y, f"{lbl} {val}", font_size=11.5, bold=(lbl == l_dwg))
            y += 26.0
        r.line(box.x, y - 14.0, box.x + box.w, y - 14.0, line_width=0.8)
        r.text(box.x + 12.0, y + 6.0, tb.general_tolerance, font_size=10.0)


def _render_bom(r: _DualRenderer, layout: LayoutSpec, bom_rows: list[BomRow]) -> None:
    box = layout.bom_box
    r.rect(box.x, box.y, box.w, box.h, line_width=1.4)
    r.rect(box.x, box.y, box.w, 24.0, line_width=1.0, fill_gray=0.92)
    r.text(box.x + 10.0, box.y + 17.0, "BILL OF MATERIALS", font_size=11.0, bold=True)

    # Column widths proportional to logical key
    w_map = {
        "item_no": 0.14,
        "qty": 0.14,
        "part_name": 0.40,
        "material": 0.32,
    }
    col_x: list[float] = []
    cur_x = box.x + 8.0
    usable_w = box.w - 16.0
    for key in layout.bom_columns:
        col_x.append(cur_x)
        cur_x += usable_w * w_map[key]

    y_hdr = box.y + 46.0
    for cx, hdr in zip(col_x, layout.bom_headers):
        r.text(cx, y_hdr, hdr, font_size=10.5, bold=True)
    r.line(box.x, y_hdr + 7.0, box.x + box.w, y_hdr + 7.0, line_width=1.0)

    y = y_hdr + 30.0
    for row in bom_rows:
        vals = {
            "item_no": str(row.item_no),
            "part_name": row.part_name,
            "qty": str(row.qty),
            "material": row.material,
        }
        for cx, key in zip(col_x, layout.bom_columns):
            r.text(cx, y, vals[key], font_size=10.5)
        r.line(box.x, y + 7.0, box.x + box.w, y + 7.0, line_width=0.5)
        y += 28.0


def _render_gdt(
    r: _DualRenderer, layout: LayoutSpec, frames: list[GdtFrame]
) -> None:
    box = layout.gdt_box
    r.rect(box.x, box.y, box.w, box.h, line_width=1.4)
    r.rect(box.x, box.y, box.w, 24.0, line_width=1.0, fill_gray=0.92)
    r.text(
        box.x + 10.0,
        box.y + 17.0,
        "GD&T FEATURE CONTROL FRAMES",
        font_size=10.5,
        bold=True,
    )

    sym_code_map = {name: code for name, code, _ in GDT_SYMBOLS}
    y = box.y + 40.0
    for frame in frames:
        code = sym_code_map.get(frame.symbol, frame.symbol.upper()[:4])
        decimals = 3 if frame.unit == "in" else 2
        dia_str = "DIA " if frame.diameter_zone else ""
        mod_str = f" {frame.modifier}" if frame.modifier else ""
        zone_txt = f"{dia_str}{frame.tolerance_zone:.{decimals}f}{mod_str}"
        datum_cells = frame.datums if frame.datums else ["-"]
        cells = [code, zone_txt] + datum_cells

        cx = box.x + 12.0
        cell_h = 28.0
        cell_widths = [56.0, 125.0] + [34.0 for _ in datum_cells]
        for txt, cw in zip(cells, cell_widths):
            r.rect(cx, y, cw, cell_h, line_width=1.1)
            r.text(cx + 6.0, y + 19.0, txt, font_size=10.5, bold=(txt == code))
            cx += cw
        y += 42.0


def _render_part_view(
    r: _DualRenderer,
    layout: LayoutSpec,
    dims: list[DimensionSpec],
    balloons: list[BalloonCallout],
    datums: list[str],
) -> None:
    box = layout.part_box
    r.rect(box.x, box.y, box.w, box.h, line_width=1.4)
    r.text(box.x + 10.0, box.y + 20.0, "PART VIEW", font_size=10.5, bold=True)

    # Central mechanical part silhouette (flanged bracket with bore & mounting holes)
    px = box.x + box.w * 0.24
    py = box.y + box.h * 0.28
    pw = box.w * 0.48
    ph = box.h * 0.42
    r.rect(px, py, pw, ph, line_width=1.8, fill_gray=0.97)
    r.circle(px + pw * 0.50, py + ph * 0.50, min(pw, ph) * 0.22, line_width=1.5)
    r.circle(px + pw * 0.16, py + ph * 0.22, 8.0, line_width=1.2)
    r.circle(px + pw * 0.84, py + ph * 0.22, 8.0, line_width=1.2)
    r.circle(px + pw * 0.16, py + ph * 0.78, 8.0, line_width=1.2)
    r.circle(px + pw * 0.84, py + ph * 0.78, 8.0, line_width=1.2)

    # Datum labels along part edges
    datum_positions = [
        (px + pw * 0.50, py + ph + 18.0),
        (px - 24.0, py + ph * 0.50),
        (px + pw + 12.0, py + ph * 0.50),
    ]
    for d_lbl, (dx, dy) in zip(datums, datum_positions):
        r.rect(dx - 11.0, dy - 11.0, 22.0, 22.0, line_width=1.2, fill_gray=0.94)
        r.text(dx - 5.0, dy + 4.0, d_lbl, font_size=11.0, bold=True)

    # Dimension callouts placed cleanly in dedicated bands inside part_box
    dim_x = box.x + 14.0
    dim_y = box.y + box.h - 22.0 * len(dims) - 8.0
    for d in dims:
        r.text(dim_x, dim_y, f"DIM: {d.raw_text}", font_size=10.5)
        dim_y += 20.0

    # Balloon callouts with leader lines to part center
    part_cx = px + pw * 0.50
    part_cy = py + ph * 0.50
    for bal in balloons:
        # Leader line from balloon edge toward part
        dx = part_cx - bal.x
        dy = part_cy - bal.y
        dist = max(1.0, math.hypot(dx, dy))
        lx1 = bal.x + (dx / dist) * 16.0
        ly1 = bal.y + (dy / dist) * 16.0
        lx2 = bal.x + (dx / dist) * min(dist * 0.45, 42.0)
        ly2 = bal.y + (dy / dist) * min(dist * 0.45, 42.0)
        r.line(lx1, ly1, lx2, ly2, line_width=0.9)
        r.circle(bal.x, bal.y, 15.0, line_width=1.3, fill_gray=1.0)
        r.text(bal.x - 10.0, bal.y + 4.5, f"B{bal.item_no}", font_size=10.5, bold=True)


def plan_layout_schedule(num_sheets: int) -> list[str]:
    """Build deterministic layout schedule: 2/3 train (4 families), 1/3 unseen (2 families)."""
    if num_sheets == 20:
        n_train = 12
        n_test = 8
    else:
        n_test = max(2, round(num_sheets / 3.0))
        n_train = max(4, num_sheets - n_test)

    schedule: list[str] = []
    for i in range(n_train):
        schedule.append(TRAIN_LAYOUTS[i % len(TRAIN_LAYOUTS)])
    for i in range(n_test):
        schedule.append(TEST_UNSEEN_LAYOUTS[i % len(TEST_UNSEEN_LAYOUTS)])
    return schedule


def generate_dataset(
    output_dir: Path,
    num_sheets: int = 240,
    seed: int = 20261225,
    defect_rate: float = 0.35,
    png_scale: float = 1.5,
) -> list[ManifestEntry]:
    """Generate synthetic CAD drawings (PDF + PNG + GT JSON + manifest.jsonl)."""
    output_dir.mkdir(parents=True, exist_ok=True)
    pdf_dir = output_dir / "pdfs"
    png_dir = output_dir / "pngs"
    gt_dir = output_dir / "ground_truth"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    png_dir.mkdir(parents=True, exist_ok=True)
    gt_dir.mkdir(parents=True, exist_ok=True)

    rng = random.Random(seed)
    schedule = plan_layout_schedule(num_sheets)
    entries: list[ManifestEntry] = []

    for idx, layout_name in enumerate(schedule, start=1):
        layout = LAYOUT_FAMILIES[layout_name]
        sheet_id = f"SYN-2026-{idx:04d}"
        unit = "in" if rng.random() < 0.35 else "mm"
        rev = rng.choice(REVISIONS)
        scale = rng.choice(SCALES)
        std = rng.choice(STANDARDS)
        gen_tol = (
            "UNLESS OTHERWISE SPECIFIED: +/-0.005 in"
            if unit == "in"
            else "UNLESS OTHERWISE SPECIFIED: +/-0.10 mm"
        )
        tb = TitleBlock(
            drawing_number=sheet_id,
            revision=rev,
            unit=unit,
            scale=scale,
            standard=std,
            general_tolerance=gen_tol,
        )
        dims = _sample_dimensions(rng, unit)
        gdt_frames, datums = _sample_gdt_frames(rng, unit)
        inject_defect = rng.random() < defect_rate
        bom_rows, balloons, defects = _sample_bom_and_balloons(
            rng, layout.part_box, inject_defect
        )

        record = DrawingRecord(
            sheet_id=sheet_id,
            layout_family=layout.name,
            split=layout.split,
            title_block=tb,
            dimensions=dims,
            gdt_frames=gdt_frames,
            bom_rows=bom_rows,
            balloons=balloons,
            bom_defects=defects,
            datum_labels=datums,
        )

        renderer = _DualRenderer(layout.page_w, layout.page_h, png_scale=png_scale)
        # Outer drawing border
        renderer.rect(18.0, 18.0, layout.page_w - 36.0, layout.page_h - 36.0, line_width=2.0)
        _render_part_view(renderer, layout, dims, balloons, datums)
        _render_title_block(renderer, layout, tb)
        _render_bom(renderer, layout, bom_rows)
        _render_gdt(renderer, layout, gdt_frames)

        pdf_path = pdf_dir / f"{sheet_id}.pdf"
        png_path = png_dir / f"{sheet_id}.png"
        gt_path = gt_dir / f"{sheet_id}.json"

        renderer.save(pdf_path, png_path)
        gt_path.write_text(json.dumps(record.to_dict(), indent=2, sort_keys=True) + "\n")

        entries.append(
            ManifestEntry(
                sheet_id=sheet_id,
                drawing_number=sheet_id,
                layout_family=layout.name,
                split=layout.split,
                pdf_path=str(pdf_path),
                png_path=str(png_path),
                gt_path=str(gt_path),
                has_bom_defect=len(defects) > 0,
            )
        )

    manifest_path = output_dir / "manifest.jsonl"
    manifest_lines = [json.dumps(e.to_dict(), sort_keys=True) for e in entries]
    manifest_path.write_text("\n".join(manifest_lines) + "\n")
    return entries
