"""Tests for the parametric CAD generator, STEP parser and geometric verifier."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from vericad_parametric.benchmark import DATASET_NAME, DEFAULT_SEED, build_cases, render_case
from vericad_parametric.spec import PartSpec, SpecError
from vericad_parametric.step_parser import StepParseError, parse_step
from vericad_parametric.step_writer import generate_step
from vericad_parametric.verifier import verify_step_file, verify_step_text

REPO_ROOT = Path(__file__).resolve().parent.parent

PLATE: dict[str, Any] = {
    "part_id": "plate_test",
    "kind": "mounting_plate",
    "units": "mm",
    "length_mm": 80.0,
    "width_mm": 50.0,
    "thickness_mm": 6.0,
    "holes": [
        {"x_mm": 10.0, "y_mm": 10.0, "diameter_mm": 6.0},
        {"x_mm": 70.0, "y_mm": 10.0, "diameter_mm": 6.0},
        {"x_mm": 70.0, "y_mm": 40.0, "diameter_mm": 6.0},
        {"x_mm": 10.0, "y_mm": 40.0, "diameter_mm": 6.0},
    ],
    "constraints": {"min_wall_thickness_mm": 2.0, "min_hole_edge_distance_mm": 2.0},
}

BRACKET: dict[str, Any] = {
    "part_id": "bracket_test",
    "kind": "l_bracket",
    "units": "mm",
    "length_mm": 60.0,
    "width_mm": 60.0,
    "thickness_mm": 5.0,
    "flange_width_mm": 20.0,
    "schema": "AP242",
    "holes": [
        {"x_mm": 40.0, "y_mm": 10.0, "diameter_mm": 6.0},
        {"x_mm": 10.0, "y_mm": 32.0, "diameter_mm": 6.0},
        {"x_mm": 10.0, "y_mm": 50.0, "diameter_mm": 6.0},
    ],
    "constraints": {"min_wall_thickness_mm": 2.0, "min_hole_edge_distance_mm": 2.0},
}

POCKET: dict[str, Any] = {
    "part_id": "pocket_test",
    "kind": "pocketed_block",
    "units": "mm",
    "length_mm": 80.0,
    "width_mm": 60.0,
    "thickness_mm": 20.0,
    "height_mm": 20.0,
    "pocket": {
        "x_min_mm": 15.0,
        "y_min_mm": 15.0,
        "x_max_mm": 65.0,
        "y_max_mm": 45.0,
        "depth_mm": 12.0,
    },
    "holes": [
        {"x_mm": 7.5, "y_mm": 7.5, "diameter_mm": 5.0},
        {"x_mm": 72.5, "y_mm": 52.5, "diameter_mm": 5.0},
    ],
    "constraints": {"min_wall_thickness_mm": 2.0, "min_hole_edge_distance_mm": 2.0},
}


def _cases() -> dict[str, Any]:
    return {c.case_id: c for c in build_cases()}


def _case_by_category(category: str, mutation: str | None = None) -> Any:
    for case in build_cases():
        if case.category == category and (mutation is None or case.mutation == mutation):
            return case
    raise AssertionError(f"no case for {category}/{mutation}")


@pytest.mark.parametrize("data", [PLATE, BRACKET, POCKET], ids=["plate", "bracket", "pocket"])
def test_valid_generation_passes(data: dict[str, Any]) -> None:
    spec = PartSpec.from_dict(data)
    text = generate_step(spec)
    assert text.startswith("ISO-10303-21;\nHEADER;\n")
    assert text.endswith("END-ISO-10303-21;\n")
    assert "SI_UNIT(.MILLI.,.METRE.)" in text
    assert "MANIFOLD_SOLID_BREP" in text
    assert text.count("CYLINDRICAL_SURFACE") == len(spec.holes)
    report = verify_step_text(text, spec)
    assert report.passed, report.to_dict()
    assert report.geometry is not None
    assert report.geometry.bbox_size == spec.bbox_size_mm()
    assert len(report.geometry.holes) == len(spec.holes)


def test_schema_header_ap214_and_ap242() -> None:
    ap214 = generate_step(PartSpec.from_dict(PLATE))
    ap242 = generate_step(PartSpec.from_dict(BRACKET))
    assert "AUTOMOTIVE_DESIGN { 1 0 10303 214" in ap214
    assert "AP242_MANAGED_MODEL_BASED_3D_ENGINEERING_MIM_LF" in ap242
    assert parse_step(ap214).schema_text.startswith("AUTOMOTIVE_DESIGN")


def test_round_trip_reconstructs_pocket_and_profile() -> None:
    spec = PartSpec.from_dict(POCKET)
    geom = verify_step_text(generate_step(spec), spec).geometry
    assert geom is not None
    assert geom.pocket == (15.0, 15.0, 65.0, 45.0, 12.0)
    assert geom.z_levels == [0.0, 8.0, 20.0]
    bracket = PartSpec.from_dict(BRACKET)
    geom_b = verify_step_text(generate_step(bracket), bracket).geometry
    assert geom_b is not None
    assert sorted(geom_b.outline) == sorted(bracket.outline_xy())
    assert geom_b.schema == "AP242"
    measured = sorted((h.x_mm, h.y_mm, h.diameter_mm) for h in geom_b.holes)
    assert measured == sorted((h.x_mm, h.y_mm, h.diameter_mm) for h in bracket.holes)


def test_parser_reads_public_nist_ap242_fixture() -> None:
    fixture = REPO_ROOT / "examples" / "public_cad" / "nist_ctc_02_asme1_ap242-e2.stp"
    step = parse_step(fixture.read_text(encoding="utf-8", errors="replace"))
    assert "AP242" in step.schema_text
    assert len(step.by_type("CYLINDRICAL_SURFACE")) > 0
    assert len(step.by_type("ADVANCED_FACE")) > 0


def test_example_specs_load_and_verify() -> None:
    paths = sorted((REPO_ROOT / "examples" / "parametric_cad").glob("*.json"))
    assert len(paths) == 3
    for path in paths:
        spec = PartSpec.from_dict(json.loads(path.read_text(encoding="utf-8")))
        assert verify_step_text(generate_step(spec), spec).passed


def test_bad_schema_detected() -> None:
    case = _case_by_category("bad_schema")
    spec, text = render_case(case)
    report = verify_step_text(text, spec)
    assert not report.passed
    assert report.codes == ["bad_schema"]


@pytest.mark.parametrize("mutation", ["wrong_units_metre", "wrong_units_inch"])
def test_wrong_units_detected(mutation: str) -> None:
    case = _case_by_category("wrong_units", mutation)
    spec, text = render_case(case)
    report = verify_step_text(text, spec)
    assert report.codes == ["wrong_units"]
    assert report.geometry is not None
    assert report.geometry.length_unit in ("m", "inch")


def test_wall_thickness_violation_detected() -> None:
    data = dict(PLATE, thickness_mm=1.5)
    spec = PartSpec.from_dict(data)
    report = verify_step_text(generate_step(spec), spec)
    assert report.codes == ["wall_thickness"]
    violation = report.violations[0]
    assert violation.measured == pytest.approx(1.5)
    assert violation.limit == pytest.approx(2.0)


def test_pocket_floor_thickness_violation_detected() -> None:
    data = json.loads(json.dumps(POCKET))
    data["pocket"]["depth_mm"] = 19.0
    spec = PartSpec.from_dict(data)
    report = verify_step_text(generate_step(spec), spec)
    assert "wall_thickness" in report.codes


def test_edge_clearance_violation_detected() -> None:
    data = json.loads(json.dumps(PLATE))
    data["holes"][0]["x_mm"] = 3.0
    spec = PartSpec.from_dict(data)
    report = verify_step_text(generate_step(spec), spec)
    assert report.codes == ["edge_clearance"]
    assert report.violations[0].measured == pytest.approx(0.0)


def test_l_bracket_inner_corner_clearance_uses_profile_from_step() -> None:
    bracket_cases = [
        c for c in build_cases() if c.category == "edge_clearance" and c.family == "l_bracket"
    ]
    assert bracket_cases
    for case in bracket_cases:
        spec, text = render_case(case)
        assert "edge_clearance" in verify_step_text(text, spec).codes


def test_missing_hole_detected() -> None:
    case = _case_by_category("missing_hole")
    spec, text = render_case(case)
    report = verify_step_text(text, spec)
    assert report.codes == ["missing_hole"]
    assert report.geometry is not None
    assert len(report.geometry.holes) == len(spec.holes) - 1


def test_hole_diameter_mismatch_detected() -> None:
    case = _case_by_category("hole_diameter")
    spec, text = render_case(case)
    assert verify_step_text(text, spec).codes == ["hole_diameter_mismatch"]


def test_bounding_box_mismatch_detected() -> None:
    data = dict(PLATE, expected_bbox_mm=[84.0, 50.0, 6.0])
    spec = PartSpec.from_dict(data)
    report = verify_step_text(generate_step(spec), spec)
    assert report.codes == ["bounding_box_mismatch"]


def test_bounding_box_metadata_mismatch_detected() -> None:
    case = _case_by_category("bounding_box", "bbox_metadata")
    spec, text = render_case(case)
    assert verify_step_text(text, spec).codes == ["bbox_metadata_mismatch"]


def test_truncated_file_is_parse_error() -> None:
    case = _case_by_category("parse_error")
    spec, text = render_case(case)
    assert verify_step_text(text, spec).codes == ["parse_error"]
    with pytest.raises(StepParseError):
        parse_step("not a step file")


def test_verify_step_file_reads_from_disk(tmp_path: Path) -> None:
    spec = PartSpec.from_dict(PLATE)
    path = tmp_path / "plate.step"
    path.write_text(generate_step(spec), encoding="ascii")
    assert verify_step_file(str(path), spec).passed
    assert verify_step_file(str(tmp_path / "missing.step"), spec).codes == ["parse_error"]


def test_invalid_specs_rejected() -> None:
    with pytest.raises(SpecError):
        PartSpec.from_dict(dict(PLATE, kind="sphere"))
    with pytest.raises(SpecError):
        PartSpec.from_dict(dict(PLATE, thickness_mm=-1.0))
    with pytest.raises(SpecError):
        PartSpec.from_dict(dict(PLATE, units="inch"))
    bad_hole = json.loads(json.dumps(PLATE))
    bad_hole["holes"][0]["diameter_mm"] = 0
    with pytest.raises(SpecError):
        PartSpec.from_dict(bad_hole)


def test_generation_is_deterministic_sha256() -> None:
    for data in (PLATE, BRACKET, POCKET):
        spec = PartSpec.from_dict(data)
        digests = {
            hashlib.sha256(generate_step(spec).encode("ascii")).hexdigest() for _ in range(3)
        }
        assert len(digests) == 1
    suite_a = [render_case(c)[1] for c in build_cases(DEFAULT_SEED)]
    suite_b = [render_case(c)[1] for c in build_cases(DEFAULT_SEED)]
    assert suite_a == suite_b


def test_benchmark_suite_expected_codes() -> None:
    cases = build_cases()
    assert len(cases) >= 24
    assert sum(c.expected_violation for c in cases) > 0
    assert sum(not c.expected_violation for c in cases) > 0
    for case in cases:
        spec, text = render_case(case)
        report = verify_step_text(text, spec)
        assert report.codes == case.expected_codes, (case.case_id, report.to_dict())


def test_cli_receipt_is_reproducible(tmp_path: Path) -> None:
    script = REPO_ROOT / "bench" / "parametric_cad" / "run.py"
    outputs = []
    for name in ("a", "b"):
        out_dir = tmp_path / name
        proc = subprocess.run(
            [sys.executable, str(script), "--output-dir", str(out_dir)],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, proc.stdout + proc.stderr
        outputs.append(json.loads((out_dir / "parametric_cad_receipt.json").read_text()))
    first, second = outputs
    assert first["dataset"] == DATASET_NAME
    assert first["dataset_kind"] == "synthetic"
    assert first["n"] == len(build_cases())
    assert first["accuracy"] == 1.0
    assert first["precision"] == 1.0
    assert first["recall"] == 1.0
    assert first["step_suite_sha256"] == second["step_suite_sha256"]
    assert [c["step_sha256"] for c in first["cases"]] == [c["step_sha256"] for c in second["cases"]]
    committed = REPO_ROOT / "results" / "parametric_cad_receipt.json"
    if committed.exists():
        stored = json.loads(committed.read_text(encoding="utf-8"))
        assert stored["step_suite_sha256"] == first["step_suite_sha256"]
        for key in ("n", "accuracy", "precision", "recall", "exact_code_match_rate", "confusion"):
            assert stored[key] == first[key]
