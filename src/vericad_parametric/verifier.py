"""Deterministic geometric verifier for synthetic prismatic STEP parts.

The verifier reads the STEP file itself (schema, units, B-rep topology) and
reconstructs the solid from its faces:

* horizontal planar faces give the Z levels; the lowest one carries the outer
  profile (rectangle or L) as its outer edge loop;
* vertical planar faces strictly inside the bounding box reveal a pocket;
* cylindrical faces are through holes (axis, centre, radius);
* VERTEX_POINT coordinates give the axis-aligned bounding box.

It then compares the reconstruction with the design requirements from the
parametric specification and returns structured violations.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from .spec import PartSpec
from .step_parser import Entity, Enum, StepFile, StepParseError, Value, parse_step
from .step_writer import BBOX_ITEM_NAME

Point2 = tuple[float, float]
Point3 = tuple[float, float, float]

VIOLATION_CODES: tuple[str, ...] = (
    "parse_error",
    "bad_schema",
    "wrong_units",
    "no_solid",
    "bounding_box_mismatch",
    "bbox_metadata_mismatch",
    "missing_hole",
    "extra_hole",
    "hole_diameter_mismatch",
    "hole_position_mismatch",
    "wall_thickness",
    "edge_clearance",
    "hole_overlap",
    "profile_mismatch",
)


@dataclass(frozen=True)
class Violation:
    code: str
    message: str
    measured: float | None = None
    limit: float | None = None
    feature: str | None = None

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.measured is not None:
            data["measured_mm"] = round(self.measured, 6)
        if self.limit is not None:
            data["limit_mm"] = round(self.limit, 6)
        if self.feature is not None:
            data["feature"] = self.feature
        return data


@dataclass(frozen=True)
class MeasuredHole:
    x_mm: float
    y_mm: float
    diameter_mm: float
    z_min_mm: float
    z_max_mm: float

    def to_dict(self) -> dict[str, float]:
        return {
            "x_mm": round(self.x_mm, 6),
            "y_mm": round(self.y_mm, 6),
            "diameter_mm": round(self.diameter_mm, 6),
        }


@dataclass
class Geometry:
    schema: str | None
    length_unit: str | None
    bbox_min: Point3 | None = None
    bbox_max: Point3 | None = None
    bbox_metadata: tuple[float, ...] | None = None
    outline: list[Point2] = field(default_factory=list)
    holes: list[MeasuredHole] = field(default_factory=list)
    z_levels: list[float] = field(default_factory=list)
    pocket: tuple[float, float, float, float, float] | None = None
    solid_count: int = 0
    face_count: int = 0

    @property
    def bbox_size(self) -> tuple[float, float, float] | None:
        if self.bbox_min is None or self.bbox_max is None:
            return None
        return (
            self.bbox_max[0] - self.bbox_min[0],
            self.bbox_max[1] - self.bbox_min[1],
            self.bbox_max[2] - self.bbox_min[2],
        )

    def to_dict(self) -> dict[str, Any]:
        size = self.bbox_size
        return {
            "schema": self.schema,
            "length_unit": self.length_unit,
            "solid_count": self.solid_count,
            "face_count": self.face_count,
            "bbox_min_mm": None if self.bbox_min is None else [round(v, 6) for v in self.bbox_min],
            "bbox_size_mm": None if size is None else [round(v, 6) for v in size],
            "bbox_metadata_mm": None
            if self.bbox_metadata is None
            else [round(v, 6) for v in self.bbox_metadata],
            "outline_xy_mm": [[round(x, 6), round(y, 6)] for x, y in self.outline],
            "holes": [h.to_dict() for h in self.holes],
            "z_levels_mm": [round(z, 6) for z in self.z_levels],
            "pocket": None if self.pocket is None else [round(v, 6) for v in self.pocket],
        }


@dataclass
class VerificationReport:
    passed: bool
    violations: list[Violation]
    geometry: Geometry | None

    @property
    def codes(self) -> list[str]:
        return sorted({v.code for v in self.violations})

    def to_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "violation_codes": self.codes,
            "violations": [v.to_dict() for v in self.violations],
            "measured": None if self.geometry is None else self.geometry.to_dict(),
        }


# --------------------------------------------------------------------------- geometry helpers


def _point_in_polygon(p: Point2, poly: list[Point2]) -> bool:
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if (y1 > p[1]) != (y2 > p[1]):
            x_cross = x1 + (p[1] - y1) * (x2 - x1) / (y2 - y1)
            if p[0] < x_cross:
                inside = not inside
    return inside


def _dist_point_segment(p: Point2, a: Point2, b: Point2) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    denom = dx * dx + dy * dy
    if denom == 0.0:
        return math.dist(p, a)
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / denom))
    return math.dist(p, (a[0] + t * dx, a[1] + t * dy))


def _dist_point_polygon_boundary(p: Point2, poly: list[Point2]) -> float:
    return min(_dist_point_segment(p, poly[i], poly[(i + 1) % len(poly)]) for i in range(len(poly)))


def _dist_point_rect(p: Point2, rect: tuple[float, float, float, float]) -> float:
    x0, y0, x1, y1 = rect
    dx = max(x0 - p[0], 0.0, p[0] - x1)
    dy = max(y0 - p[1], 0.0, p[1] - y1)
    if dx == 0.0 and dy == 0.0:
        return -min(p[0] - x0, x1 - p[0], p[1] - y0, y1 - p[1])
    return math.hypot(dx, dy)


def _canonical_polygon(poly: list[Point2]) -> list[Point2]:
    return sorted((round(x, 6), round(y, 6)) for x, y in poly)


# --------------------------------------------------------------------------- STEP reconstruction


def _num(value: Value) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise StepParseError(f"expected a number, got {value!r}")
    return float(value)


def _coords(step: StepFile, ref: Value) -> Point3:
    ent = step.deref(ref)
    if not ent.is_a("CARTESIAN_POINT"):
        raise StepParseError(f"#{ent.id} is not a CARTESIAN_POINT")
    raw = ent.args[1]
    if not isinstance(raw, list) or len(raw) != 3:
        raise StepParseError(f"#{ent.id} is not a 3D point")
    return (_num(raw[0]), _num(raw[1]), _num(raw[2]))


def _direction(step: StepFile, ref: Value) -> Point3:
    ent = step.deref(ref)
    raw = ent.args[1]
    if not isinstance(raw, list) or len(raw) != 3:
        raise StepParseError(f"#{ent.id} is not a 3D direction")
    return (_num(raw[0]), _num(raw[1]), _num(raw[2]))


def _placement(step: StepFile, ref: Value) -> tuple[Point3, Point3]:
    ent = step.deref(ref)
    if not ent.is_a("AXIS2_PLACEMENT_3D"):
        raise StepParseError(f"#{ent.id} is not an AXIS2_PLACEMENT_3D")
    origin = _coords(step, ent.args[1])
    axis = (0.0, 0.0, 1.0) if ent.args[2] is None else _direction(step, ent.args[2])
    return origin, axis


def _vertex(step: StepFile, ref: Value) -> Point3:
    ent = step.deref(ref)
    if not ent.is_a("VERTEX_POINT"):
        raise StepParseError(f"#{ent.id} is not a VERTEX_POINT")
    return _coords(step, ent.args[1])


@dataclass
class _Bound:
    outer: bool
    polygon: list[Point3] | None
    circles: list[tuple[Point3, float]]


def _read_loop(
    step: StepFile, loop_ref: Value
) -> tuple[list[Point3] | None, list[tuple[Point3, float]]]:
    loop = step.deref(loop_ref)
    if not loop.is_a("EDGE_LOOP"):
        raise StepParseError(f"#{loop.id} is not an EDGE_LOOP")
    edges = loop.args[1]
    if not isinstance(edges, list):
        raise StepParseError("EDGE_LOOP without edge list")
    polygon: list[Point3] = []
    circles: list[tuple[Point3, float]] = []
    for oe_ref in edges:
        oe = step.deref(oe_ref)
        if not oe.is_a("ORIENTED_EDGE"):
            raise StepParseError(f"#{oe.id} is not an ORIENTED_EDGE")
        edge = step.deref(oe.args[3])
        forward = oe.args[4] == Enum("T")
        curve = step.deref(edge.args[3])
        if curve.is_a("CIRCLE"):
            center, _ = _placement(step, curve.args[1])
            circles.append((center, _num(curve.args[2])))
            continue
        start = _vertex(step, edge.args[1] if forward else edge.args[2])
        polygon.append(start)
    return (polygon if polygon else None), circles


def _read_face_bounds(step: StepFile, face: Entity) -> list[_Bound]:
    bounds_raw = face.args[1]
    if not isinstance(bounds_raw, list):
        raise StepParseError("ADVANCED_FACE without bounds")
    bounds: list[_Bound] = []
    for b_ref in bounds_raw:
        bound = step.deref(b_ref)
        polygon, circles = _read_loop(step, bound.args[1])
        bounds.append(_Bound(bound.is_a("FACE_OUTER_BOUND"), polygon, circles))
    return bounds


def _schema_of(step: StepFile) -> str | None:
    text = step.schema_text.upper()
    if "AP242" in text or "10303 442" in text:
        return "AP242"
    if "AUTOMOTIVE_DESIGN" in text or "10303 214" in text:
        return "AP214"
    return None


def _length_unit(step: StepFile) -> str | None:
    found: list[str] = []
    for ent in step.entities.values():
        if not ent.is_a("LENGTH_UNIT"):
            continue
        if ent.is_a("CONVERSION_BASED_UNIT"):
            name = ent.record("CONVERSION_BASED_UNIT").args[0]
            found.append(str(name).lower() if isinstance(name, str) else "conversion_based")
            continue
        if ent.is_a("SI_UNIT"):
            args = ent.record("SI_UNIT").args
            prefix = args[0].name if isinstance(args[0], Enum) else None
            unit = args[1].name if len(args) > 1 and isinstance(args[1], Enum) else None
            if unit != "METRE":
                found.append(f"{prefix or ''}{unit or '?'}".lower())
            elif prefix is None:
                found.append("m")
            elif prefix == "MILLI":
                found.append("mm")
            elif prefix == "CENTI":
                found.append("cm")
            else:
                found.append(f"{prefix.lower()}m")
    if not found:
        return None
    if all(u == "mm" for u in found):
        return "mm"
    return next(u for u in found if u != "mm")


def reconstruct(step: StepFile) -> Geometry:
    """Rebuild prismatic geometry from a parsed STEP file."""
    geom = Geometry(schema=_schema_of(step), length_unit=_length_unit(step))
    geom.solid_count = len(step.by_type("MANIFOLD_SOLID_BREP"))

    vertices = [_coords(step, v.args[1]) for v in step.by_type("VERTEX_POINT")]
    if vertices:
        geom.bbox_min = (
            min(p[0] for p in vertices),
            min(p[1] for p in vertices),
            min(p[2] for p in vertices),
        )
        geom.bbox_max = (
            max(p[0] for p in vertices),
            max(p[1] for p in vertices),
            max(p[2] for p in vertices),
        )

    for item in step.by_type("DESCRIPTIVE_REPRESENTATION_ITEM"):
        if item.args[0] == BBOX_ITEM_NAME and isinstance(item.args[1], str):
            try:
                geom.bbox_metadata = tuple(float(v) for v in item.args[1].split(","))
            except ValueError:
                geom.bbox_metadata = None

    horizontal: list[tuple[float, list[_Bound]]] = []
    vertical_inner: list[tuple[str, float, list[Point3]]] = []
    cylinders: dict[tuple[float, float, float], list[tuple[float, float]]] = {}
    for surface in step.by_type("CYLINDRICAL_SURFACE"):
        origin, axis = _placement(step, surface.args[1])
        if abs(axis[2]) < 0.999:
            continue
        radius = _num(surface.args[2])
        key = (round(origin[0], 6), round(origin[1], 6), round(radius, 6))
        cylinders.setdefault(key, [])
    faces = step.by_type("ADVANCED_FACE")
    geom.face_count = len(faces)
    for face in faces:
        surface = step.deref(face.args[2])
        bounds = _read_face_bounds(step, face)
        if surface.is_a("PLANE"):
            origin, normal = _placement(step, surface.args[1])
            if abs(normal[2]) > 0.999:
                horizontal.append((origin[2], bounds))
            elif bounds and bounds[0].polygon and geom.bbox_min and geom.bbox_max:
                poly = bounds[0].polygon
                if abs(normal[0]) > 0.999:
                    x = origin[0]
                    if geom.bbox_min[0] + 1e-6 < x < geom.bbox_max[0] - 1e-6:
                        vertical_inner.append(("x", x, poly))
                elif abs(normal[1]) > 0.999:
                    y = origin[1]
                    if geom.bbox_min[1] + 1e-6 < y < geom.bbox_max[1] - 1e-6:
                        vertical_inner.append(("y", y, poly))
        elif surface.is_a("CYLINDRICAL_SURFACE"):
            origin, axis = _placement(step, surface.args[1])
            radius = _num(surface.args[2])
            zs = [c[0][2] for b in bounds for c in b.circles]
            if not zs:
                zs = [p[2] for b in bounds if b.polygon for p in b.polygon]
            if abs(axis[2]) < 0.999 or not zs:
                continue
            key = (round(origin[0], 6), round(origin[1], 6), round(radius, 6))
            cylinders.setdefault(key, []).append((min(zs), max(zs)))

    for (x, y, r), spans in sorted(cylinders.items()):
        geom.holes.append(
            MeasuredHole(
                x_mm=x,
                y_mm=y,
                diameter_mm=2.0 * r,
                z_min_mm=min((s[0] for s in spans), default=0.0),
                z_max_mm=max((s[1] for s in spans), default=0.0),
            )
        )

    if horizontal:
        geom.z_levels = sorted({round(z, 6) for z, _ in horizontal})
        z_bottom = min(z for z, _ in horizontal)
        for z, bounds in horizontal:
            if abs(z - z_bottom) < 1e-6:
                for b in bounds:
                    if b.outer and b.polygon:
                        geom.outline = [(p[0], p[1]) for p in b.polygon]
                        break
        if geom.bbox_max is not None and len(geom.z_levels) >= 3:
            z_top = max(geom.z_levels)
            inner_z = [z for z in geom.z_levels if z_bottom + 1e-6 < z < z_top - 1e-6]
            xs = sorted({round(x, 6) for axis, x, _ in vertical_inner if axis == "x"})
            ys = sorted({round(y, 6) for axis, y, _ in vertical_inner if axis == "y"})
            if inner_z and len(xs) >= 2 and len(ys) >= 2:
                geom.pocket = (xs[0], ys[0], xs[-1], ys[-1], z_top - inner_z[-1])
    return geom


# --------------------------------------------------------------------------- checks


def _match_holes(
    expected: list[tuple[float, float, float]],
    measured: list[MeasuredHole],
    pos_tol: float,
    dia_tol: float,
) -> tuple[list[Violation], list[tuple[int, int]]]:
    violations: list[Violation] = []
    pairs: list[tuple[float, int, int]] = []
    for i, (ex, ey, _) in enumerate(expected):
        for j, m in enumerate(measured):
            pairs.append((math.hypot(ex - m.x_mm, ey - m.y_mm), i, j))
    pairs.sort()
    used_e: set[int] = set()
    used_m: set[int] = set()
    matched: list[tuple[int, int]] = []
    gate = max(pos_tol, 1.0)
    for dist, i, j in pairs:
        if i in used_e or j in used_m or dist > gate:
            continue
        used_e.add(i)
        used_m.add(j)
        matched.append((i, j))
    for i, j in matched:
        ex, ey, ed = expected[i]
        m = measured[j]
        dist = math.hypot(ex - m.x_mm, ey - m.y_mm)
        if dist > pos_tol:
            violations.append(
                Violation(
                    "hole_position_mismatch",
                    f"hole {i} centre is {dist:.4f} mm from the required position",
                    measured=dist,
                    limit=pos_tol,
                    feature=f"hole[{i}]",
                )
            )
        if abs(ed - m.diameter_mm) > dia_tol:
            violations.append(
                Violation(
                    "hole_diameter_mismatch",
                    f"hole {i} diameter {m.diameter_mm:.4f} mm differs from required {ed:.4f} mm",
                    measured=m.diameter_mm,
                    limit=ed,
                    feature=f"hole[{i}]",
                )
            )
    for i in range(len(expected)):
        if i not in used_e:
            violations.append(
                Violation(
                    "missing_hole",
                    f"required hole {i} at ({expected[i][0]:.3f}, {expected[i][1]:.3f}) "
                    f"diameter {expected[i][2]:.3f} mm not found in STEP",
                    feature=f"hole[{i}]",
                )
            )
    for j in range(len(measured)):
        if j not in used_m:
            violations.append(
                Violation(
                    "extra_hole",
                    f"unexpected hole at ({measured[j].x_mm:.3f}, {measured[j].y_mm:.3f}) in STEP",
                    feature=f"measured_hole[{j}]",
                )
            )
    return violations, matched


def verify_geometry(geom: Geometry, spec: PartSpec) -> list[Violation]:
    """Check reconstructed geometry against the specification's requirements."""
    violations: list[Violation] = []
    c = spec.constraints

    if geom.schema not in ("AP214", "AP242"):
        violations.append(Violation("bad_schema", "FILE_SCHEMA is neither AP214 nor AP242"))
    if geom.length_unit != "mm":
        violations.append(
            Violation("wrong_units", f"length unit is {geom.length_unit or 'missing'}, expected mm")
        )
    if geom.solid_count == 0 or not geom.outline:
        violations.append(Violation("no_solid", "no manifold solid with a readable profile"))
        return violations

    expected_size = spec.expected_bbox_mm or spec.bbox_size_mm()
    size = geom.bbox_size
    assert size is not None and geom.bbox_min is not None
    worst = max(abs(size[k] - expected_size[k]) for k in range(3))
    if worst > c.bbox_tolerance_mm:
        violations.append(
            Violation(
                "bounding_box_mismatch",
                "measured bounding box "
                f"({size[0]:.3f}, {size[1]:.3f}, {size[2]:.3f}) mm differs from required "
                f"({expected_size[0]:.3f}, {expected_size[1]:.3f}, {expected_size[2]:.3f}) mm",
                measured=worst,
                limit=c.bbox_tolerance_mm,
            )
        )
    if geom.bbox_metadata is not None and len(geom.bbox_metadata) == 6 and geom.bbox_max:
        meta_size = tuple(geom.bbox_metadata[k + 3] - geom.bbox_metadata[k] for k in range(3))
        meta_worst = max(abs(meta_size[k] - size[k]) for k in range(3))
        if meta_worst > c.bbox_tolerance_mm:
            violations.append(
                Violation(
                    "bbox_metadata_mismatch",
                    "bounding-box metadata does not match the vertex geometry",
                    measured=meta_worst,
                    limit=c.bbox_tolerance_mm,
                )
            )

    expected_outline = spec.outline_xy()
    if _canonical_polygon(geom.outline) != _canonical_polygon(expected_outline):
        violations.append(
            Violation(
                "profile_mismatch",
                "outer profile read from STEP differs from the specification",
            )
        )

    expected_holes = [(h.x_mm, h.y_mm, h.diameter_mm) for h in spec.holes]
    hole_violations, _ = _match_holes(
        expected_holes, geom.holes, c.position_tolerance_mm, c.diameter_tolerance_mm
    )
    violations.extend(hole_violations)

    # Wall thickness from measured geometry.
    candidates: list[tuple[float, str]] = []
    if geom.bbox_min is not None and geom.bbox_max is not None and geom.z_levels:
        z0 = geom.z_levels[0]
        z1 = geom.z_levels[-1]
        if geom.pocket is not None:
            px0, py0, px1, py1, depth = geom.pocket
            floor_z = z1 - depth
            candidates.append((floor_z - z0, "pocket floor"))
            candidates.append((px0 - geom.bbox_min[0], "pocket wall -X"))
            candidates.append((geom.bbox_max[0] - px1, "pocket wall +X"))
            candidates.append((py0 - geom.bbox_min[1], "pocket wall -Y"))
            candidates.append((geom.bbox_max[1] - py1, "pocket wall +Y"))
        else:
            candidates.append((z1 - z0, "plate thickness"))
    for a in range(len(geom.holes)):
        for b in range(a + 1, len(geom.holes)):
            ha, hb = geom.holes[a], geom.holes[b]
            ligament = (
                math.hypot(ha.x_mm - hb.x_mm, ha.y_mm - hb.y_mm)
                - ha.diameter_mm / 2.0
                - hb.diameter_mm / 2.0
            )
            if ligament < -1e-9:
                violations.append(
                    Violation(
                        "hole_overlap",
                        f"holes {a} and {b} overlap",
                        measured=ligament,
                        feature=f"holes[{a},{b}]",
                    )
                )
            candidates.append((ligament, f"ligament between holes {a} and {b}"))
    if candidates:
        thickness, where = min(candidates, key=lambda t: t[0])
        if thickness < c.min_wall_thickness_mm - 1e-9:
            violations.append(
                Violation(
                    "wall_thickness",
                    f"minimum wall thickness {thickness:.4f} mm ({where}) is below "
                    f"{c.min_wall_thickness_mm:.4f} mm",
                    measured=thickness,
                    limit=c.min_wall_thickness_mm,
                    feature=where,
                )
            )

    # Hole-to-edge clearance against the profile read from STEP, and pocket walls.
    outline = geom.outline
    for j, h in enumerate(geom.holes):
        r = h.diameter_mm / 2.0
        centre = (h.x_mm, h.y_mm)
        dist = _dist_point_polygon_boundary(centre, outline)
        if not _point_in_polygon(centre, outline):
            dist = -dist
        clearance = dist - r
        if geom.pocket is not None:
            rect = geom.pocket[:4]
            clearance = min(clearance, _dist_point_rect(centre, rect) - r)
        if clearance < c.min_hole_edge_distance_mm - 1e-9:
            violations.append(
                Violation(
                    "edge_clearance",
                    f"hole {j} edge distance {clearance:.4f} mm is below "
                    f"{c.min_hole_edge_distance_mm:.4f} mm",
                    measured=clearance,
                    limit=c.min_hole_edge_distance_mm,
                    feature=f"measured_hole[{j}]",
                )
            )
    return violations


def verify_step_text(text: str, spec: PartSpec) -> VerificationReport:
    """Parse STEP text and verify it against a specification."""
    try:
        step = parse_step(text)
        geom = reconstruct(step)
    except (StepParseError, KeyError, IndexError, TypeError, ValueError) as exc:
        return VerificationReport(
            passed=False,
            violations=[Violation("parse_error", f"STEP could not be read: {exc}")],
            geometry=None,
        )
    violations = verify_geometry(geom, spec)
    return VerificationReport(passed=not violations, violations=violations, geometry=geom)


def verify_step_file(path: str, spec: PartSpec) -> VerificationReport:
    """Read a STEP file from disk and verify it against a specification."""
    try:
        with open(path, encoding="utf-8", errors="replace") as handle:
            text = handle.read()
    except OSError as exc:
        return VerificationReport(
            passed=False,
            violations=[Violation("parse_error", f"STEP file could not be opened: {exc}")],
            geometry=None,
        )
    return verify_step_text(text, spec)
