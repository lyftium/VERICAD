<p align="center">
  <img src="docs/vericad-logo.svg" alt="VERICAD" width="380" height="80" />
</p>

# VERICAD | Aerospace CAD & drawing studio

I built VERICAD to help engineers trace a part from a drawing to its parts list and STEP geometry. The local workbench prepares CATIA V5 macros and draft AS9102 inspection records for human review.

**What if the columns move?** My first reader missed all 286 parts-list rows on two synthetic layouts. [See the fix, the OCR comparison and the remaining balloon errors](docs/reading-reordered-columns.md).

**[Launch the live browser CAD studio](https://lyftium.github.io/demos/vericad/index.html)** · [Explore VERICAD](https://lyftium.github.io/vericad.html) · [Tesla T4 OBB + TrOCR Benchmark](docs/BENCHMARK_OBB_AND_CROP_VLM.md) · [Run the dataset compiler](#open-source-compiler) · [Architecture](docs/CAD_AI_ARCHITECTURE.md) · [Website](https://lyftium.github.io)

[![Unified Aero ML GD&T review and CATIA V5 Drafter Assistant in VERICAD Dark Precision Mode](docs/screenshots/08-aero-ml-catia.png)](https://lyftium.github.io/vericad.html#aero-ml)

*Dark Precision workbench running live ASME Y14.5 GD&T + 2D↔3D STEP feature matching alongside CATIA V5 `.CATScript` drafting audit and macro generation.*

## Parametric CAD generator and STEP geometry verifier

The [parametric CAD verifier](docs/parametric-cad-verifier.md) turns a JSON specification for a mounting plate, an L-bracket or a pocketed block into a STEP solid, then reads that STEP file back and checks it against the design requirements. The verifier rebuilds the solid from the STEP faces (profile, cylindrical hole surfaces, Z levels and millimetre units) instead of trusting values stored with the file. It reports one violation code per problem, such as a missing hole, a thin wall or insufficient hole-to-edge clearance.

```bash
PYTHONPATH=src python3 bench/parametric_cad/run.py --output-dir results && PYTHONPATH=src python3 -m pytest -q tests/test_parametric_cad.py
```

The benchmark uses synthetic parts only. Its scope is prismatic parts extruded along Z; see the document for the full list of checks and limits.

## What I built

I built VERICAD to help engineers check complex assemblies before submitting a drawing for review. The local workbench connects a visual finding to a specific region on the sheet. An engineer can inspect the evidence, reject the suggested location or flag an unreadable value for manual review.

| Engineering problem | My approach |
|---|---|
| Small text and symbols on dense drawings | Use PDF text and geometry where available, then object detection and OCR for image regions. |
| A part appears in more than one view | Link callouts to the bill of materials (BOM). Check quantity and revision separately against CATIA V5 and SmarTeam exports. |
| GD&T frames and 2D↔3D mismatches | Validate ASME Y14.5-2018 Feature Control Frame syntax and declared datums deterministically (`vericad_checks.gdt_fcf`), parse ISO 10303-242 STEP AP242 semantic PMI (`vericad_checks.ap242_pmi`), export/parse ISO 23952 QIF 3.0 XML (`vericad_checks.qif_export`), audit ASCII DXF `DimFake` & `TOLERANCE` FCFs (`vericad_checks.dxf_audit`), and run 1D WC/RSS/Bender/Cp/Cpk/Monte Carlo tolerance stack-ups (`vericad_checks.stackup`) (`human_verified = false`, CAD never auto-edited). |
| Revision-to-revision AS9102 changes | Diff characteristic ledgers across revisions while preserving unchanged balloon IDs to scope a partial Form 3 scaffold (`PRE-PROD`, actuals null) via `vericad_checks.delta_fai`. |
| A reviewer rejects a proposed location | Preserve the rejection as a hard negative and group pages by source document before splitting training data. |

**Public scope.** This repository contains the Python dataset compiler, the 6 pure-Python `vericad_checks` modules (`gdt_fcf`, `ap242_pmi`, `qif_export`, `dxf_audit`, `delta_fai`, `stackup`), the live [5-workflow browser CAD studio](https://lyftium.github.io/demos/vericad/index.html), a reproducible drawing example, evaluation records, and screenshots. The full workbench, model weights, and CAD connectors remain private. Engineers retain approval authority.

## Reproduce the example

The [page-specific extraction script](bench/nasa_trace.py) reads item, quantity and part number from separate columns on PDF page 92. **14 of 14 part numbers** match the [reference list](bench/gold_nasa_p092_part_numbers.json). Both use the same public PDF text layer. This checks column alignment on one known layout. Performance on scans or unseen layouts remains unmeasured by this example.

From the repository root, with Python 3.10 or newer, run

```bash
python -m pip install pymupdf
python bench/nasa_trace.py
```

[Source PDF](examples/public_cad/NASA_GSFC-X-673-64-1F.pdf) · [Extracted rows and callout locations](results/nasa-trace.json)

**Why keep the geometry?** In two separate single-page Qwen2-VL trials, one run failed the coordinate format check and the other returned item numbers instead of part numbers. Both scored 0/1 under their respective rules. These are separate experiments from the deterministic example. [First run](results/nasa-p092-qwen2vl-2b-q4.json) · [Rerun](results/nasa-p092-qwen2vl-2b-q4-rerun.json)

## The review loop

### 1. Drawing pre-check

Drop a PDF, DXF, or raster sheet. Optional 3D inputs include STEP, `.3dxml`, and CAD assembly files. The page reports whether the local detector, CAD import, and rulebook are ready before the run starts.

![VERICAD drawing pre-check on a local workstation](docs/screenshots/01-workspace-upload.png)

### 2. Findings on the drawing

In the shuttle payload example, VERICAD reads `584.00` but cannot establish a unit from this excerpt. The reviewer should check the complete source before suggesting a change. A missing unit in a crop does not establish an error in the drawing.

![An engineer checks a dimension on the shuttle payload outline](docs/screenshots/07-shuttle.png)

**Image sources.** The English screenshots use details from the [public manual](examples/public_cad/README.md), PDF pages 62 (mechanical schematic, rotated upright), 64 (shuttle outline) and 92 (parts list). The screenshots show local review sessions. The reproducible 14-item extraction uses only page 92.

[Inspect the full-resolution drawing view](docs/screenshots/02-annotated-drawing.png)

### 3. Parts list and balloon review

On PDF page 92 the local run linked 14 parts list rows to 19 numbered labels. Filtering for `MS20500` leaves three rows. Select item 13 to see its two source crops next to the quantity of four. An additional line without a readable item number remains flagged for review.

![Item 13 in the parts list, with two matching labels and four nuts required](docs/screenshots/03-checklist-review.png)

### 4. STEP geometry inspection

I used the independent NIST CTC-02 model to exercise the 3D viewer. These two captures show the same housing in Dark Precision Mode. The NASA sheet describes a different assembly, so these examples do not establish a 2D to 3D match.

![SolidCraft B-Rep Studio inside VERICAD](docs/screenshots/04-engineering-3d-suite.png)

[Inspect the wireframe, diameter markers and overall dimensions](docs/screenshots/06-geometry.png)

### 4b. GD&T review & CATIA V5 `.CATScript` drafting audit

The same Step 3 workspace groups deterministic ASME Y14.5-2018 GD&T / 2D↔3D STEP binding review alongside the CATIA V5 Drafter Assistant, flagging `DimFake` overrides, stale views, and datum mismatches while keeping `human_verified=false`.

![Unified Aero ML GD&T review and CATIA V5 Drafter Assistant in VERICAD Dark Precision Mode](docs/screenshots/08-aero-ml-catia.png)

### 5. Export and training packs

Export the review dossier, first-article draft, and marked PDF. The same session can compile checker feedback into local training packs, with optional SHA-256 redaction of part numbers and customer names.

![Selected shuttle measurement and draft feedback for the designer](docs/screenshots/05-export-active-learning.png)

---

## How the product is built

Perception and compliance stay separate. Vision and vector extraction propose locations. Deterministic drawing checks and the human checker decide what is accepted.

```mermaid
flowchart LR
    A["2D drawings and optional 3D CAD"] --> B["Local perception<br/>vectors, OCR, symbol detection, B-Rep"]
    B --> C["Drawing checks<br/>title block, BOM, GD&T, notes"]
    C --> D["On-prem review studio<br/>evidence crops, zone verdicts, 2D/3D"]
    D --> E["Export<br/>dossier, FAIR draft, marked PDF"]
    D --> F["Active-learning compiler<br/>SHA-256 group split"]
    F --> G["YOLO pack, ChatML SFT,<br/>hard negatives, rule-gap roadmap"]
```

Technical design: [`docs/CAD_AI_ARCHITECTURE.md`](docs/CAD_AI_ARCHITECTURE.md)

This public repository publishes the architecture note, workbench screenshots, compiled sample artifacts, and the pure-Python `vericad-compile` package.

---

## Open-source compiler

`vericad-compile` turns a drawing-review record into leak-free YOLO labels, ChatML SFT pairs, hard negatives, and a rule-gap roadmap.

```bash
git clone https://github.com/lyftium/VERICAD.git
cd VERICAD
pip install -e .

vericad-compile \
  --input examples/nasa_gsfc_active_learning_sample.json \
  --out /tmp/vericad_pack \
  --val-ratio 0.2

vericad-compile \
  --input examples/nasa_gsfc_active_learning_sample.json \
  --out /tmp/vericad_pack_anon \
  --anonymize
```

A sample review record and compiled outputs live in [`examples/`](examples/):

| Artifact | What it shows |
|---|---|
| [YOLO dataset config](examples/compiled_yolo_data.yaml) | Eight-class drawing taxonomy |
| [ChatML SFT pairs](examples/compiled_sft_chatml_sample.jsonl) | `system` / `user` / `assistant` records with checker provenance |
| [Rule-gap roadmap](examples/sample_rule_gap_roadmap.md) | Compiler-generated follow-up list |

CI on this repository checks the compiler contract:

- Multi-sheet drawings that share `document_sha256` never leak across train and validation splits.
- Checker `Wrong zone` rejections leave the positive YOLO labels and go to `hard_negatives.jsonl`.
- The compiler is Python 3.10+ standard library only.

---

## Drawing-to-structure benchmark (`vericad_bench`)

The [updated comparison](results/layout_comparison.md) adds two header-aware readers and scores repeated balloon IDs. The original CPU benchmark is synthetic with a deterministic verifier (`>=200` sheets, 4 train layout families + 2 unseen test layout families, deterministic PDF and Tesseract OCR baselines). See [`bench/drawing_structure/README.md`](bench/drawing_structure/README.md) and [`results/drawing_structure_summary.md`](results/drawing_structure_summary.md) for the full 240-sheet table (`seed=20261225`, CPU-only).

```bash
pip install -e ".[bench]"
make bench-smoke   # 20-sheet CI subset (12 train + 8 unseen-layout test)
make bench         # full 240-sheet CPU benchmark
```

---

## Deterministic GD&T & Delta-FAI checks (`vericad_checks`)

Pure-Python (stdlib-only, `mypy --strict`) reference checks published directly in [`src/vericad_checks/`](src/vericad_checks/) with unit and Hypothesis property tests in [`tests/test_vericad_checks.py`](tests/test_vericad_checks.py):

- **`validate_fcf`** — ASME Y14.5-2018 Feature Control Frame syntax, positive tolerance, form-control datum rejection, and declared-datum validation (`human_verified = False`, `recommendation_only = True`).
- **`diff_characteristic_ledgers` / `build_partial_form3`** — AS9102-style Delta-FAI ledger diffing preserving unchanged balloon IDs and exporting partial Form 3 CSV scaffolds with `actual = None` and `as9102_complete = False`.

```bash
PYTHONPATH=src pytest -v tests/test_vericad_checks.py
```

---

## Contact

`lyftium` · FR / EN · Paris  
[contact@lyftium.com](mailto:contact@lyftium.com) · [Website](https://lyftium.github.io) · [GitHub](https://github.com/lyftium) · [Product walkthrough](https://lyftium.github.io/vericad.html)
