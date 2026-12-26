"""Deterministic ISO-10303-21 (STEP) writer for synthetic prismatic parts.

The writer emits an AP214 (AUTOMOTIVE_DESIGN) or AP242 boundary representation:
MANIFOLD_SOLID_BREP -> CLOSED_SHELL -> ADVANCED_FACE on PLANE or
CYLINDRICAL_SURFACE, bounded by EDGE_LOOP / ORIENTED_EDGE / EDGE_CURVE with LINE
and CIRCLE curves, VERTEX_POINT and CARTESIAN_POINT. Length units are millimetres
(SI_UNIT(.MILLI.,.METRE.)).

Supported solids are prisms extruded along +Z (rectangle or L profile) with
through holes along Z and, for pocketed blocks, one rectangular pocket opened
from the top. Entity numbering, number formatting and the header timestamp are
fixed, so the same specification always produces byte-identical output.
"""

from __future__ import annotations

import math

from .spec import PartSpec

Point3 = tuple[float, float, float]
Point2 = tuple[float, float]

SCHEMA_IDS = {
    "AP214": "AUTOMOTIVE_DESIGN { 1 0 10303 214 1 1 1 1 }",
    "AP242": "AP242_MANAGED_MODEL_BASED_3D_ENGINEERING_MIM_LF { 1 0 10303 442 1 1 4 }",
}
FIXED_TIMESTAMP = "2026-01-01T00:00:00"
BBOX_ITEM_NAME = "vericad_bounding_box_mm"


def fmt(value: float) -> str:
    """Format a real number the way STEP expects (always with a decimal point)."""
    if abs(value) < 5e-10:
        value = 0.0
    text = f"{value:.6f}".rstrip("0")
    if text.endswith("."):
        text += "0"
    return text


def _step_string(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


class StepBuilder:
    """Accumulates STEP entity instances with sequential identifiers."""

    def __init__(self) -> None:
        self._entities: list[str] = []
        self._points: dict[Point3, int] = {}
        self._vertices: dict[Point3, int] = {}
        self._directions: dict[Point3, int] = {}

    def add(self, body: str) -> int:
        self._entities.append(body)
        return len(self._entities)

    def render(self) -> list[str]:
        return [f"#{i}={body};" for i, body in enumerate(self._entities, start=1)]

    def point(self, p: Point3) -> int:
        key = _norm(p)
        if key not in self._points:
            coords = ",".join(fmt(c) for c in key)
            self._points[key] = self.add(f"CARTESIAN_POINT('',({coords}))")
        return self._points[key]

    def vertex(self, p: Point3) -> int:
        key = _norm(p)
        if key not in self._vertices:
            self._vertices[key] = self.add(f"VERTEX_POINT('',#{self.point(key)})")
        return self._vertices[key]

    def direction(self, d: Point3) -> int:
        key = _norm(d)
        if key not in self._directions:
            coords = ",".join(fmt(c) for c in key)
            self._directions[key] = self.add(f"DIRECTION('',({coords}))")
        return self._directions[key]

    def axis(self, origin: Point3, normal: Point3, ref: Point3) -> int:
        return self.add(
            f"AXIS2_PLACEMENT_3D('',#{self.point(origin)},"
            f"#{self.direction(normal)},#{self.direction(ref)})"
        )

    def line_edge(self, a: Point3, b: Point3) -> int:
        d = _unit(_sub(b, a))
        length = math.dist(a, b)
        vec = self.add(f"VECTOR('',#{self.direction(d)},{fmt(length)})")
        line = self.add(f"LINE('',#{self.point(a)},#{vec})")
        return self.add(f"EDGE_CURVE('',#{self.vertex(a)},#{self.vertex(b)},#{line},.T.)")

    def circle_edge(self, center: Point3, radius: float) -> int:
        placement = self.axis(center, (0.0, 0.0, 1.0), (1.0, 0.0, 0.0))
        circle = self.add(f"CIRCLE('',#{placement},{fmt(radius)})")
        seam = (center[0] + radius, center[1], center[2])
        v = self.vertex(seam)
        return self.add(f"EDGE_CURVE('',#{v},#{v},#{circle},.T.)")


def _norm(p: Point3) -> Point3:
    return tuple(0.0 if abs(c) < 5e-10 else round(c, 9) for c in p)  # type: ignore[return-value]


def _sub(a: Point3, b: Point3) -> Point3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _unit(v: Point3) -> Point3:
    n = math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2)
    return (v[0] / n, v[1] / n, v[2] / n)


class _Solid:
    """Builds the faces of one prismatic solid."""

    def __init__(self, builder: StepBuilder) -> None:
        self.b = builder
        self.faces: list[int] = []

    def _oriented(self, edge: int, forward: bool) -> int:
        flag = ".T." if forward else ".F."
        return self.b.add(f"ORIENTED_EDGE('',*,*,#{edge},{flag})")

    def polygon_loop(self, points: list[Point3]) -> int:
        oriented: list[int] = []
        n = len(points)
        for i in range(n):
            a, c = points[i], points[(i + 1) % n]
            oriented.append(self._oriented(self.b.line_edge(a, c), True))
        refs = ",".join(f"#{e}" for e in oriented)
        return self.b.add(f"EDGE_LOOP('',({refs}))")

    def circle_loop(self, center: Point3, radius: float) -> int:
        edge = self.b.circle_edge(center, radius)
        return self.b.add(f"EDGE_LOOP('',(#{self._oriented(edge, True)}))")

    def plane_face(
        self,
        outer: list[Point3],
        normal: Point3,
        inner_polygons: list[list[Point3]] | None = None,
        inner_circles: list[tuple[Point3, float]] | None = None,
    ) -> None:
        ref = (1.0, 0.0, 0.0) if abs(normal[2]) > 0.5 else (0.0, 0.0, 1.0)
        if abs(normal[1]) > 0.5:
            ref = (1.0, 0.0, 0.0)
        plane = self.b.add(f"PLANE('',#{self.b.axis(outer[0], normal, ref)})")
        bounds = [self.b.add(f"FACE_OUTER_BOUND('',#{self.polygon_loop(outer)},.T.)")]
        for poly in inner_polygons or []:
            bounds.append(self.b.add(f"FACE_BOUND('',#{self.polygon_loop(poly)},.T.)"))
        for center, radius in inner_circles or []:
            loop = self.circle_loop(center, radius)
            bounds.append(self.b.add(f"FACE_BOUND('',#{loop},.T.)"))
        refs = ",".join(f"#{x}" for x in bounds)
        self.faces.append(self.b.add(f"ADVANCED_FACE('',({refs}),#{plane},.T.)"))

    def cylinder_face(self, bottom: Point3, top_z: float, radius: float) -> None:
        placement = self.b.axis(bottom, (0.0, 0.0, 1.0), (1.0, 0.0, 0.0))
        cyl = self.b.add(f"CYLINDRICAL_SURFACE('',#{placement},{fmt(radius)})")
        top = (bottom[0], bottom[1], top_z)
        seam_b = (bottom[0] + radius, bottom[1], bottom[2])
        seam_t = (bottom[0] + radius, bottom[1], top_z)
        lower = self.b.circle_edge(bottom, radius)
        upper = self.b.circle_edge(top, radius)
        seam = self.b.line_edge(seam_b, seam_t)
        oriented = [
            self._oriented(lower, True),
            self._oriented(seam, True),
            self._oriented(upper, False),
            self._oriented(seam, False),
        ]
        refs = ",".join(f"#{e}" for e in oriented)
        loop = self.b.add(f"EDGE_LOOP('',({refs}))")
        bound = self.b.add(f"FACE_OUTER_BOUND('',#{loop},.T.)")
        # A hole wall faces inward, so the face normal is opposite to the surface normal.
        self.faces.append(self.b.add(f"ADVANCED_FACE('',(#{bound}),#{cyl},.F.)"))


def _signed_area(poly: list[Point2]) -> float:
    area = 0.0
    for i, (x1, y1) in enumerate(poly):
        x2, y2 = poly[(i + 1) % len(poly)]
        area += x1 * y2 - x2 * y1
    return area / 2.0


def generate_step(spec: PartSpec) -> str:
    """Generate a deterministic STEP file (as text) from a parametric spec."""
    b = StepBuilder()
    solid = _Solid(b)
    outline = spec.outline_xy()
    if _signed_area(outline) < 0:
        outline = list(reversed(outline))
    lx, ly, lz = spec.bbox_size_mm()
    holes = list(spec.holes)

    def bottom(p: Point2) -> Point3:
        return (p[0], p[1], 0.0)

    def top(p: Point2) -> Point3:
        return (p[0], p[1], lz)

    hole_circles_bottom = [((h.x_mm, h.y_mm, 0.0), h.radius_mm) for h in holes]
    hole_circles_top = [((h.x_mm, h.y_mm, lz), h.radius_mm) for h in holes]

    # Bottom face (normal -Z): reverse the CCW outline so the loop is clockwise
    # when seen from below.
    solid.plane_face(
        [bottom(p) for p in reversed(outline)],
        (0.0, 0.0, -1.0),
        inner_circles=hole_circles_bottom,
    )

    # Top face(s).
    if spec.kind == "pocketed_block" and spec.pocket is not None:
        pk = spec.pocket
        mouth = [
            (pk.x_min_mm, pk.y_min_mm),
            (pk.x_max_mm, pk.y_min_mm),
            (pk.x_max_mm, pk.y_max_mm),
            (pk.x_min_mm, pk.y_max_mm),
        ]
        solid.plane_face(
            [top(p) for p in outline],
            (0.0, 0.0, 1.0),
            inner_polygons=[[top(p) for p in reversed(mouth)]],
            inner_circles=hole_circles_top,
        )
        zf = lz - pk.depth_mm
        solid.plane_face(
            [(x, y, zf) for x, y in mouth],
            (0.0, 0.0, 1.0),
        )
        n = len(mouth)
        for i in range(n):
            (x1, y1), (x2, y2) = mouth[i], mouth[(i + 1) % n]
            dx, dy = x2 - x1, y2 - y1
            # Inward normal (towards the pocket interior, left of a CCW edge).
            normal = _unit((-dy, dx, 0.0))
            quad = [(x1, y1, zf), (x2, y2, zf), (x2, y2, lz), (x1, y1, lz)]
            solid.plane_face(quad, normal)
    else:
        solid.plane_face(
            [top(p) for p in outline],
            (0.0, 0.0, 1.0),
            inner_circles=hole_circles_top,
        )

    # Side faces: outward normal is to the right of each CCW outline edge.
    n = len(outline)
    for i in range(n):
        (x1, y1), (x2, y2) = outline[i], outline[(i + 1) % n]
        normal = _unit((y2 - y1, -(x2 - x1), 0.0))
        quad = [(x1, y1, 0.0), (x1, y1, lz), (x2, y2, lz), (x2, y2, 0.0)]
        solid.plane_face(quad, normal)

    for h in holes:
        solid.cylinder_face((h.x_mm, h.y_mm, 0.0), lz, h.radius_mm)

    shell_refs = ",".join(f"#{f}" for f in solid.faces)
    shell = b.add(f"CLOSED_SHELL('',({shell_refs}))")
    brep = b.add(f"MANIFOLD_SOLID_BREP({_step_string(spec.part_id)},#{shell})")

    # Product structure, units and representation context.
    app_ctx = b.add("APPLICATION_CONTEXT('core data for automotive mechanical design processes')")
    protocol = (
        "automotive_design"
        if spec.schema == "AP214"
        else "ap242_managed_model_based_3d_engineering"
    )
    b.add(f"APPLICATION_PROTOCOL_DEFINITION('international standard','{protocol}',2010,#{app_ctx})")
    prod_ctx = b.add(f"PRODUCT_CONTEXT('',#{app_ctx},'mechanical')")
    pid = _step_string(spec.part_id)
    product = b.add(f"PRODUCT({pid},{pid},'',(#{prod_ctx}))")
    formation = b.add(f"PRODUCT_DEFINITION_FORMATION('','',#{product})")
    def_ctx = b.add(f"PRODUCT_DEFINITION_CONTEXT('part definition',#{app_ctx},'design')")
    definition = b.add(f"PRODUCT_DEFINITION('design','',#{formation},#{def_ctx})")
    prod_shape = b.add(f"PRODUCT_DEFINITION_SHAPE('','',#{definition})")

    length_unit = b.add("(LENGTH_UNIT()NAMED_UNIT(*)SI_UNIT(.MILLI.,.METRE.))")
    angle_unit = b.add("(NAMED_UNIT(*)PLANE_ANGLE_UNIT()SI_UNIT($,.RADIAN.))")
    solid_unit = b.add("(NAMED_UNIT(*)SI_UNIT($,.STERADIAN.)SOLID_ANGLE_UNIT())")
    uncertainty = b.add(
        f"UNCERTAINTY_MEASURE_WITH_UNIT(LENGTH_MEASURE(1.E-06),#{length_unit},"
        "'distance_accuracy_value','confusion accuracy')"
    )
    context = b.add(
        "(GEOMETRIC_REPRESENTATION_CONTEXT(3)"
        f"GLOBAL_UNCERTAINTY_ASSIGNED_CONTEXT((#{uncertainty}))"
        f"GLOBAL_UNIT_ASSIGNED_CONTEXT((#{length_unit},#{angle_unit},#{solid_unit}))"
        "REPRESENTATION_CONTEXT('Context #1','3D Context with UNIT and UNCERTAINTY'))"
    )
    origin = b.axis((0.0, 0.0, 0.0), (0.0, 0.0, 1.0), (1.0, 0.0, 0.0))
    shape_rep = b.add(
        f"ADVANCED_BREP_SHAPE_REPRESENTATION('',(#{brep},#{origin}),#{context})"
    )
    b.add(f"SHAPE_DEFINITION_REPRESENTATION(#{prod_shape},#{shape_rep})")

    # Bounding-box metadata (checked against the geometry by the verifier).
    bbox_text = ",".join(fmt(v) for v in (0.0, 0.0, 0.0, lx, ly, lz))
    item = b.add(f"DESCRIPTIVE_REPRESENTATION_ITEM('{BBOX_ITEM_NAME}',{_step_string(bbox_text)})")
    bbox_rep = b.add(f"REPRESENTATION('bounding box',(#{item}),#{context})")
    prop = b.add(f"PROPERTY_DEFINITION('bounding box','axis-aligned extents in mm',#{definition})")
    b.add(f"PROPERTY_DEFINITION_REPRESENTATION(#{prop},#{bbox_rep})")

    header = [
        "ISO-10303-21;",
        "HEADER;",
        "FILE_DESCRIPTION(('VERICAD synthetic parametric part'),'2;1');",
        f"FILE_NAME({_step_string(spec.part_id + '.step')},{_step_string(FIXED_TIMESTAMP)},"
        "('LYFTIUM'),(''),'vericad_parametric','VERICAD','');",
        f"FILE_SCHEMA(({_step_string(SCHEMA_IDS[spec.schema])}));",
        "ENDSEC;",
        "DATA;",
    ]
    footer = ["ENDSEC;", "END-ISO-10303-21;"]
    return "\n".join(header + b.render() + footer) + "\n"


def write_step(spec: PartSpec, path: str) -> str:
    """Write the STEP file and return its text."""
    text = generate_step(spec)
    with open(path, "w", encoding="ascii", newline="\n") as handle:
        handle.write(text)
    return text
