# VERICAD — AI Engineer Architecture for 2D Engineering Drawings & 3D CAD

This technical note explains the AI engineering design decisions behind **VERICAD** for Computer Vision, Applied ML, and CAD/PLM engineering teams.

---

## 1. Why Pure VLMs Fail on Safety-Critical CAD Drawings

Engineering drawings (`ASME Y14.5`, `ISO 128/1101`, `AS9102 FAIR`) differ fundamentally from natural scenes or standard business documents:

- **Tiny high-precision symbols at high DPI:** Ø0.05 datums, surface-finish triangles, welding symbols, and 4 px balloon pointers disappear under standard 1024×1024 VLM patch resizing.
- **Cross-region & cross-sheet coupling:** A ballooned item `14` in Zone `F4` on Sheet 1 must reconcile against row `14` (`MS20500-428`) in a BOM table, a machining callout note, and a 3D `STEP AP242` / `CATProduct` instance.
- **Zero tolerance for ungrounded confidence:** When OCR fails on a scanned title block or chamfer note, fabricating a compliant reading is worse than escalating `Insufficient proof`.

**Design consequence:** VERICAD decouples **perception** (`YOLO v27`, `PyMuPDF` vector paths, classical OCR, `STEP AP242` B-Rep) from **deterministic compliance reasoning** (600+ codified rules) and keeps an explicit **fail-closed honesty gate** between assistive suggestions and engineer sign-off.

---

## 2. Multi-Modal Perception & 2D↔3D CAD Alignment

### A. 2D Drawing Perception Pipeline
1. **Vector-First Extraction (`PyMuPDF` + `ezdxf`):** Extracts exact PDF text spans, rotation matrices, and DXF entities directly when native CAD vectors exist, eliminating OCR noise on digital exports.
2. **Spatial Symbol & Zone Detector (`Ultralytics YOLO v27`, `KEEP_V27`):** Localizes 8 normalized engineering regions/primitives (`title_block`, `revision_block`, `bom_table`, `balloon`, `dimension`, `gdt_fcf`, `note_block`, `hole_callout`) into normalized `[cx, cy, w, h]` coordinates.
3. **Evidence Grounding:** Every checklist control renders an exact bounding-box crop in the UI (`zone F4`, `top-left`, etc.) or explicitly declines with `location not read` / `Insufficient proof`.

### B. 3D CAD & MBD/PMI Inspection (`STEP AP242`, `CATIA V5/V6`, `SolidCraft MCP`)
- **B-Rep & Topology Metrics:** Uses the Rust-backed `SolidCraft CAD MCP` (`720×380` GPU shaded orthogonal/isometric/section rendering + face/edge topology + exact volume & surface area) alongside CadQuery STEP geometry inspection.
- **2D ↔ 3D Cross-Check:** Compares 2D extracted BOM part numbers, overall envelope dimensions, and datums against 3D `STEP AP242` / `CATProduct` instances to catch missing parts or PMI conflicts before release.
- **Fail-Closed PLM Connectors:** ENOVIA `SmarTeam` & `CATIA V5` auto-linkers degrade safely to local JSON/STEP import when offline (`NOT_CONFIGURED`) without mocking external approvals.

### C. 82-Tool Canonical MCP Platform
VERICAD exposes CAD, Vision, and Metrology primitives to autonomous coding and engineering agents via three canonical Model Context Protocol servers:
- `vision_cad_mcp` (**67 tools**): multi-page PDF/DXF inspection, ASME Y14.5 FCF validation, BOM↔balloon audit, DrawingIR patches, semantic revision diffing (`Delta-FAI`), dataset export.
- `autocad_mcp` (**9 tools**): 2D DXF synthesis, automated ballooning, revision clouds, FAI draft generation.
- `cadquery_mcp` (**6 tools**): parametric 3D `.STEP` / `.STL` generation, Boolean ops, assemblies, mass properties.

---

## 3. Fail-Closed Model Evaluation & Release Discipline

Instead of reporting unverified accuracy numbers, VERICAD separates **platform/rules readiness** (`Production`) from **ML model weights release** (`BLOCKED`):

| Track | Measured Baseline | Failure Mode Caught | Production Posture |
|---|---|---|---|
| **YOLO Detector (`yolo_v27`)** | Train peak `mAP@50 ≈ 0.686`; headline real-PDF (`n=14`) `≈ 0.80` | Synthetic `CADSy` training mix boosted Dim-silver without improving real FCF detection → blocked promotion (`KEEP_V27`) | Assistive localization only; UI requires checker zone confirmation |
| **Multimodal VLM (`llava_v6` LoRA `r=64`)** | Aggregate `F1 = 0.5827` (`n=181` eval images) | Below `0.70` release floor | `pilot` only; never emits autonomous compliance verdicts |
| **Donut (`R-ARX-4`)** | Stopped (`donut_go = false`) | Sequence fragility on dense tabular title blocks | Replaced by `PyMuPDF` vector rules + classical OCR |

---

## 4. Closed-Loop Active-Learning Compiler Contract

Every engineer interaction in VERICAD produces versioned training assets with **zero data leakage**:

1. **Spatial Hard-Negative Mining (`zoneConfirm`):**
   - `✓ Good zone` → `TP` box preserved in `labels/{train,val}/*.txt`
   - `✕ Wrong zone` → `FP` box stripped from positive YOLO labels and routed to `hard_negatives.jsonl` (`rule_id`, `class_id`, `xywh_center`, `observed_text`)
2. **Leak-Free SHA-256 Grouping:** Split keys hash `(document_sha256 or drawing_number)` before `train`/`val` assignment so multi-sheet drawings never split sheets across train and validation sets.
3. **ChatML VLM / LLM SFT Export:** Generates multi-turn `messages` pairs (`system` / `user` / `assistant`) annotated with `"human_verified": true|false` from title-block extractions, checker remarks, designer fixes, and DFM findings.
4. **Automated Prioritization (`rule_gap_roadmap.md`):** Computes empirical field precision `TP / (TP + FP)`, median review latency, and ranked lists of top `Insufficient proof` rules & `FP` rules to drive the next sprint.

Inspect real compiler outputs generated from the public `NASA GSFC-X-673` assembly drawing in [`examples/`](../examples/).
