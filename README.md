# VERICAD — AI Engineer & Computer Vision Workbench for CAD Drawings & 3D Assemblies

**Neuro-symbolic CAD AI system combining `Ultralytics YOLO` symbol detection, `PyMuPDF` vector geometry, `STEP AP242` / `SolidCraft` 3D B-Rep inspection, deterministic `ASME Y14.5 / AS9102` rules, and a closed-loop YOLO + ChatML SFT active-learning compiler.**

> **Built for Applied AI Engineer (CAD / Computer Vision / Industrial ML) & Data Scientist roles** by **`lyftium`** (Paris · FR / EN · Liora × Mines Paris – PSL).
> [Portfolio](https://lyftium.github.io) · [GitHub Profile](https://github.com/lyftium) · [Kaggle GPU Notebooks](https://www.kaggle.com/lyftium)

[![CI](https://github.com/lyftium/VERICAD/actions/workflows/ci.yml/badge.svg)](https://github.com/lyftium/VERICAD/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Computer Vision](https://img.shields.io/badge/Vision-YOLO%20v27%20%7C%20PyMuPDF%20%7C%20OCR-0F766E)](docs/CAD_AI_ARCHITECTURE.md)
[![3D CAD & MBD](https://img.shields.io/badge/3D%20CAD-STEP%20AP242%20%7C%20SolidCraft%20MCP-059669)](docs/screenshots/04-engineering-3d-suite.png)
[![Active Learning](https://img.shields.io/badge/Active%20Learning-YOLO%20%2B%20ChatML%20SFT-1D4ED8)](examples/)
[![Standards](https://img.shields.io/badge/Metrology-ASME%20Y14.5%20%7C%20AS9102%20FAIR-1E293B)](docs/screenshots/05-export-active-learning.png)
[![License: MIT](https://img.shields.io/badge/License-MIT-F59E0B.svg)](LICENSE)

---

## Why This Project Matters for CAD AI

Safety-critical aerospace and mechanical drawings (`BOMs`, `GD&T datums`, `hole callouts`, `welds`, `title blocks`) break naive "PDF-to-LLM" wrappers: pure VLMs hallucinate decimal tolerances, confuse multi-sheet views, and cannot localize sub-millimeter symbols reliably.

**VERICAD bridges perception, CAD geometry, and deterministic engineering metrology:**
1. **Multi-Modal Perception:** `YOLO v27` symbol/region detection + vector `PyMuPDF` / `DXF` geometry + classical OCR + 3D `STEP AP242` & Rust `SolidCraft` B-Rep rendering.
2. **Deterministic Verification:** 600+ codified `ASME Y14.5`, `ISO`, `DFM`, and `BOM↔Balloon` rules with strict evidence grounding (`Finding · Fix · Basis` + explicit `Insufficient proof` escalation).
3. **Closed-Loop Active Learning:** Every engineer click (`✓ Good zone` / `✕ Wrong zone`, keyboard speed-review `J`/`K`/`V`/`G`/`B`/`R`, inline remarks) compiles into **leak-free SHA-256-grouped YOLO + ChatML SFT training packs**, `hard_negatives.jsonl`, and an automated `rule_gap_roadmap.md`.

> **IP & Confidentiality Note:** The production aerospace codebase (`LYFTIUM-INC/GOLLAMC`) stays **private** to protect proprietary industrial rulebooks and partner drawings. This repository documents the architecture, measured fail-closed ML benchmarks, real compiled dataset artifacts, and verified UI captured exclusively on public **NASA** and **NIST STEP AP242** fixtures.

---

## Live Product Tour (Public NASA & NIST Benchmarks)

### 1. Multi-Modal CAD Ingestion & Workstation Readiness (`Step 1 — Drawing Pre-Check`)
Ingests 2D `.pdf` / `.dxf` / raster drawings alongside optional `.step` / `.catpart` / `.catproduct` / ENOVIA SmarTeam exports, verifying local `YOLO`, `SolidCraft MCP`, `C+ Rulebooks`, and `DFM` capability status up front.

![VERICAD Step 1 Drawing Pre-Check](docs/screenshots/01-workspace-upload.png)

### 2. Evidence-Grounded Detections & Spatial Zone Audit (`Step 2 — Annotations`)
Links every finding to sheet coordinates (`sheet 1 · zone F4`) and a cropped drawing proof (e.g. `MS20500-428 NUT, 1/4-2B UNF-3B CRES` on the public `NASA GSFC-X-673` assembly), letting checkers tag spatial precision inline (`Right zone` / `Wrong zone`).

![VERICAD Step 2 Annotated Drawing & Evidence Inspector](docs/screenshots/02-annotated-drawing.png)

### 3. Ergonomic Checklist Speed-Review (`Step 3 — Checks`)
Keyboard-first triage across 600+ controls (`J`/`K` navigation, `V` verify & next, `G`/`B` good/bad zone verdict, `R` checker remark) feeds verified labels directly into the fine-tuning flywheel.

![VERICAD Step 3 Checklist Speed-Review & Zone Verdicts](docs/screenshots/03-checklist-review.png)

### 4. 2D ↔ 3D Comparison & SolidCraft B-Rep Studio (`Step 3 — 3D CAD & PMI`)
Cross-checks 2D BOMs/envelopes/datums against 3D `STEP AP242` / `CATIA V5` assemblies with live Rust GPU B-Rep rendering, sectioning, face/edge topology, and volumetric checks (`nist_ctc_02_asme1_ap242-e2.stp`).

![VERICAD 2D-3D Comparison and SolidCraft B-Rep Studio](docs/screenshots/04-engineering-3d-suite.png)

### 5. AS9102 FAIR & Closed-Loop Training Compiler (`Step 5 — Export`)
Exports inspection deliverables (`Excel`, `FAI JSON`, vector ballooned `PDF`) alongside one-click `Model Training Data (AI)` packs (`vericad_*_dataset.jsonl`, local corpus sync, leak-free `YOLO + SFT` compilation, and `SHA-256` P/N & customer anonymization).

![VERICAD Step 5 AS9102 FAIR & AI Dataset Export](docs/screenshots/05-export-active-learning.png)

---

## Architecture & Real Public Outputs (`examples/`)

Full CAD AI technical deep dive: **[`docs/CAD_AI_ARCHITECTURE.md`](docs/CAD_AI_ARCHITECTURE.md)**

```mermaid
flowchart LR
    A["2D Drawings (.PDF / .DXF / .PNG)<br/>+ 3D CAD (.STEP AP242 / .CATPart)"] --> B["Perception Layer<br/>YOLO v27 + PyMuPDF + OCR + B-Rep"]
    B --> C["Deterministic Rule Engine<br/>600+ ASME Y14.5 / ISO / BOM / DFM Checks"]
    C --> D["VERICAD Web Studio (Localhost)<br/>Crop Inspector · TP/FP Zone Verdicts · 2D/3D"]
    D --> E["Metrology & PLM Outputs<br/>AS9102 FAIR (XLSX / JSON / Ballooned PDF)"]
    D --> F["Active-Learning Compiler<br/>SHA-256 Group Split (No Sheet Leakage)"]
    F --> G["Ultralytics YOLO Pack<br/>+ ChatML SFT + Hard Negatives + Rule-Gap Roadmap"]
```

Inspect real outputs generated directly by VERICAD's compiler from the public **`NASA GSFC-X-673`** drawing (`97` YOLO boxes, `14` BOM lines, `2` ChatML SFT pairs, `1` TP verified check, `49` rule gaps):

| Artifact | Description | Link |
|---|---|---|
| **Architecture Note** | Neuro-symbolic CAD perception, B-Rep/PMI alignment, MCP & eval discipline | [`docs/CAD_AI_ARCHITECTURE.md`](docs/CAD_AI_ARCHITECTURE.md) |
| **Active-Learning JSON** | Complete structured record (`title_block`, `bom_ground_truth`, `yolo_detections`, telemetry) | [`examples/nasa_gsfc_active_learning_sample.json`](examples/nasa_gsfc_active_learning_sample.json) |
| **YOLO Dataset Config** | Compiled 8-class Ultralytics taxonomy (`title_block` .. `hole_callout`) | [`examples/compiled_yolo_data.yaml`](examples/compiled_yolo_data.yaml) |
| **ChatML SFT Pairs** | Compiled `system` / `user` / `assistant` JSONL with `human_verified` provenance | [`examples/compiled_sft_chatml_sample.jsonl`](examples/compiled_sft_chatml_sample.jsonl) |
| **Rule-Gap Roadmap** | Compiler-generated accuracy & automation priority report | [`examples/sample_rule_gap_roadmap.md`](examples/sample_rule_gap_roadmap.md) |
| **Open-Source Compiler** | Leak-free SHA-256 YOLO + ChatML SFT compiler & CLI (`vericad-compile`) | [`src/vericad_active_learning/`](src/vericad_active_learning/) |

### Run the Open-Source Active-Learning Compiler

```bash
git clone https://github.com/lyftium/VERICAD.git
cd VERICAD
pip install -e .

# Compile the public NASA GSFC-X-673 review record into YOLO + ChatML SFT splits + roadmap
vericad-compile \
  --input examples/nasa_gsfc_active_learning_sample.json \
  --out /tmp/vericad_pack \
  --val-ratio 0.2

# Optional SHA-256 redaction (anonymizes P/Ns & omits raw PNG sheets)
vericad-compile \
  --input examples/nasa_gsfc_active_learning_sample.json \
  --out /tmp/vericad_pack_anon \
  --anonymize
```

Key guarantees tested in [GitHub Actions CI](.github/workflows/ci.yml) (`tests/test_compiler.py`):
- Multi-sheet drawings sharing `document_sha256` never leak across `train` / `val` splits.
- Checker `✕ Wrong zone` (`FP`) rejections are stripped from positive YOLO `.txt` labels and exported into `hard_negatives.jsonl`.
- Pure Python 3.10+ standard library — zero heavyweight runtime dependencies required to run the compiler.

---

## Measured Model Readiness (Fail-Closed Governance)

| Component | Evaluated Setup | Measured Baseline | Release Governance |
|---|---|---|---|
| **Object & Symbol Detector** | `Ultralytics YOLO` (`yolo_v27`, incumbent `KEEP_V27`) | Train peak `mAP@50 ≈ 0.686`; frozen real-PDF cohort (`n=14`) `≈ 0.80`; synthetic `CADSy` mix blocked from promotion | `0.82` locked-contract target (`FAIL_CLOSED` — assistive localization only) |
| **Multimodal VLM** | `LLaVA v6` LoRA (`rank=64`) | Post-train eval (`n=181` images): aggregate `F1 = 0.5827` | Target `>= 0.70` (`pilot` status — never decides compliance) |
| **End-to-End OCR VLM** | `Donut` (`R-ARX-4`) | Terminated (`STOP`, `donut_go = false`) | Replaced by `PyMuPDF` vector parsing + classical OCR |
| **Workbench + Rules + MCP** | 600+ checks · 82 MCP tools · `SolidCraft` 3D B-Rep | Verified E2E on NASA / NIST AP242 / industrial test suites | **Production** — engineer retains final sign-off |

---

## Tech Stack

- **Computer Vision & ML:** Python 3.10+, PyTorch, Ultralytics YOLO, LLaVA (`LoRA` / `ChatML SFT`), OpenCV, PyMuPDF (`fitz`), Classical OCR
- **CAD / Geometry / Metrology:** `STEP AP242`, `CadQuery`, `ezdxf`, `SolidCraft MCP` (Rust B-Rep GPU engine), `CATIA V5/V6` & `SmarTeam` connectors, `AS9102 FAIR` (`openpyxl`)
- **Platform & Serving:** Model Context Protocol (`82` tools across `vision_cad_mcp`, `cadquery_mcp`, `autocad_mcp`), Local Python HTTP server, Vanilla ES6+ / HTML5 Canvas Workbench

---

## Contact

**`lyftium`** · Applied AI Engineer · Computer Vision · Data Scientist (CAD & Manufacturing)  
Paris, France · FR / EN · Open to CDI / Freelance roles  
[Portfolio](https://lyftium.github.io) · [GitHub](https://github.com/lyftium) · [Kaggle](https://www.kaggle.com/lyftium)
