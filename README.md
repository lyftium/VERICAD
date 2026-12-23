<p align="center">
  <img src="docs/vericad-logo.svg" alt="VERICAD" width="380" height="80" />
</p>

# VERICAD

**Local drawing checks for aerospace and mechanical drawings.**  
Runs on premise. The engineer keeps the final sign-off.

[![CI](https://github.com/lyftium/VERICAD/actions/workflows/ci.yml/badge.svg)](https://github.com/lyftium/VERICAD/actions/workflows/ci.yml)

VERICAD runs drawing checks on aerospace and mechanical drawings, locally, on premise. Quality, methods, and design teams load a 2D sheet and optional 3D CAD on their own machines. The workbench flags title-block, BOM, GD&T, hole-callout, and note issues with sheet evidence, and the checker decides what is accepted.

Drawings stay inside the plant network. Nothing in the review loop needs a public cloud model or a shared tenant.

[Product walkthrough](https://lyftium.github.io/vericad.html) · [Architecture](docs/CAD_AI_ARCHITECTURE.md) · [Portfolio](https://lyftium.github.io)

---

## Why teams use it

Aerospace and mechanical sheets are dense: balloons, bills of material, datums, threads, welds, and title blocks sit on the same page. A generic vision model can miss a decimal, mix sheets, or invent a reading that is not on the drawing.

VERICAD is built for that review:

- **On-prem by default.** Pre-check, annotation, checklist, 2D/3D comparison, and export run on a local server.
- **Evidence on the sheet.** Each finding points at a zone and a crop. If the sheet does not support a reading, the workbench can abstain with `Insufficient proof`.
- **Checker in the loop.** Reviewers mark `Right zone` / `Wrong zone`, add remarks, and sign off. The tool never ticks them for you.
- **Aerospace and mechanical modes.** The same workstation covers both drawing families.
- **French and English.** The review UI switches language without leaving the local session.

---

## The review loop

### 1. Drawing pre-check

Drop a PDF, DXF, or raster sheet. Optional 3D inputs include STEP, `.3dxml`, and CAD assembly files. The page reports whether the local detector, CAD import, and rulebook are ready before the run starts.

![VERICAD drawing pre-check on a local workstation](docs/screenshots/01-workspace-upload.png)

### 2. Findings on the drawing

Split-pane review links each finding to sheet coordinates and a cropped proof. Checkers confirm whether the reading sits in the right zone.

![VERICAD annotated drawing with evidence inspector](docs/screenshots/02-annotated-drawing.png)

### 3. Checklist speed-review

Keyboard-first triage: move with `J` / `K`, verify and advance with `V`, mark zone verdicts with `G` / `B`, and attach a remark with `R`. Notes, missing dimensions, and multi-sheet search stay in the same view.

![VERICAD checklist review with zone verdicts](docs/screenshots/03-checklist-review.png)

### 4. 2D and 3D comparison

Cross-check the 2D BOM, envelope, and datums against the 3D model. The studio shows B-Rep shading, section views, and face/edge topology so a mismatch is visible before release.

![VERICAD 2D and 3D comparison studio](docs/screenshots/04-engineering-3d-suite.png)

### 5. Export and training packs

Export the review dossier, first-article draft, and marked PDF. The same session can compile checker feedback into local training packs, with optional SHA-256 redaction of part numbers and customer names.

![VERICAD export and training-pack compiler](docs/screenshots/05-export-active-learning.png)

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
  --input path/to/review-record.json \
  --out /tmp/vericad_pack \
  --val-ratio 0.2

vericad-compile \
  --input path/to/review-record.json \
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

## What this repository publishes

Compiler tests on this repository cover leak-free splits, hard-negative export, and SHA-256 anonymization. Workbench screenshots show the local review UI. Model weights, the full rule engine, and CAD connector source stay unpublished here. A checker still signs the drawing.

---

## Contact

`lyftium` · FR / EN · Paris  
[Portfolio](https://lyftium.github.io) · [GitHub](https://github.com/lyftium) · [Product walkthrough](https://lyftium.github.io/vericad.html)
