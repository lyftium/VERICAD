# VERICAD — AI architecture for 2D engineering drawings and 3D CAD

This note explains the design of **VERICAD** for computer vision, applied ML, and CAD/PLM teams. VERICAD runs drawing checks on aerospace and mechanical drawings, locally, on premise.

<p>
  <img src="vericad-logo.svg" alt="VERICAD" width="380" height="80" />
</p>

---

## 1. Why a generic vision model is not enough

Engineering drawings (`ASME Y14.5`, `ISO 128/1101`, first-article inspection) differ from natural scenes and ordinary business documents:

- **Tiny high-precision symbols at high DPI.** Datums, surface-finish marks, welding symbols, and balloon pointers disappear under standard vision-model resizing.
- **Cross-region and cross-sheet coupling.** A balloon on one sheet must match a BOM row, a machining note, and, when present, a 3D assembly instance.
- **No ungrounded confidence.** When OCR fails on a title block or chamfer note, inventing a compliant reading is worse than escalating `Insufficient proof`.

**Design consequence:** VERICAD separates **perception** (symbol detection, PDF/DXF vectors, classical OCR, STEP B-Rep) from **deterministic drawing checks**, and keeps an evidence threshold between assistive suggestions and engineer sign-off. The review loop stays on the local machine.

---

## 2. Multi-modal perception and 2D↔3D alignment

### A. 2D drawing perception

1. **Vector-first extraction (`PyMuPDF` + `ezdxf`).** Native CAD exports keep exact text spans, rotation, and DXF entities, which avoids OCR noise when vectors exist.
2. **Spatial symbol and zone detector.** Localizes drawing regions such as `title_block`, `revision_block`, `bom_table`, `balloon`, `dimension`, `gdt_fcf`, `note_block`, and `hole_callout` into normalized coordinates.
3. **Evidence grounding.** Each checklist control shows a bounding-box crop (`zone F4`, `top-left`, and similar) or declines with `location not read` / `Insufficient proof`.

### B. 3D CAD and PMI inspection

- **B-Rep and topology.** Local 3D inspection covers shaded views, sectioning, face/edge topology, volume, and surface area, alongside STEP geometry checks.
- **2D ↔ 3D cross-check.** Extracted BOM part numbers, overall envelope dimensions, and datums are compared with the 3D assembly to catch missing parts or PMI conflicts before release.
- **Offline CAD/PLM import.** When a live CAD or PLM session is unavailable, the workstation falls back to local JSON and STEP import.

### C. Agent-facing CAD tools

The product design exposes CAD, vision, and metrology primitives to engineering agents: multi-page PDF/DXF inspection, GD&T checks, BOM-to-balloon audit, revision comparison, 2D ballooning, and parametric STEP work. Those tool servers are part of the workbench design. They are not published as source in this repository.

---

## 3. Model posture

The intended posture is assistive:

- Symbol detection proposes locations. A checker confirms the zone.
- A vision-language model, when used, does not emit an autonomous compliance verdict.
- End-to-end document OCR that proved fragile on dense title blocks is replaced by vector parsing plus classical OCR.

---

## 4. Closed-loop active-learning compiler

Every engineer interaction can produce versioned training assets with **zero data leakage**:

1. **Spatial hard-negative mining.** `Good zone` keeps the box in YOLO labels. `Wrong zone` strips the box from positive labels and writes it to `hard_negatives.jsonl`.
2. **Leak-free SHA-256 grouping.** Split keys hash `(document_sha256 or drawing_number)` before train/validation assignment so multi-sheet drawings never split sheets across those sets.
3. **ChatML SFT export.** Multi-turn `messages` pairs carry `"human_verified": true|false` from title-block extractions, checker remarks, designer fixes, and DFM findings.
4. **Rule-gap roadmap.** Field precision, review latency, and ranked `Insufficient proof` / false-positive rules drive the next review sprint.

The compiler and sample compiled outputs are in [`examples/`](../examples/). Run `vericad-compile` as described in the [README](../README.md).
