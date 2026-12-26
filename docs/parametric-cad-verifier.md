# Parametric CAD generator and STEP geometry verifier

I wrote a small, CPU-only pipeline that turns a parametric JSON specification into a STEP solid, then reads the STEP file back and checks it against the design requirements. It uses only the Python standard library, so there is no CAD kernel to install. Everything here is synthetic: the parts, the benchmark cases and the deliberate defects.

## What it does

| Stage | Module | Output |
|---|---|---|
| Specification | src/vericad_parametric/spec.py | Typed dataclasses for a mounting plate, an L-bracket or a pocketed block: dimensions in mm, hole positions and diameters, minimum wall thickness, minimum hole-to-edge distance, tolerances |
| Generator | src/vericad_parametric/step_writer.py | ISO-10303-21 STEP, AP214 or AP242, with a boundary representation (planar and cylindrical faces, line and circle edges, vertices), millimetre units and bounding-box metadata |
| Parser | src/vericad_parametric/step_parser.py | HEADER and DATA sections, simple and complex entity instances, resolved references |
| Verifier | src/vericad_parametric/verifier.py | Structured pass/fail report with one entry per violation |
| Benchmark | bench/parametric_cad/run.py | JSON receipt with detection metrics, latency and SHA-256 digests |

The generator builds each part as a prism extruded along Z. The profile is a rectangle, or an L for the bracket. Through holes are cylindrical faces. A pocket is a rectangular opening in the top face with four walls and a floor. Entity numbering, number formatting and the header timestamp are fixed, so the same specification always gives a byte-identical file.

## What the verifier checks

The verifier does not trust the specification for the geometry. It parses the STEP file and rebuilds the solid from its faces:

- FILE_SCHEMA must be AP214 or AP242.
- The length unit must be SI_UNIT(.MILLI.,.METRE.).
- VERTEX_POINT coordinates give the bounding box, which is compared with the required size and with the bounding-box metadata stored in the file.
- The outer edge loop of the bottom face gives the profile, a rectangle or an L.
- CYLINDRICAL_SURFACE entities give the holes: centre and diameter.
- Horizontal faces give the Z levels. Inner vertical faces plus a middle Z level reveal a pocket, which gives the floor thickness and the side-wall thicknesses.

It then checks hole count, positions and diameters, the minimum wall thickness (plate thickness, pocket floor and walls, ligaments between holes) and the hole-to-edge clearance. Clearance is measured against the profile read from the STEP file, including the inner corner of the L, and against the pocket walls.

Violation codes: parse_error, bad_schema, wrong_units, no_solid, bounding_box_mismatch, bbox_metadata_mismatch, profile_mismatch, missing_hole, extra_hole, hole_diameter_mismatch, hole_position_mismatch, wall_thickness, edge_clearance, hole_overlap.

## Benchmark

The suite vericad-parametric-cad-synthetic-v1 has 32 synthetic cases built from seed 20261225: 10 valid parts and 22 parts with deliberate violations.

| Category | Cases |
|---|---|
| Valid plates, L-brackets, pocketed blocks | 10 |
| Wall thickness (thin plate, thin bracket, thin pocket floor, thin pocket wall, holes too close) | 5 |
| Hole-to-edge clearance (plate edge, L inner corner, hole outside the L, hole near pocket, hole breaking an edge) | 5 |
| Bad schema | 2 |
| Wrong units (metre, inch) | 2 |
| Missing hole | 2 |
| Extra hole | 1 |
| Bounding box (scaled geometry, altered metadata, wrong required size) | 3 |
| Hole diameter drift | 1 |
| Truncated file | 1 |

Results from results/parametric_cad_receipt.json, measured on CPU with Python 3.13:

| Metric | Value |
|---|---|
| Cases (n) | 32 |
| Confusion (TP / FP / TN / FN) | 22 / 0 / 10 / 0 |
| Accuracy | 1.0 |
| Precision | 1.0 |
| Recall | 1.0 |
| Exact violation-code match | 32 / 32 |
| Mean verification latency per case | 4.4992 ms (median 4.3649 ms; varies between runs) |
| STEP suite SHA-256 | 9d2c79878dc584c31c02f503e1755aaa415bb1254b40a9169d4ecec833d8743d |

These scores are measured on a synthetic suite whose defects I designed, so they show that each implemented check fires on its intended defect. They do not measure performance on industrial STEP files from commercial CAD systems. The scope is prismatic parts extruded along Z with through holes along Z and one rectangular pocket.

## Reproduce

From the repository root, with Python 3.10 or newer:

    PYTHONPATH=src python3 bench/parametric_cad/run.py --output-dir results && PYTHONPATH=src python3 -m pytest -q tests/test_parametric_cad.py

The command exits with status 0 only when every case reports exactly the expected violation codes. Latency is the only field in the receipt that changes between runs. The STEP digests and the detection metrics are deterministic.

To generate one part from an example specification:

    PYTHONPATH=src python3 -c "from vericad_parametric import load_spec, write_step; write_step(load_spec('examples/parametric_cad/l_bracket.json'), '/tmp/l_bracket.step')"
