"""Parametric specifications for synthetic mechanical parts (millimetres).

Three part families are supported:

* mounting_plate: rectangular plate with a bolt-hole pattern.
* l_bracket: flat L-shaped plate (two flanges) with holes in each flange.
* pocketed_block: rectangular block with a rectangular pocket milled from the
  top face, optional through holes in the rim around the pocket.

All holes are through holes drilled along Z. Coordinates are absolute, with the
part's minimum corner at the origin.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Mapping, cast

PartKind = Literal["mounting_plate", "l_bracket", "pocketed_block"]
StepSchema = Literal["AP214", "AP242"]

PART_KINDS: tuple[str, ...] = ("mounting_plate", "l_bracket", "pocketed_block")
STEP_SCHEMAS: tuple[str, ...] = ("AP214", "AP242")


class SpecError(ValueError):
    """Raised when a parametric specification is malformed."""


def _number(data: Mapping[str, Any], key: str, *, where: str) -> float:
    if key not in data:
        raise SpecError(f"{where}: missing field '{key}'")
    value = data[key]
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SpecError(f"{where}: field '{key}' must be a number")
    result = float(value)
    if not math.isfinite(result):
        raise SpecError(f"{where}: field '{key}' must be finite")
    return result


def _positive(data: Mapping[str, Any], key: str, *, where: str) -> float:
    value = _number(data, key, where=where)
    if value <= 0.0:
        raise SpecError(f"{where}: field '{key}' must be > 0")
    return value


def _optional_number(
    data: Mapping[str, Any], key: str, default: float, *, where: str
) -> float:
    if key not in data:
        return default
    return _number(data, key, where=where)


@dataclass(frozen=True)
class Hole:
    """Through hole drilled along Z."""

    x_mm: float
    y_mm: float
    diameter_mm: float

    @property
    def radius_mm(self) -> float:
        return self.diameter_mm / 2.0

    def to_dict(self) -> dict[str, float]:
        return {"x_mm": self.x_mm, "y_mm": self.y_mm, "diameter_mm": self.diameter_mm}

    @staticmethod
    def from_dict(data: Mapping[str, Any], *, where: str = "hole") -> "Hole":
        return Hole(
            x_mm=_number(data, "x_mm", where=where),
            y_mm=_number(data, "y_mm", where=where),
            diameter_mm=_positive(data, "diameter_mm", where=where),
        )


@dataclass(frozen=True)
class Pocket:
    """Rectangular pocket opened from the top face (+Z)."""

    x_min_mm: float
    y_min_mm: float
    x_max_mm: float
    y_max_mm: float
    depth_mm: float

    def to_dict(self) -> dict[str, float]:
        return {
            "x_min_mm": self.x_min_mm,
            "y_min_mm": self.y_min_mm,
            "x_max_mm": self.x_max_mm,
            "y_max_mm": self.y_max_mm,
            "depth_mm": self.depth_mm,
        }

    @staticmethod
    def from_dict(data: Mapping[str, Any], *, where: str = "pocket") -> "Pocket":
        pocket = Pocket(
            x_min_mm=_number(data, "x_min_mm", where=where),
            y_min_mm=_number(data, "y_min_mm", where=where),
            x_max_mm=_number(data, "x_max_mm", where=where),
            y_max_mm=_number(data, "y_max_mm", where=where),
            depth_mm=_positive(data, "depth_mm", where=where),
        )
        if pocket.x_max_mm <= pocket.x_min_mm or pocket.y_max_mm <= pocket.y_min_mm:
            raise SpecError(f"{where}: pocket max must be greater than pocket min")
        return pocket


@dataclass(frozen=True)
class Constraints:
    """Design rules checked by the verifier."""

    min_wall_thickness_mm: float
    min_hole_edge_distance_mm: float
    bbox_tolerance_mm: float = 0.01
    position_tolerance_mm: float = 0.01
    diameter_tolerance_mm: float = 0.01

    def to_dict(self) -> dict[str, float]:
        return {
            "min_wall_thickness_mm": self.min_wall_thickness_mm,
            "min_hole_edge_distance_mm": self.min_hole_edge_distance_mm,
            "bbox_tolerance_mm": self.bbox_tolerance_mm,
            "position_tolerance_mm": self.position_tolerance_mm,
            "diameter_tolerance_mm": self.diameter_tolerance_mm,
        }

    @staticmethod
    def from_dict(
        data: Mapping[str, Any], *, where: str = "constraints"
    ) -> "Constraints":
        c = Constraints(
            min_wall_thickness_mm=_number(data, "min_wall_thickness_mm", where=where),
            min_hole_edge_distance_mm=_number(
                data, "min_hole_edge_distance_mm", where=where
            ),
            bbox_tolerance_mm=_optional_number(
                data, "bbox_tolerance_mm", 0.01, where=where
            ),
            position_tolerance_mm=_optional_number(
                data, "position_tolerance_mm", 0.01, where=where
            ),
            diameter_tolerance_mm=_optional_number(
                data, "diameter_tolerance_mm", 0.01, where=where
            ),
        )
        if c.min_wall_thickness_mm < 0.0 or c.min_hole_edge_distance_mm < 0.0:
            raise SpecError(f"{where}: minimum values must be >= 0")
        for name in (
            "bbox_tolerance_mm",
            "position_tolerance_mm",
            "diameter_tolerance_mm",
        ):
            if float(getattr(c, name)) < 0.0:
                raise SpecError(f"{where}: '{name}' must be >= 0")
        return c


@dataclass(frozen=True)
class PartSpec:
    """Parametric definition of one synthetic part."""

    part_id: str
    kind: PartKind
    length_mm: float
    width_mm: float
    thickness_mm: float
    constraints: Constraints
    holes: tuple[Hole, ...] = ()
    height_mm: float | None = None
    flange_width_mm: float | None = None
    pocket: Pocket | None = None
    schema: StepSchema = "AP214"
    expected_bbox_mm: tuple[float, float, float] | None = None

    def bbox_size_mm(self) -> tuple[float, float, float]:
        """Axis-aligned bounding-box size implied by the nominal dimensions."""
        if self.kind == "pocketed_block" and self.height_mm is not None:
            return (self.length_mm, self.width_mm, self.height_mm)
        return (self.length_mm, self.width_mm, self.thickness_mm)

    def outline_xy(self) -> list[tuple[float, float]]:
        """Counter-clockwise outer profile in the XY plane."""
        lx, ly = self.length_mm, self.width_mm
        if self.kind == "l_bracket":
            fw = float(self.flange_width_mm or 0.0)
            return [(0.0, 0.0), (lx, 0.0), (lx, fw), (fw, fw), (fw, ly), (0.0, ly)]
        return [(0.0, 0.0), (lx, 0.0), (lx, ly), (0.0, ly)]

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "part_id": self.part_id,
            "kind": self.kind,
            "units": "mm",
            "length_mm": self.length_mm,
            "width_mm": self.width_mm,
            "thickness_mm": self.thickness_mm,
            "schema": self.schema,
            "holes": [h.to_dict() for h in self.holes],
            "constraints": self.constraints.to_dict(),
        }
        if self.height_mm is not None:
            data["height_mm"] = self.height_mm
        if self.flange_width_mm is not None:
            data["flange_width_mm"] = self.flange_width_mm
        if self.pocket is not None:
            data["pocket"] = self.pocket.to_dict()
        if self.expected_bbox_mm is not None:
            data["expected_bbox_mm"] = list(self.expected_bbox_mm)
        return data

    @staticmethod
    def from_dict(data: Mapping[str, Any]) -> "PartSpec":
        where = "spec"
        part_id = data.get("part_id")
        if not isinstance(part_id, str) or not part_id:
            raise SpecError("spec: 'part_id' must be a non-empty string")
        kind = data.get("kind")
        if kind not in PART_KINDS:
            raise SpecError(f"spec: 'kind' must be one of {list(PART_KINDS)}")
        if data.get("units", "mm") != "mm":
            raise SpecError("spec: only millimetre ('mm') specifications are supported")
        schema = data.get("schema", "AP214")
        if schema not in STEP_SCHEMAS:
            raise SpecError(f"spec: 'schema' must be one of {list(STEP_SCHEMAS)}")
        raw_constraints = data.get("constraints")
        if not isinstance(raw_constraints, Mapping):
            raise SpecError("spec: 'constraints' object is required")
        raw_holes = data.get("holes", [])
        if not isinstance(raw_holes, list):
            raise SpecError("spec: 'holes' must be a list")
        holes: list[Hole] = []
        for i, h in enumerate(raw_holes):
            if not isinstance(h, Mapping):
                raise SpecError("spec: each hole must be an object")
            holes.append(Hole.from_dict(h, where=f"holes[{i}]"))

        height: float | None = None
        flange: float | None = None
        pocket: Pocket | None = None
        thickness = _positive(data, "thickness_mm", where=where)
        if kind == "l_bracket":
            flange = _positive(data, "flange_width_mm", where=where)
        if kind == "pocketed_block":
            height = _positive(data, "height_mm", where=where)
            raw_pocket = data.get("pocket")
            if not isinstance(raw_pocket, Mapping):
                raise SpecError("spec: pocketed_block requires a 'pocket' object")
            pocket = Pocket.from_dict(raw_pocket)
            if pocket.depth_mm >= height:
                raise SpecError("spec: pocket depth must be smaller than block height")
        expected: tuple[float, float, float] | None = None
        if "expected_bbox_mm" in data:
            raw = data["expected_bbox_mm"]
            if (
                not isinstance(raw, list)
                or len(raw) != 3
                or any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in raw)
            ):
                raise SpecError("spec: 'expected_bbox_mm' must be a list of three numbers")
            expected = (float(raw[0]), float(raw[1]), float(raw[2]))
        spec = PartSpec(
            part_id=part_id,
            kind=cast(PartKind, kind),
            length_mm=_positive(data, "length_mm", where=where),
            width_mm=_positive(data, "width_mm", where=where),
            thickness_mm=thickness,
            constraints=Constraints.from_dict(raw_constraints),
            holes=tuple(holes),
            height_mm=height,
            flange_width_mm=flange,
            pocket=pocket,
            schema=cast(StepSchema, schema),
            expected_bbox_mm=expected,
        )
        if flange is not None and (flange >= spec.length_mm or flange >= spec.width_mm):
            raise SpecError("spec: flange_width_mm must be smaller than length and width")
        return spec


def load_spec(path: str | Path) -> PartSpec:
    """Load a PartSpec from a JSON file."""
    with open(path, encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, Mapping):
        raise SpecError("spec: top-level JSON value must be an object")
    return PartSpec.from_dict(data)
