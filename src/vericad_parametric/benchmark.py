"""Synthetic benchmark suite for the parametric CAD generator and STEP verifier.

Every case is synthetic and generated from a fixed seed. Each case carries a
parametric specification (the design requirements), an optional deterministic
mutation applied to the generated STEP text, and the violation codes a correct
verifier must report. Cases cover valid parts and deliberate violations: wrong
schema, wrong units, thin walls, insufficient hole-to-edge clearance, missing or
extra holes, wrong hole diameter or position, bounding-box mismatch, profile
mismatch and unreadable files.
"""

from __future__ import annotations

import random
import re
from dataclasses import dataclass, field
from typing import Any, Callable

from .spec import PartSpec
from .step_writer import generate_step

DATASET_NAME = "vericad-parametric-cad-synthetic-v1"
DEFAULT_SEED = 20261225

_CONSTRAINTS = {
    "min_wall_thickness_mm": 2.0,
    "min_hole_edge_distance_mm": 2.0,
    "bbox_tolerance_mm": 0.01,
    "position_tolerance_mm": 0.01,
    "diameter_tolerance_mm": 0.01,
}


@dataclass
class BenchCase:
    case_id: str
    family: str
    category: str
    spec: dict[str, Any]
    mutation: str | None = None
    expected_codes: list[str] = field(default_factory=list)

    @property
    def expected_violation(self) -> bool:
        return bool(self.expected_codes)

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "family": self.family,
            "category": self.category,
            "mutation": self.mutation,
            "expected_violation": self.expected_violation,
            "expected_codes": list(self.expected_codes),
            "spec": self.spec,
        }


def _r(rng: random.Random, lo: float, hi: float, step: float = 0.5) -> float:
    n = int(round((hi - lo) / step))
    return round(lo + step * rng.randint(0, n), 3)


def _plate(rng: random.Random, pid: str, **overrides: Any) -> dict[str, Any]:
    length = _r(rng, 60, 120, 5)
    width = _r(rng, 40, 80, 5)
    thickness = _r(rng, 3, 10, 0.5)
    dia = _r(rng, 4, 8, 0.5)
    margin = _r(rng, 8, 12, 0.5)
    holes = [
        {"x_mm": margin, "y_mm": margin, "diameter_mm": dia},
        {"x_mm": length - margin, "y_mm": margin, "diameter_mm": dia},
        {"x_mm": length - margin, "y_mm": width - margin, "diameter_mm": dia},
        {"x_mm": margin, "y_mm": width - margin, "diameter_mm": dia},
    ]
    if rng.random() < 0.5:
        holes.append({"x_mm": length / 2, "y_mm": width / 2, "diameter_mm": dia + 2})
    spec: dict[str, Any] = {
        "part_id": pid,
        "kind": "mounting_plate",
        "units": "mm",
        "length_mm": length,
        "width_mm": width,
        "thickness_mm": thickness,
        "schema": rng.choice(["AP214", "AP242"]),
        "holes": holes,
        "constraints": dict(_CONSTRAINTS),
    }
    spec.update(overrides)
    return spec


def _bracket(rng: random.Random, pid: str, **overrides: Any) -> dict[str, Any]:
    length = _r(rng, 50, 90, 5)
    width = _r(rng, 50, 90, 5)
    flange = _r(rng, 18, 25, 1)
    thickness = _r(rng, 3, 8, 0.5)
    dia = _r(rng, 4, 6, 0.5)
    spec: dict[str, Any] = {
        "part_id": pid,
        "kind": "l_bracket",
        "units": "mm",
        "length_mm": length,
        "width_mm": width,
        "thickness_mm": thickness,
        "flange_width_mm": flange,
        "schema": rng.choice(["AP214", "AP242"]),
        "holes": [
            {"x_mm": round((flange + length) / 2, 3), "y_mm": flange / 2, "diameter_mm": dia},
            {
                "x_mm": flange / 2,
                "y_mm": round(flange + (width - flange) / 3, 3),
                "diameter_mm": dia,
            },
            {"x_mm": flange / 2, "y_mm": round(width - 7.0, 3), "diameter_mm": dia},
        ],
        "constraints": dict(_CONSTRAINTS),
    }
    spec.update(overrides)
    return spec


def _pocket(rng: random.Random, pid: str, **overrides: Any) -> dict[str, Any]:
    length = _r(rng, 70, 110, 5)
    width = _r(rng, 50, 80, 5)
    height = _r(rng, 15, 25, 1)
    wall = _r(rng, 10, 14, 0.5)
    floor = _r(rng, 3, 6, 0.5)
    dia = 4.0
    m = round(wall / 2, 3)
    spec: dict[str, Any] = {
        "part_id": pid,
        "kind": "pocketed_block",
        "units": "mm",
        "length_mm": length,
        "width_mm": width,
        "thickness_mm": height,
        "height_mm": height,
        "schema": rng.choice(["AP214", "AP242"]),
        "pocket": {
            "x_min_mm": wall,
            "y_min_mm": wall,
            "x_max_mm": length - wall,
            "y_max_mm": width - wall,
            "depth_mm": height - floor,
        },
        "holes": [
            {"x_mm": m, "y_mm": m, "diameter_mm": dia},
            {"x_mm": length - m, "y_mm": m, "diameter_mm": dia},
            {"x_mm": length - m, "y_mm": width - m, "diameter_mm": dia},
            {"x_mm": m, "y_mm": width - m, "diameter_mm": dia},
        ],
        "constraints": dict(_CONSTRAINTS),
    }
    spec.update(overrides)
    return spec


# --------------------------------------------------------------------------- STEP mutations


def _mut_bad_schema(text: str, spec: PartSpec) -> str:
    return re.sub(
        r"FILE_SCHEMA\(\('[^']*'\)\);",
        "FILE_SCHEMA(('CONFIG_CONTROL_DESIGN'));",
        text,
        count=1,
    )


def _mut_wrong_units_metre(text: str, spec: PartSpec) -> str:
    return text.replace(
        "(LENGTH_UNIT()NAMED_UNIT(*)SI_UNIT(.MILLI.,.METRE.))",
        "(LENGTH_UNIT()NAMED_UNIT(*)SI_UNIT($,.METRE.))",
        1,
    )


def _mut_wrong_units_inch(text: str, spec: PartSpec) -> str:
    return text.replace(
        "(LENGTH_UNIT()NAMED_UNIT(*)SI_UNIT(.MILLI.,.METRE.))",
        "(CONVERSION_BASED_UNIT('INCH',#9999)LENGTH_UNIT()NAMED_UNIT(#9998))",
        1,
    )


def _first_hole_entities(text: str, spec: PartSpec) -> tuple[str, str, str]:
    h = spec.holes[0]
    r = h.radius_mm
    from .step_writer import fmt

    return fmt(h.x_mm), fmt(h.y_mm), fmt(r)


def _mut_missing_hole(text: str, spec: PartSpec) -> str:
    """Remove the first hole: its cylindrical face, circular edges and inner bounds."""
    x, y, _ = _first_hole_entities(text, spec)
    centre_ids = set(
        re.findall(rf"#(\d+)=CARTESIAN_POINT\('',\({re.escape(x)},{re.escape(y)},[^)]*\)\);", text)
    )
    placement_ids = {
        m.group(1)
        for m in re.finditer(r"#(\d+)=AXIS2_PLACEMENT_3D\('',#(\d+),#\d+,#\d+\);", text)
        if m.group(2) in centre_ids
    }
    surface_ids = {
        m.group(1)
        for m in re.finditer(r"#(\d+)=CYLINDRICAL_SURFACE\('',#(\d+),[0-9.]+\);", text)
        if m.group(2) in placement_ids
    }
    circle_ids = {
        m.group(1)
        for m in re.finditer(r"#(\d+)=CIRCLE\('',#(\d+),[0-9.]+\);", text)
        if m.group(2) in placement_ids
    }
    curve_ids = {
        m.group(1)
        for m in re.finditer(r"#(\d+)=EDGE_CURVE\('',#\d+,#\d+,#(\d+),\.T\.\);", text)
        if m.group(2) in circle_ids
    }
    oriented_ids = {
        m.group(1)
        for m in re.finditer(r"#(\d+)=ORIENTED_EDGE\('',\*,\*,#(\d+),\.[TF]\.\);", text)
        if m.group(2) in curve_ids
    }
    lines = text.splitlines()

    def refs(line: str) -> list[str]:
        return re.findall(r"#(\d+)", line.split("=", 1)[1])

    drop: set[str] = set(surface_ids) | circle_ids | curve_ids | oriented_ids
    # Cylindrical face of the hole and its bounds/loops.
    cyl_faces = {
        m.group(1)
        for line in lines
        if (m := re.match(r"#(\d+)=ADVANCED_FACE\(", line)) and set(refs(line)) & surface_ids
    }
    drop |= cyl_faces
    changed = True
    while changed:
        changed = False
        for line in lines:
            m = re.match(r"#(\d+)=(FACE_OUTER_BOUND|EDGE_LOOP)\('',#(\d+)", line)
            if (
                m
                and m.group(1) not in drop
                and m.group(3) in drop
                and m.group(2) == "FACE_OUTER_BOUND"
            ):
                drop.add(m.group(1))
                changed = True
            m2 = re.match(r"#(\d+)=EDGE_LOOP\('',\(([^)]*)\)\);", line)
            if m2 and m2.group(1) not in drop:
                items = set(re.findall(r"#(\d+)", m2.group(2)))
                if items and items <= oriented_ids:
                    drop.add(m2.group(1))
                    changed = True
            m3 = re.match(r"#(\d+)=FACE_BOUND\('',#(\d+),\.T\.\);", line)
            if m3 and m3.group(1) not in drop and m3.group(2) in drop:
                drop.add(m3.group(1))
                changed = True
    out: list[str] = []
    for line in lines:
        m = re.match(r"#(\d+)={1}", line)
        if m and m.group(1) in drop:
            continue
        if "=ADVANCED_FACE(" in line or "=CLOSED_SHELL(" in line:
            for d in sorted(drop, key=int):
                line = line.replace(f",#{d},", ",").replace(f"(#{d},", "(").replace(f",#{d})", ")")
        out.append(line)
    return "\n".join(out) + "\n"


def _mut_extra_hole(text: str, spec: PartSpec) -> str:
    """Append a stray cylindrical surface that the requirements do not contain."""
    ids = [int(m) for m in re.findall(r"^#(\d+)=", text, flags=re.MULTILINE)]
    n = max(ids)
    cx = spec.length_mm / 2
    cy = spec.width_mm / 2 if spec.kind != "l_bracket" else float(spec.flange_width_mm or 0) / 2
    from .step_writer import fmt

    extra = [
        f"#{n + 1}=CARTESIAN_POINT('',({fmt(cx)},{fmt(cy)},0.0));",
        f"#{n + 2}=DIRECTION('',(0.0,0.0,1.0));",
        f"#{n + 3}=DIRECTION('',(1.0,0.0,0.0));",
        f"#{n + 4}=AXIS2_PLACEMENT_3D('',#{n + 1},#{n + 2},#{n + 3});",
        f"#{n + 5}=CYLINDRICAL_SURFACE('',#{n + 4},1.5);",
        f"#{n + 6}=CIRCLE('',#{n + 4},1.5);",
    ]
    marker = "ENDSEC;\nEND-ISO-10303-21;"
    return text.replace(marker, "\n".join(extra) + "\n" + marker, 1)


def _mut_bbox_scale(text: str, spec: PartSpec) -> str:
    """Stretch every X coordinate by 10 % (models a unit or export scaling error)."""

    def scale_point(m: re.Match[str]) -> str:
        x = float(m.group(1)) * 1.1
        from .step_writer import fmt

        return f"CARTESIAN_POINT('',({fmt(x)},{m.group(2)},{m.group(3)}))"

    return re.sub(
        r"CARTESIAN_POINT\('',\(([-0-9.]+),([-0-9.]+),([-0-9.]+)\)\)", scale_point, text
    )


def _mut_bbox_metadata(text: str, spec: PartSpec) -> str:
    from .step_writer import fmt

    lx, ly, lz = spec.bbox_size_mm()
    old = ",".join(fmt(v) for v in (0.0, 0.0, 0.0, lx, ly, lz))
    new = ",".join(fmt(v) for v in (0.0, 0.0, 0.0, lx + 5.0, ly, lz))
    return text.replace(f"'{old}'", f"'{new}'", 1)


def _mut_hole_diameter(text: str, spec: PartSpec) -> str:
    """Enlarge the first hole by 2 mm diameter in its cylinder and circles."""
    from .step_writer import fmt

    h = spec.holes[0]
    x, y, _ = _first_hole_entities(text, spec)
    centre_ids = set(
        re.findall(rf"#(\d+)=CARTESIAN_POINT\('',\({re.escape(x)},{re.escape(y)},[^)]*\)\);", text)
    )
    placement_ids = set()
    for m in re.finditer(r"#(\d+)=AXIS2_PLACEMENT_3D\('',#(\d+),#\d+,#\d+\);", text):
        if m.group(2) in centre_ids:
            placement_ids.add(m.group(1))
    new_r = fmt(h.radius_mm + 1.0)

    def repl(m: re.Match[str]) -> str:
        if m.group(3) in placement_ids:
            return f"#{m.group(1)}={m.group(2)}('',#{m.group(3)},{new_r});"
        return m.group(0)

    return re.sub(r"#(\d+)=(CYLINDRICAL_SURFACE|CIRCLE)\('',#(\d+),[0-9.]+\);", repl, text)


def _mut_truncated(text: str, spec: PartSpec) -> str:
    lines = text.splitlines()
    return "\n".join(lines[: len(lines) // 2]) + "\n"


MUTATIONS: dict[str, Callable[[str, PartSpec], str]] = {
    "bad_schema": _mut_bad_schema,
    "wrong_units_metre": _mut_wrong_units_metre,
    "wrong_units_inch": _mut_wrong_units_inch,
    "missing_hole": _mut_missing_hole,
    "extra_hole": _mut_extra_hole,
    "bbox_scale_x": _mut_bbox_scale,
    "bbox_metadata": _mut_bbox_metadata,
    "truncated": _mut_truncated,
    "hole_diameter": _mut_hole_diameter,
}


def build_cases(seed: int = DEFAULT_SEED) -> list[BenchCase]:
    """Build the deterministic synthetic benchmark suite."""
    rng = random.Random(seed)
    cases: list[BenchCase] = []

    def add(
        family: str,
        category: str,
        spec: dict[str, Any],
        codes: list[str],
        mutation: str | None = None,
    ) -> None:
        cases.append(
            BenchCase(
                case_id=f"case_{len(cases) + 1:02d}",
                family=family,
                category=category,
                spec=spec,
                mutation=mutation,
                expected_codes=sorted(codes),
            )
        )

    # Valid parts.
    for _ in range(4):
        add("mounting_plate", "valid", _plate(rng, f"plate_ok_{len(cases)}"), [])
    for _ in range(3):
        add("l_bracket", "valid", _bracket(rng, f"bracket_ok_{len(cases)}"), [])
    for _ in range(3):
        add("pocketed_block", "valid", _pocket(rng, f"pocket_ok_{len(cases)}"), [])

    # Thin walls.
    s = _plate(rng, "plate_thin")
    s["thickness_mm"] = 1.5
    add("mounting_plate", "wall_thickness", s, ["wall_thickness"])
    s = _bracket(rng, "bracket_thin")
    s["thickness_mm"] = 1.0
    add("l_bracket", "wall_thickness", s, ["wall_thickness"])
    s = _pocket(rng, "pocket_thin_floor")
    s["pocket"]["depth_mm"] = s["height_mm"] - 1.0
    add("pocketed_block", "wall_thickness", s, ["wall_thickness"])
    s = _pocket(rng, "pocket_thin_wall")
    s["pocket"]["x_min_mm"] = 1.5
    add("pocketed_block", "wall_thickness", s, ["wall_thickness"])
    s = _plate(rng, "plate_close_holes")
    s["holes"] = [
        {"x_mm": 30.0, "y_mm": s["width_mm"] / 2, "diameter_mm": 8.0},
        {"x_mm": 39.0, "y_mm": s["width_mm"] / 2, "diameter_mm": 8.0},
    ]
    add("mounting_plate", "wall_thickness", s, ["wall_thickness"])

    # Edge clearance.
    s = _plate(rng, "plate_edge")
    s["holes"][0]["x_mm"] = 3.0
    add("mounting_plate", "edge_clearance", s, ["edge_clearance"])
    s = _bracket(rng, "bracket_inner_corner")
    fw = s["flange_width_mm"]
    s["holes"][1] = {"x_mm": fw - 3.0, "y_mm": fw + 15.0, "diameter_mm": 5.0}
    add("l_bracket", "edge_clearance", s, ["edge_clearance"])
    s = _bracket(rng, "bracket_outside_l")
    fw = s["flange_width_mm"]
    s["holes"][2] = {"x_mm": fw + 12.0, "y_mm": fw + 12.0, "diameter_mm": 5.0}
    add("l_bracket", "edge_clearance", s, ["edge_clearance"])
    s = _pocket(rng, "pocket_hole_near_pocket")
    wall = s["pocket"]["x_min_mm"]
    s["holes"][0] = {"x_mm": wall - 2.5, "y_mm": s["width_mm"] / 2, "diameter_mm": 4.0}
    add("pocketed_block", "edge_clearance", s, ["edge_clearance"])
    s = _plate(rng, "plate_hole_breaks_edge")
    s["holes"][1]["y_mm"] = 1.0
    add("mounting_plate", "edge_clearance", s, ["edge_clearance"])

    # STEP-level mutations on otherwise valid parts.
    add("mounting_plate", "bad_schema", _plate(rng, "plate_schema"), ["bad_schema"], "bad_schema")
    add("l_bracket", "bad_schema", _bracket(rng, "bracket_schema"), ["bad_schema"], "bad_schema")
    add(
        "pocketed_block",
        "wrong_units",
        _pocket(rng, "pocket_metre"),
        ["wrong_units"],
        "wrong_units_metre",
    )
    add(
        "mounting_plate",
        "wrong_units",
        _plate(rng, "plate_inch"),
        ["wrong_units"],
        "wrong_units_inch",
    )
    add(
        "mounting_plate",
        "missing_hole",
        _plate(rng, "plate_missing_hole"),
        ["missing_hole"],
        "missing_hole",
    )
    add(
        "l_bracket",
        "missing_hole",
        _bracket(rng, "bracket_missing_hole"),
        ["missing_hole"],
        "missing_hole",
    )
    add(
        "pocketed_block",
        "extra_hole",
        _pocket(rng, "pocket_extra_hole"),
        ["extra_hole", "edge_clearance"],
        "extra_hole",
    )
    add(
        "mounting_plate",
        "bounding_box",
        _plate(rng, "plate_scaled"),
        [
            "bounding_box_mismatch",
            "bbox_metadata_mismatch",
            "profile_mismatch",
            "hole_position_mismatch",
            "missing_hole",
            "extra_hole",
        ],
        "bbox_scale_x",
    )
    add(
        "l_bracket",
        "bounding_box",
        _bracket(rng, "bracket_bbox_meta"),
        ["bbox_metadata_mismatch"],
        "bbox_metadata",
    )
    s = _plate(rng, "plate_req_bbox")
    s["expected_bbox_mm"] = [s["length_mm"] + 4.0, s["width_mm"], s["thickness_mm"]]
    add("mounting_plate", "bounding_box", s, ["bounding_box_mismatch"])
    add(
        "pocketed_block",
        "parse_error",
        _pocket(rng, "pocket_truncated"),
        ["parse_error"],
        "truncated",
    )

    # Hole diameter / position drift in the STEP file.
    s = _plate(rng, "plate_diameter")
    add("mounting_plate", "hole_diameter", s, ["hole_diameter_mismatch"], "hole_diameter")
    return cases


def render_case(case: BenchCase) -> tuple[PartSpec, str]:
    """Return the specification and the (possibly mutated) STEP text of a case."""
    spec = PartSpec.from_dict(case.spec)
    text = generate_step(spec)
    if case.mutation is not None:
        text = MUTATIONS[case.mutation](text, spec)
    return spec, text
