# Synthetic CAD Drawing-to-Structure Benchmark with Verifier

A **100% synthetic, CPU-runnable benchmark and deterministic verifier** for evaluating structured extraction, BOM consistency inspection, and tolerance/GD&T parsing on 2D mechanical engineering drawings — with a strict **unseen layout-family split** to measure out-of-distribution generalization.

## Motivation

Document parsers and multimodal models often score near 100% on familiar drawing templates while failing silently on unseen title-block geometries, reordered BOM columns, or mixed unit systems (`mm` vs `in`). This benchmark pairs a deterministic vector-PDF + PNG synthetic drawing generator with an independent, ground-truth-free **engineering consistency verifier** so models can be evaluated on both accuracy and structural self-consistency.

## Tasks

1. **Task 1 — Field Extraction to JSON:** Extract title block (`drawing_number`, `revision`, `unit`, `scale`, `standard`), dimensions, GD&T feature control frames, BOM rows, and callout balloons into a typed JSON schema. Reported via per-field accuracy, multiset F1, and full-sheet exact match.
2. **Task 2 — BOM Callout ↔ Quantity Consistency:** Detect controlled consistency defects injected on ~35% of sheets — including the classic *"two labels, four nuts"* quantity mismatch (`qty_mismatch`), `missing_balloon`, and `orphan_balloon` — scored by precision, recall, F1, and exact defect-type match.
3. **Task 3 — Tolerance & GD&T Parsing:** Parse linear, diameter, radius, and angular dimensions across bilateral (`+/-0.10`), asymmetric (`+0.08/-0.03`), and limit (`12.05/11.95`) styles into unified millimetres (`1 in = 25.4 mm`), plus boxed GD&T feature control frames (symbol, tolerance zone, diameter/MMC/LMC modifiers, and datum hierarchy).
4. **Deterministic Verifier (5 Checks, No Ground Truth Required):**
   - `schema_valid`: valid synthetic drawing ID, revision, unit, standard, non-empty dimensions & BOM.
   - `unit_consistent`: all extracted dimensions and GD&T frames match the title-block unit.
   - `tolerance_bounds_valid`: `nominal > 0`, `lower_tol <= upper_tol`, and `tolerance_zone > 0`.
   - `bom_balloon_consistent`: declared BOM defects exactly match the discrepancies implied by predicted BOM quantities vs. predicted balloons.
   - `gdt_datum_integrity`: valid datum letters, no duplicate datums, flatness frames carry 0 datums, orientation/location frames carry `>= 1` datum.

## Dataset & Unseen Layout-Family Split

- **Dataset:** `synthetic-cad-drawing-structure-v1`
- **Generator seed:** `20261225`
- **Total sheets (`n`):** `240` (`train = 160`, `test_unseen_layout = 80`, sheets with BOM defects = `79`)
- **Smoke subset (`--smoke`):** `20` sheets (`12` train + `8` unseen-layout test, runs in <10 s on CPU)
- **Artifacts per sheet:** Vector PDF 1.4, rendered 1.5x PNG, and exact `ground_truth.json` + `manifest.jsonl`.

| Layout Family | Split | n (Full) | Title Block Style & Labels | BOM Column Order |
| --- | --- | ---: | --- | --- |
| `L1_ansi_bottom_right` | `train` | 40 | Bottom-right inline (`DWG NO:`, `REV:`, `UNITS:`, `STD:`) | `ITEM \| PART NAME \| QTY \| MATERIAL` |
| `L2_iso_bottom_strip` | `train` | 40 | Bottom strip inline (`DRAWING NO:`, `REVISION:`, `UNIT:`, `STANDARD:`) | `ITEM \| PART NAME \| QTY \| MATERIAL` |
| `L3_split_two_col` | `train` | 40 | Top-right inline (`DWG. NO.:`, `REV.:`, `UNITS:`, `SPEC:`) | `ITEM \| PART NAME \| QTY \| MATERIAL` |
| `L4_compact_header_tb` | `train` | 40 | Top header strip (`DOC ID:`, `REV:`, `MEAS UNIT:`, `STD:`) | `ITEM \| PART NAME \| QTY \| MATERIAL` |
| `L5_left_bom_grid` | `test_unseen_layout` | 40 | **Stacked two-line** (`DWG. NO. / REV / UNIT` over values) | **Reordered:** `QTY \| ITEM \| MATERIAL \| DESCRIPTION` |
| `L6_rotated_detail_block` | `test_unseen_layout` | 40 | **Abbreviated top-left** (`PART DWG #`, `ISSUE`, `DIM IN`, `NORM`) | **Reordered & renamed:** `NO. \| COMPONENT \| MATL \| COUNT` |

## Reproduced CPU Benchmark Table

- **Dataset:** `synthetic-cad-drawing-structure-v1` | **Seed:** `20261225` | **n:** `240` (`train=160`, `test_unseen_layout=80`)
- **Hardware:** `Intel(R) Xeon(R) Processor (8 vCPU, CPU-only)` | **Total wall time:** `100.1 s` (`deterministic_pdf`: `0.07 s`, `ocr_tesseract`: `88.79 s`)

| Baseline | Split | n | Dwg# | Rev | Unit | Std | TB Exact | BOM F1 | BOM Defect F1 | Dim Tol F1 | GD&T F1 | Full Exact | Verifier Pass |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `deterministic_pdf` | `train` | 160 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| `deterministic_pdf` | `test_unseen_layout` | 80 | 100.0% | 0.0% | 0.0% | 100.0% | 0.0% | 0.0% | 0.0% | 79.6% | 100.0% | 0.0% | 0.0% |
| `ocr_tesseract` | `train` | 160 | 100.0% | 93.8% | 100.0% | 100.0% | 93.8% | 66.1% | 52.5% | 79.0% | 0.0% | 0.0% | 0.0% |
| `ocr_tesseract` | `test_unseen_layout` | 80 | 100.0% | 0.0% | 0.0% | 100.0% | 0.0% | 0.0% | 0.0% | 70.4% | 1.7% | 0.0% | 0.0% |

**Key diagnostic takeaways:**
- On `train`, `deterministic_pdf` achieves 100% across all tasks, confirming exact ground-truth alignment.
- On `test_unseen_layout`, `deterministic_pdf` retains globally distinctive tokens (drawing ID, standard, GD&T frames) but fails on stacked two-line title blocks, unseen label phrasing, and reordered BOM columns — causing inch-sheet dimensions to default to `mm` (dropping Dim Tol F1 to 79.6%) and driving Verifier Pass to 0.0%.
- On `train`, `ocr_tesseract` (Tesseract 5.5.0 CLI, `--psm 6`) exposes classic raster-OCR failure modes: boxed GD&T feature control frames are missed, circled callout balloons degrade BOM defect F1 (52.5%), and alphanumeric material strings introduce BOM row noise (66.1% F1).

## Quickstart (CPU-Only)

```bash
# 20-sheet CI smoke subset + unit tests + clean-room gate (<10s on CPU)
make bench-smoke

# Full 240-sheet benchmark on CPU (writes results/drawing_structure_summary.{json,md})
make bench

# Clean-room gate only
make clean-room
```

Or invoke the CLI directly:

```bash
PYTHONPATH=src python3 bench/drawing_structure/run.py \
  --sheets 240 --seed 20261225 --output-dir results --baselines deterministic,ocr
```

If `tesseract` is not installed on `PATH`, the `ocr` baseline is automatically marked `available: false` while `deterministic_pdf` runs normally.

## Plugging In an Open VLM

Implement the `BaselinePredictor` protocol in `src/vericad_bench/baselines/protocol.py`:

```python
from vericad_bench.schema import DrawingRecord, PredictorInput

class MyVlmBaseline:
    name = "my_vlm"

    def is_available(self) -> bool:
        return True

    def predict(self, entry: PredictorInput) -> DrawingRecord:
        # Read entry.png_path, call your VLM (e.g., Pixtral / Qwen-VL),
        # parse JSON into DrawingRecord, and optionally check verify_drawing(pred).
        ...
```

## Limitations & Clean-Room Guarantee

- **Synthetic geometry:** Part views use clean geometric silhouettes rather than dense multi-view orthographic projections or scanned blueprints with hand-drawn redlines; real-world noise (skew, stamp occlusion, dense hatching) is harder than this synthetic baseline.
- **No GPU required:** Core generation, deterministic PDF parsing, and scoring depend only on the Python standard library and `Pillow`. OCR uses the system `tesseract` CLI via `subprocess`.
- **Clean-room guarantee:** 100% synthetic drawing IDs (`SYN-2026-0001`..`SYN-2026-0240`) and generic mechanical parts. Zero proprietary drawings, partner identifiers, or private metrics. Verified automatically by `scripts/clean_room_check.py`.

## Split Design Note

The default 240-sheet benchmark uses a **4 train / 2 held-out** layout-family split (`L1`–`L4`: 160 train sheets; `L5`–`L6`: 80 unseen-layout test sheets, 40 sheets per family, zero layout overlap) so predictors see diverse inline/table/callout variants during development while reserving stacked-header and reordered-column families strictly for held-out evaluation.
