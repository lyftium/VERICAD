# VERICAD

**Author:** `lyftium` (FR / EN · Liora × Mines Paris – PSL)  
**Links:** [GitHub Profile](https://github.com/lyftium) · [Portfolio](https://lyftium.github.io) · [Case Study](https://lyftium.github.io/vericad.html) · [Kaggle](https://www.kaggle.com/lyftium)

[![CI](https://github.com/lyftium/VERICAD/actions/workflows/ci.yml/badge.svg)](https://github.com/lyftium/VERICAD/actions/workflows/ci.yml)

VERICAD is a neuro-symbolic 2D engineering drawing and 3D CAD verification workbench combining `Ultralytics YOLO` symbol detection, `PyMuPDF` vector geometry, `STEP AP242` / `.3dxml` / `SolidCraft` 3D B-Rep inspection, live `CATIA V5 R21` & `ENOVIA SmarTeam` BOM reconciliation, 600+ deterministic `ASME Y14.5 / AS9102 Rev C` rules, and a leak-free `YOLO + ChatML SFT` active-learning compiler (`vericad-compile`).

---

## 1. Problem & design

Safety-critical aerospace and mechanical drawings (`BOMs`, `GD&T datums`, `hole callouts`, `welds`, `title blocks`, `STA/WL/BL` envelopes) break naive PDF-to-VLM wrappers: pure VLMs hallucinate decimal tolerances, confuse multi-sheet views, and fail to localize sub-millimeter symbols reliably.

VERICAD decouples perception from deterministic engineering metrology across three layers:
1. **Classical + deep computer vision & inspection UI:** `OpenCV` and vector `PyMuPDF` / `DXF` geometry fused with learned detection (`YOLO v27`), classical OCR, and a custom visual inspection/curation UI for spatial `TP/FP` auditing and dataset QA.
2. **Internal engineering tooling & PLM/CAD integration:** Live `CATIA V5 R21` COM inspection (active `.CATDrawing` auto-preview), `.3dxml` / `STEP AP242` / Rust `SolidCraft` B-Rep rendering, `ENOVIA SmarTeam` part-number-only BOM sync (flattening internal CATIA Components), `82` MCP tools, and zero-cloud local execution backed by 600+ `ASME Y14.5 / AS9102 Rev C` checks and `Insufficient proof` abstention.
3. **Automated reliability & MLOps loop:** CI contract gates, SmartBox Designer/Checker Accept/Reject & Redline PDF handoffs, and leak-free `document_sha256`-grouped `YOLO + ChatML SFT` dataset compilation with `hard_negatives.jsonl` and `rule_gap_roadmap.md`.

*Fixtures & scope:* This repository publishes the architecture note, measured ML baselines, real compiled dataset artifacts, the pure-Python `vericad-compile` package, screenshots captured on public **NASA** and **NIST STEP AP242** fixtures, and the unmodified source files in [`examples/public_cad/`](examples/public_cad/).

---

## 2. Interface & public fixtures (NASA & NIST)

### 1. Multi-Modal CAD Ingestion & Workstation Readiness (`Step 1 — Drawing Pre-Check`)
Ingests 2D `.pdf` / `.dxf` / raster drawings alongside optional `.step` / `.3dxml` / `.catpart` / `.catproduct` / ENOVIA SmarTeam exports (plus live `CATIA V5 R21` auto-preview), verifying local `YOLO`, `SolidCraft MCP`, `C+ Rulebooks`, and `DFM` capability status up front.

![VERICAD Step 1 Drawing Pre-Check](docs/screenshots/01-workspace-upload.png)

### 2. Evidence-Grounded Detections & Spatial Zone Audit (`Step 2 — Annotations`)
Split-pane review links every finding to sheet coordinates (`sheet 1 · zone F4`) and a cropped drawing proof (e.g. `MS20500-428 NUT, 1/4-28 UNF-3B CRES` on the public `NASA GSFC-X-673` assembly), letting checkers tag spatial precision inline (`Right zone` / `Wrong zone`).

![VERICAD Step 2 Annotated Drawing & Evidence Inspector](docs/screenshots/02-annotated-drawing.png)

### 3. Ergonomic Checklist Speed-Review & Quality Audit (`Step 3 — Checks`)
Keyboard-first triage across 600+ controls (`J`/`K` navigation, `V` verify & next, `G`/`B` good/bad zone verdict, `R` checker remark) alongside `B14-NL-MM` notes cross-checking, typo & missing-dimension audit, and multi-sheet `Drawing Set Search`.

![VERICAD Step 3 Checklist Speed-Review & Zone Verdicts](docs/screenshots/03-checklist-review.png)

### 4. 2D ↔ 3D Comparison & SolidCraft B-Rep Studio (`Step 3 — 3D CAD & PMI`)
Cross-checks 2D BOMs/envelopes/datums against 3D `STEP AP242` / `.3dxml` / `CATIA V5` assemblies with live Rust GPU B-Rep rendering, sectioning, face/edge topology, part-number-only SmarTeam reconciliation, and volumetric checks (`nist_ctc_02_asme1_ap242-e2.stp`).

![VERICAD 2D-3D Comparison and SolidCraft B-Rep Studio](docs/screenshots/04-engineering-3d-suite.png)

### 5. AS9102 Rev C FAIR, 3D Skeletons & Training Compiler (`Step 5 — Export`)
Exports inspection deliverables (`AS9102 Rev C Forms 1–3 .xlsx`, `Delta FAIR`, vector ballooned `PDF`, and `.CATScript` / `SolidCraft` 3D skeletons) alongside one-click `Model Training Data (AI)` packs (`vericad_*_dataset.jsonl`, local corpus sync, leak-free `YOLO + SFT` compilation, and `SHA-256` P/N & customer anonymization).

![VERICAD Step 5 AS9102 FAIR & AI Dataset Export](docs/screenshots/05-export-active-learning.png)

---

## Architecture & Real Public Outputs (`examples/`)

Full CAD AI technical deep dive: **[`docs/CAD_AI_ARCHITECTURE.md`](docs/CAD_AI_ARCHITECTURE.md)**

```mermaid
flowchart LR
    A["2D Drawings (.PDF / .DXF / .PNG)<br/>+ 3D CAD (.STEP / .3DXML / .CATPart / SmarTeam)"] --> B["Perception Layer<br/>YOLO v27 + PyMuPDF + OCR + B-Rep + CATIA COM"]
    B --> C["Deterministic Rule Engine<br/>600+ ASME Y14.5 / ISO / B14-NL-MM / DFM Checks"]
    C --> D["VERICAD Web Studio (Localhost, FR / EN)<br/>Split-Pane Inspector · TP/FP · SmartBox · 2D/3D"]
    D --> E["Metrology & PLM Outputs<br/>AS9102 Rev C (Forms 1–3, Delta FAIR, Redline PDF) + Skeletons"]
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

## Measured Model Readiness

| Component | Evaluated Setup | Measured Baseline | Release Governance |
|---|---|---|---|
| **Object & Symbol Detector** | `Ultralytics YOLO` (`yolo_v27`) | Train peak `mAP@50 ≈ 0.686`; frozen real-PDF cohort (`n=14`) `≈ 0.80`; synthetic `CADSy` mix blocked from promotion | `0.82` locked-contract target (assistive localization only) |
| **Multimodal VLM** | `LLaVA v6` LoRA (`rank=64`) | Post-train eval (`n=181` images): aggregate `F1 = 0.5827` | Target `>= 0.70` (`pilot` status — never decides compliance) |
| **End-to-End OCR VLM** | `Donut` (`R-ARX-4`) | Terminated (`STOP`, `donut_go = false`) | Replaced by `PyMuPDF` vector parsing + classical OCR |
| **Workbench + Rules + MCP** | 600+ checks · 82 MCP tools · `CATIA R21` / `SmarTeam` / `SolidCraft` | Verified E2E on NASA / NIST AP242 / industrial test suites | **Production** — engineer retains final sign-off |
| **NASA sheet agent loop** | `Qwen2-VL-2B-Instruct` Q4_K_M, CPU, page 92 of `NASA_GSFC-X-673-64-1F.pdf` | `n=1`, pass `0/1`. Turn-1 box `[454, 234, 545, 319]` failed the frozen `[0, 1]` parser, so part-number turn 2 never ran | Not a YOLO / LLaVA score, not a NIST STEP score, not a production CAD-agent score. Raw result: [`results/nasa-p092-qwen2vl-2b-q4.json`](results/nasa-p092-qwen2vl-2b-q4.json) |
| **NASA sheet agent loop rerun** | Same Qwen2-VL-2B Q4_K_M path, CPU, page 92. New frozen rule in `bench/PASS_RULE_RERUN.md`. Prompt asked for normalized `[0, 1]` boxes. Parser unchanged. | `n=1`, pass `0/1`. Turn 1 copied the prompt example `{"bbox":[0.10,0.20,0.40,0.55]}`. The parser accepted that box. Turn 2 returned item numbers `1`–`14`, not the 14 gold part numbers | Not a YOLO / LLaVA score, not a NIST STEP score, not a production CAD-agent score. Does not rewrite the first `0/1`. Raw result: [`results/nasa-p092-qwen2vl-2b-q4-rerun.json`](results/nasa-p092-qwen2vl-2b-q4-rerun.json) |

The NASA sheet loop sees the page image only. Gold part numbers stay in the scorer. The agent did not call a checker that returns the answer. Only page 92 of the NASA PDF has a filled list of material with extractable part numbers. The NIST STEP file is published and not scored: this repository has no STEP verifier.

---

## Tech Stack

- **Computer Vision & ML:** Python 3.10+, PyTorch, Ultralytics YOLO, LLaVA (`LoRA` / `ChatML SFT`), OpenCV, PyMuPDF (`fitz`), Classical OCR
- **CAD / Geometry / Metrology:** `STEP AP242`, `.3dxml`, `CadQuery`, `ezdxf`, `SolidCraft MCP` (Rust B-Rep GPU engine), `CATIA V5 R21` COM (`.CATScript` skeletons) & `ENOVIA SmarTeam`, `AS9102 Rev C` (`openpyxl`, Delta FAIR, ballooned PDF)
- **Platform & Serving:** Model Context Protocol (`82` tools across `vision_cad_mcp`, `cadquery_mcp`, `autocad_mcp`), SmartBox Designer/Checker workflow, Local Python HTTP server, Bilingual **FR / EN** Vanilla ES6+ / HTML5 Canvas Workbench

---

## Links

`lyftium` · FR / EN  
[Portfolio](https://lyftium.github.io) · [GitHub](https://github.com/lyftium) · [Kaggle](https://www.kaggle.com/lyftium)
