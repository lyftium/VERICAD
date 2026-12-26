"""Six distinct engineering-drawing layout families with strict train/unseen split."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Box:
    """Rectangle in PDF/canvas points (origin top-left for layout math)."""

    x: float
    y: float
    w: float
    h: float


@dataclass(frozen=True)
class LayoutSpec:
    name: str
    split: str  # "train" or "test_unseen_layout"
    page_w: float
    page_h: float
    part_box: Box
    title_box: Box
    bom_box: Box
    gdt_box: Box
    title_style: str  # "kv_inline" | "strip_inline" | "stacked_two_line" | "abbrev_kv"
    title_labels: tuple[str, str, str, str, str]  # dwg, rev, unit, scale, std
    bom_columns: tuple[str, str, str, str]  # logical keys: item_no, part_name, qty, material
    bom_headers: tuple[str, str, str, str]  # printed column headers


PAGE_W: float = 1100.0
PAGE_H: float = 780.0

LAYOUT_FAMILIES: dict[str, LayoutSpec] = {
    "L1_ansi_bottom_right": LayoutSpec(
        name="L1_ansi_bottom_right",
        split="train",
        page_w=PAGE_W,
        page_h=PAGE_H,
        part_box=Box(40.0, 40.0, 620.0, 520.0),
        title_box=Box(680.0, 520.0, 380.0, 220.0),
        bom_box=Box(680.0, 40.0, 380.0, 240.0),
        gdt_box=Box(40.0, 580.0, 620.0, 160.0),
        title_style="kv_inline",
        title_labels=("DWG NO:", "REV:", "UNITS:", "SCALE:", "STD:"),
        bom_columns=("item_no", "part_name", "qty", "material"),
        bom_headers=("ITEM", "PART NAME", "QTY", "MATERIAL"),
    ),
    "L2_iso_bottom_strip": LayoutSpec(
        name="L2_iso_bottom_strip",
        split="train",
        page_w=PAGE_W,
        page_h=PAGE_H,
        part_box=Box(440.0, 40.0, 620.0, 420.0),
        title_box=Box(40.0, 620.0, 1020.0, 120.0),
        bom_box=Box(40.0, 40.0, 380.0, 250.0),
        gdt_box=Box(40.0, 320.0, 380.0, 240.0),
        title_style="strip_inline",
        title_labels=("DRAWING NO:", "REVISION:", "UNIT:", "SCALE:", "STANDARD:"),
        bom_columns=("item_no", "part_name", "qty", "material"),
        bom_headers=("ITEM", "PART NAME", "QTY", "MATERIAL"),
    ),
    "L3_split_two_col": LayoutSpec(
        name="L3_split_two_col",
        split="train",
        page_w=PAGE_W,
        page_h=PAGE_H,
        part_box=Box(40.0, 40.0, 600.0, 700.0),
        title_box=Box(660.0, 40.0, 400.0, 210.0),
        bom_box=Box(660.0, 270.0, 400.0, 240.0),
        gdt_box=Box(660.0, 530.0, 400.0, 210.0),
        title_style="kv_inline",
        title_labels=("DWG. NO.:", "REV.:", "UNITS:", "SCALE:", "SPEC:"),
        bom_columns=("item_no", "part_name", "qty", "material"),
        bom_headers=("ITEM", "PART NAME", "QTY", "MATERIAL"),
    ),
    "L4_compact_header_tb": LayoutSpec(
        name="L4_compact_header_tb",
        split="train",
        page_w=PAGE_W,
        page_h=PAGE_H,
        part_box=Box(40.0, 175.0, 610.0, 400.0),
        title_box=Box(40.0, 35.0, 1020.0, 120.0),
        bom_box=Box(670.0, 175.0, 390.0, 260.0),
        gdt_box=Box(40.0, 595.0, 1020.0, 145.0),
        title_style="strip_inline",
        title_labels=("DOC ID:", "REV:", "MEAS UNIT:", "SCALE:", "STD:"),
        bom_columns=("item_no", "part_name", "qty", "material"),
        bom_headers=("ITEM", "PART NAME", "QTY", "MATERIAL"),
    ),
    # --- Unseen layout families (strictly held out for test_unseen_layout) ---
    "L5_left_bom_grid": LayoutSpec(
        name="L5_left_bom_grid",
        split="test_unseen_layout",
        page_w=PAGE_W,
        page_h=PAGE_H,
        part_box=Box(450.0, 180.0, 610.0, 380.0),
        title_box=Box(450.0, 580.0, 610.0, 160.0),
        bom_box=Box(40.0, 40.0, 390.0, 280.0),
        gdt_box=Box(450.0, 35.0, 610.0, 125.0),
        title_style="stacked_two_line",
        title_labels=("DWG. NO.", "REV", "UNIT", "SCALE", "STD"),
        bom_columns=("qty", "item_no", "material", "part_name"),
        bom_headers=("QTY", "ITEM", "MATERIAL", "DESCRIPTION"),
    ),
    "L6_rotated_detail_block": LayoutSpec(
        name="L6_rotated_detail_block",
        split="test_unseen_layout",
        page_w=PAGE_W,
        page_h=PAGE_H,
        part_box=Box(450.0, 200.0, 610.0, 540.0),
        title_box=Box(40.0, 40.0, 390.0, 230.0),
        bom_box=Box(40.0, 450.0, 390.0, 290.0),
        gdt_box=Box(450.0, 40.0, 610.0, 140.0),
        title_style="abbrev_kv",
        title_labels=("PART DWG #", "ISSUE", "DIM IN", "RATIO", "NORM"),
        bom_columns=("item_no", "part_name", "material", "qty"),
        bom_headers=("NO.", "COMPONENT", "MATL", "COUNT"),
    ),
}

TRAIN_LAYOUTS: tuple[str, ...] = tuple(
    name for name, spec in LAYOUT_FAMILIES.items() if spec.split == "train"
)
TEST_UNSEEN_LAYOUTS: tuple[str, ...] = tuple(
    name for name, spec in LAYOUT_FAMILIES.items() if spec.split == "test_unseen_layout"
)
