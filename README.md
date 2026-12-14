# VERICAD — Neuro-Symbolic AI & Active-Learning Workbench for Engineering Drawings & 3D CAD

**Evidence-grounded computer vision, deterministic ASME Y14.5 / ISO rules, 2D↔3D STEP AP242 verification, and a closed-loop YOLO + VLM active-learning flywheel for aerospace and mechanical engineering.**

[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Computer Vision](https://img.shields.io/badge/Vision-Ultralytics%20YOLO%20%7C%20PyMuPDF%20%7C%20OCR-0F766E)](#2-data-science--ml-methodology)
[![Active Learning](https://img.shields.io/badge/Active%20Learning-YOLO%20%2B%20ChatML%20SFT-1D4ED8)](#active-learning--dataset-compiler)
[![ASME Y14.5 / AS9102](https://img.shields.io/badge/Standards-ASME%20Y14.5%20%7C%20AS9102%20FAIR-1E293B)](#engineering-capabilities)
[![MCP Platform](https://img.shields.io/badge/MCP-82%20Tools%20%7C%20SolidCraft%20CAD-059669)](#architecture)
[![License: MIT](https://img.shields.io/badge/License-MIT-F59E0B.svg)](LICENSE)

---

## Why VERICAD Exists

In aerospace and safety-critical manufacturing, engineering drawing checks (`title block`, `BOM↔balloon reconciliation`, `GD&T datums`, `hole tolerances`, `2D↔3D consistency`) are still reviewed manually across dense multi-sheet PDFs and 3D CAD models.

Naive "PDF-to-LLM" wrappers fail in production because they **hallucinate tolerances**, mix up views across sheets, and provide **zero localized visual proof** for the checker.

**VERICAD solves this with a neuro-symbolic, fail-closed architecture:**
1. **Perceive locally** with fine-tuned `YOLO` layout/symbol detection + vector `PyMuPDF` text/geometry extraction + classical OCR + `STEP AP242` B-Rep/PMI parsing.
2. **Reason deterministically** over **600+ codified ASME Y14.5, ISO, and manufacturing rules** — emitting localized `Finding · Fix · Basis` cards or explicitly flagging `Insufficient proof` / `Manual review` rather than guessing.
3. **Learn continuously** from every engineer click (`✓ Good zone` / `✕ Wrong zone`, keyboard speed-review remarks, and designer corrections) to compile **leak-free SHA-256-grouped YOLO + ChatML SFT datasets** and rank automation gaps.

> **Repository Confidentiality Notice:** The production core codebase ([`LYFTIUM-INC/GOLLAMC`](https://github.com/LYFTIUM-INC/GOLLAMC)) is kept **private** to protect proprietary industrial rulebooks and partner engineering assets. This public repository showcases the system architecture, Data Science methodology, measured fail-closed evaluation discipline, and verified live UI captured on public **NASA** and **NIST STEP AP242** benchmarks.

---

## Live Product Tour (Public NASA & NIST Benchmarks)

### 1. Local Workbench & Multi-Modal Ingestion (`Step 1 — Drawing Pre-Check`)
Upload 2D CAD sheets (`.pdf`, `.dxf`, `.png`, `.jpg`) alongside optional 3D `.step` / `.catpart` / `.catproduct` / ENOVIA SmarTeam PLM exports. Live workstation readiness checks confirm available local models (`YOLO`, `SolidCraft CAD MCP`, `C+ Rulebooks`, `DFM & Calcs`) before execution.

![VERICAD Step 1 Drawing Pre-Check](docs/screenshots/01-workspace-upload.png)

### 2. Evidence-Grounded Bounding Boxes & Crop Inspector (`Step 2 — Annotations`)
Every extracted finding links to exact coordinates (`sheet 1 · zone F4`) and a live raster crop on the sheet (e.g., `MS20500-428 NUT, 1/4-2B UNF-3B CRES` on the public NASA GSFC-X-673 assembly drawing). Checkers label spatial detection quality inline (`Right zone` / `Wrong zone`) to generate real-world **TP / FP hard negatives**.

![VERICAD Step 2 Annotated Drawing & Evidence Inspector](docs/screenshots/02-annotated-drawing.png)

### 3. Ergonomic Keyboard Speed-Review & Inline AI Feedback (`Step 3 — Checks`)
Reviewers filter across 600+ controls, verify bounding-box crops inline (`✓ Good zone` / `✕ Wrong zone`), capture observations (`Checker remark`), and rapid-navigate with keyboard shortcuts (`J`/`K` rows, `V` verify & next, `G`/`B` zone verdict, `R` remark) — turning routine QA into supervised training signal.

![VERICAD Step 3 Checklist Speed-Review & Zone Verdicts](docs/screenshots/03-checklist-review.png)

### 4. 2D ↔ 3D Comparison & SolidCraft B-Rep Studio (`Step 3 — 3D CAD & PMI`)
Cross-checks 2D extracted BOMs, envelopes, and datums against native 3D `STEP AP242` / `CATIA V5` assemblies, with GPU B-Rep topology & orthogonal/section rendering powered by the Rust-based SolidCraft MCP engine (`nist_ctc_02_asme1_ap242-e2.stp` shown below).

![VERICAD 2D-3D Comparison and SolidCraft B-Rep Studio](docs/screenshots/04-engineering-3d-suite.png)

### 5. AS9102 FAIR Metrology & Closed-Loop Training Export (`Step 5 — Export`)
Generates AS9102 First Article Inspection reports (`.xlsx`, `.json`, vector ballooned `.pdf`) alongside one-click **Active-Learning Dataset Export** (`vericad_*_dataset.jsonl`) and local corpus compilation into **YOLO + ChatML SFT** packs with optional **SHA-256 P/N & customer anonymization**.

![VERICAD Step 5 AS9102 FAIR & AI Dataset Export](docs/screenshots/05-export-active-learning.png)

---

## Architecture

```mermaid
flowchart LR
    A["2D Drawings (.PDF / .DXF / .PNG)<br/>+ 3D CAD (.STEP AP242 / .CATPart)"] --> B["Perception Layer<br/>YOLO v27 + PyMuPDF + OCR + B-Rep"]
    B --> C["Deterministic Rule Engine<br/>600+ ASME Y14.5 / ISO / BOM / DFM Checks"]
    C --> D["VERICAD Web Studio (Localhost)<br/>Crop Inspector · TP/FP Zone Verdicts · 2D/3D"]
    D --> E["Metrology & PLM Outputs<br/>AS9102 FAIR (XLSX / JSON / Ballooned PDF)"]
    D --> F["Active-Learning Compiler<br/>SHA-256 Group Split (No Sheet Leakage)"]
    F --> G["Ultralytics YOLO Pack<br/>+ ChatML SFT + Hard Negatives + Rule-Gap Roadmap"]
```

---

## Data Science & ML Methodology

A core focus of this project is **honest evaluation & fail-closed ML governance** rather than cherry-picked benchmark claims:

### Honest Two-Layer Readiness & Measured Baselines

| Component | Evaluated Configuration | Measured Result | Release Gate / Governance |
|---|---|---|---|
| **Object & Symbol Detector** | `Ultralytics YOLO` (`yolo_v27`, incumbent `KEEP_V27`) | Train peak `mAP@50 ≈ 0.686`; frozen real-PDF cohort (`n=14`) `mAP@50 ≈ 0.80`; synthetic CADSy mix did not beat incumbent | Target `0.82` on full locked holdout (`n=38` / Hub `n=59` stays `FAIL_CLOSED` — assistive only) |
| **Multimodal VLM Pilot** | `LLaVA v6` LoRA (`rank=64`) fine-tune | Post-train eval on `181` images: aggregate `F1 = 0.5827` | Target `>= 0.70` before promotion (`pilot` status; excluded from safety decisions) |
| **Document Parsing VLM** | `Donut` (`R-ARX-4` experiment) | Terminated (`STOP`, `donut_go = false`) | Replaced by deterministic `PyMuPDF` vector parsing + classical OCR for higher field precision |
| **Production Rule Engine + Workbench** | 600+ deterministic checks + `AS9102` + `2D↔3D` | Local-first E2E verified on aerospace & NASA/NIST suites | **Production** — never conflates model readiness with deterministic rule coverage |

### Key Applied ML Patterns Implemented
- **Strict Evidence Honesty (`Insufficient proof` over Hallucination):** Any rule lacking bounding-box OCR or vector corroboration explicitly surfaces missing proof rather than fabricating compliance.
- **Anti-Leakage Dataset Splitting:** Training packs group samples by `document_sha256` / `drawing_number` before `80/20` train/val hashing so sheets from the same multi-page drawing never leak across validation boundaries.
- **Hard-Negative Mining from Production UX:** Checker `✕ Wrong zone` clicks (`FP`) are stripped out of positive YOLO `.txt` labels and exported verbatim into `hard_negatives.jsonl` (`rule_id`, `class_id`, `xywh_center`, `observed_text`) for false-positive suppression.
- **Automated Rule-Gap Roadmap (`rule_gap_roadmap.md`):** Aggregates field precision `TP / (TP + FP)`, median review duration, `CAD` system distribution (`CATIA V5`, `AutoCAD`, etc.), top `Insufficient proof` rules, and top `FP` rules to guide each next model/rule iteration.

---

## Active Learning & Dataset Compiler

VERICAD ships a complete local feedback loop from reviewed drawings to fine-tuning-ready artifacts:

1. **Interactive Telemetry Capture:** Every reviewed sheet exports normalized YOLO labels (`.txt` across 8 engineering classes: `title_block`, `revision_block`, `bom_table`, `balloon`, `dimension`, `gdt_fcf`, `note_block`, `hole_callout`), ChatML instruction pairs from verified extractions + checker remarks + designer fixes, and session timing.
2. **Batch Historical Drawing Ingestion (`ingest_company_drawings.py`):** Processes folders of historical `.pdf` / `.dxf` / raster drawings cleanly offline via headless pre-check execution, saving per-sheet JSON records, PNGs, and YOLO labels.
3. **Training Pack Compiler (`compile_feedback_dataset.py`):** Outputs:
   - `yolo/data.yaml` + `yolo/images/{train,val}` + `yolo/labels/{train,val}`
   - `sft/{train,val}.jsonl` (`system`/`user`/`assistant` ChatML format with `human_verified` metadata flags)
   - `hard_negatives.jsonl` (`FP` detections separated for suppression tuning)
   - `rule_gap_roadmap.md` (ranked prioritization report)
4. **Privacy-Preserving Redaction (`--anonymize`):** Deterministic `SHA-256` hashing of drawing numbers, P/Ns, ATP numbers, and reviewer identities, while omitting raw sheet PNGs when strict confidentiality is required.

---

## Engineering Capabilities

- **BOM ↔ Balloon Reconciliation:** Multi-sheet part-number parsing, orphan balloon detection, quantity matching, and Make/Buy screening.
- **GD&T & Metrology:** ASME Y14.5 FCF datum/feature validation, tolerance stackups, CMM actuals CSV import (pass/fail/review flagging), and `Delta-FAI` revision diffing.
- **2D ↔ 3D & PLM Connectors:** `STEP AP242` PMI conflict screening, `SolidCraft` GPU B-Rep inspection, `CATIA V5/V6` tree mapping, and `ENOVIA SmarTeam` fail-closed connector stubs.
- **82-Tool MCP Platform:** Exposed via canonical Model Context Protocol servers (`vision_cad_mcp`, `cadquery_mcp`, `autocad_mcp`) for autonomous agent integration.

---

## Tech Stack

- **ML / Computer Vision:** Python 3.10+, PyTorch, Ultralytics YOLO, LLaVA (LoRA/SFT), PyMuPDF (`fitz`), OpenCV, Classical OCR
- **CAD / Geometry / Metrology:** CadQuery, STEP/AP242 PMI parsing, `ezdxf`, SolidCraft MCP (Rust B-Rep GPU engine), CATIA/SmarTeam connectors
- **Application & Tooling:** Local Python HTTP server (`127.0.0.1`), Vanilla ES6+ / Canvas / CSS Workbench (Bilingual FR/EN), `openpyxl`, Model Context Protocol (MCP)

---

## Contact

Built by **Pierre Hegelen** — Applied AI / Data Science & Engineering Automation.
Looking for **Data Scientist / Applied AI / ML Engineer** opportunities (Computer Vision, Multimodal LLMs, Active Learning, Industrial AI).

- GitHub: [@lyftium](https://github.com/lyftium) · Organization: [LYFTIUM-INC](https://github.com/LYFTIUM-INC)
