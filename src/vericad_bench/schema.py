"""Strictly typed schemas for ground truth, predictions, verifier, and scores."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Literal

Unit = Literal["mm", "in"]
Standard = Literal["ASME Y14.5", "ISO 1101"]
DimType = Literal["linear", "diameter", "radius", "angular"]
TolStyle = Literal["bilateral", "asymmetric", "limit"]
GdtSymbol = Literal[
    "position",
    "perpendicularity",
    "flatness",
    "parallelism",
    "concentricity",
]
GdtModifier = Literal["MMC", "LMC"]
DefectType = Literal["qty_mismatch", "missing_balloon", "orphan_balloon"]
SplitName = Literal["train", "test_unseen_layout"]

MM_PER_INCH: float = 25.4


def to_mm(value: float, unit: str, dim_type: str = "linear") -> float:
    """Convert a linear/diameter/radius value to millimetres (angular stays deg)."""
    if dim_type == "angular":
        return round(value, 4)
    if unit == "in":
        return round(value * MM_PER_INCH, 4)
    return round(value, 4)


@dataclass(frozen=True)
class TitleBlock:
    drawing_number: str
    revision: str
    unit: str
    scale: str
    standard: str
    general_tolerance: str


@dataclass(frozen=True)
class DimensionSpec:
    dim_type: str
    nominal: float
    upper_tol: float
    lower_tol: float
    unit: str
    tol_style: str = "bilateral"
    raw_text: str = ""

    @property
    def nominal_mm(self) -> float:
        return to_mm(self.nominal, self.unit, self.dim_type)

    @property
    def upper_tol_mm(self) -> float:
        return to_mm(self.upper_tol, self.unit, self.dim_type)

    @property
    def lower_tol_mm(self) -> float:
        return to_mm(self.lower_tol, self.unit, self.dim_type)


@dataclass(frozen=True)
class GdtFrame:
    symbol: str
    tolerance_zone: float
    diameter_zone: bool
    modifier: str | None
    datums: list[str]
    unit: str = "mm"


@dataclass(frozen=True)
class BomRow:
    item_no: int
    part_name: str
    qty: int
    material: str


@dataclass(frozen=True)
class BalloonCallout:
    item_no: int
    x: float
    y: float


@dataclass(frozen=True)
class BomDefect:
    defect_type: str
    item_no: int
    bom_qty: int
    balloon_count: int


@dataclass(frozen=True)
class DrawingRecord:
    """Canonical schema shared by ground truth and baseline predictions."""

    sheet_id: str
    layout_family: str
    split: str
    title_block: TitleBlock
    dimensions: list[DimensionSpec] = field(default_factory=list)
    gdt_frames: list[GdtFrame] = field(default_factory=list)
    bom_rows: list[BomRow] = field(default_factory=list)
    balloons: list[BalloonCallout] = field(default_factory=list)
    bom_defects: list[BomDefect] = field(default_factory=list)
    datum_labels: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, object]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> DrawingRecord:
        tb_raw = data["title_block"]
        if not isinstance(tb_raw, dict):
            raise ValueError("title_block must be a dict")
        tb = TitleBlock(
            drawing_number=str(tb_raw.get("drawing_number", "")),
            revision=str(tb_raw.get("revision", "")),
            unit=str(tb_raw.get("unit", "")),
            scale=str(tb_raw.get("scale", "")),
            standard=str(tb_raw.get("standard", "")),
            general_tolerance=str(tb_raw.get("general_tolerance", "")),
        )
        dims_raw = data.get("dimensions", [])
        dims: list[DimensionSpec] = []
        if isinstance(dims_raw, list):
            for item in dims_raw:
                if isinstance(item, dict):
                    dims.append(
                        DimensionSpec(
                            dim_type=str(item.get("dim_type", "linear")),
                            nominal=float(item.get("nominal", 0.0)),
                            upper_tol=float(item.get("upper_tol", 0.0)),
                            lower_tol=float(item.get("lower_tol", 0.0)),
                            unit=str(item.get("unit", tb.unit or "mm")),
                            tol_style=str(item.get("tol_style", "bilateral")),
                            raw_text=str(item.get("raw_text", "")),
                        )
                    )
        gdt_raw = data.get("gdt_frames", [])
        gdts: list[GdtFrame] = []
        if isinstance(gdt_raw, list):
            for item in gdt_raw:
                if isinstance(item, dict):
                    datums_val = item.get("datums", [])
                    datums_list = (
                        [str(d) for d in datums_val] if isinstance(datums_val, list) else []
                    )
                    mod_val = item.get("modifier")
                    gdts.append(
                        GdtFrame(
                            symbol=str(item.get("symbol", "")),
                            tolerance_zone=float(item.get("tolerance_zone", 0.0)),
                            diameter_zone=bool(item.get("diameter_zone", False)),
                            modifier=str(mod_val) if mod_val is not None else None,
                            datums=datums_list,
                            unit=str(item.get("unit", tb.unit or "mm")),
                        )
                    )
        bom_raw = data.get("bom_rows", [])
        boms: list[BomRow] = []
        if isinstance(bom_raw, list):
            for item in bom_raw:
                if isinstance(item, dict):
                    boms.append(
                        BomRow(
                            item_no=int(item.get("item_no", 0)),
                            part_name=str(item.get("part_name", "")),
                            qty=int(item.get("qty", 0)),
                            material=str(item.get("material", "")),
                        )
                    )
        bal_raw = data.get("balloons", [])
        bals: list[BalloonCallout] = []
        if isinstance(bal_raw, list):
            for item in bal_raw:
                if isinstance(item, dict):
                    bals.append(
                        BalloonCallout(
                            item_no=int(item.get("item_no", 0)),
                            x=float(item.get("x", 0.0)),
                            y=float(item.get("y", 0.0)),
                        )
                    )
        def_raw = data.get("bom_defects", [])
        defs: list[BomDefect] = []
        if isinstance(def_raw, list):
            for item in def_raw:
                if isinstance(item, dict):
                    defs.append(
                        BomDefect(
                            defect_type=str(item.get("defect_type", "")),
                            item_no=int(item.get("item_no", 0)),
                            bom_qty=int(item.get("bom_qty", 0)),
                            balloon_count=int(item.get("balloon_count", 0)),
                        )
                    )
        dat_raw = data.get("datum_labels", [])
        dat_list = [str(d) for d in dat_raw] if isinstance(dat_raw, list) else []
        return cls(
            sheet_id=str(data.get("sheet_id", "")),
            layout_family=str(data.get("layout_family", "")),
            split=str(data.get("split", "")),
            title_block=tb,
            dimensions=dims,
            gdt_frames=gdts,
            bom_rows=boms,
            balloons=bals,
            bom_defects=defs,
            datum_labels=dat_list,
        )


@dataclass(frozen=True)
class PredictorInput:
    """Privileged-free input handed to predictors (excludes gt_path and labels)."""

    sheet_id: str
    drawing_number: str
    layout_family: str
    split: str
    pdf_path: str
    png_path: str

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass(frozen=True)
class ManifestEntry:
    sheet_id: str
    drawing_number: str
    layout_family: str
    split: str
    pdf_path: str
    png_path: str
    gt_path: str
    has_bom_defect: bool

    def to_predictor_input(self) -> PredictorInput:
        return PredictorInput(
            sheet_id=self.sheet_id,
            drawing_number=self.drawing_number,
            layout_family=self.layout_family,
            split=self.split,
            pdf_path=self.pdf_path,
            png_path=self.png_path,
        )

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass(frozen=True)
class VerifierResult:
    sheet_id: str
    schema_valid: bool
    unit_consistent: bool
    tolerance_bounds_valid: bool
    bom_balloon_consistent: bool
    gdt_datum_integrity: bool
    passed: bool
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, object]:
        return asdict(self)
