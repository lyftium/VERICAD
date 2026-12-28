# Two-Stage Drawing Extraction Benchmark (Tesla T4, Synthetic Only)

Controlled, zero-leakage Kaggle **Tesla T4** evaluation of a two-stage engineering drawing extraction pipeline:

- **Stage 1 (Rotated Localization):** `yolo11n-obb.pt` (YOLOv11-OBB) on 360 synthetic rotated drawing sheets (`0°`, `90°`, `±45°`; classes: `gdt_fcf`, `dimension`, `ref_bubble`).
  - Raw receipt: [`results/yolo11_obb_synthetic_t4.json`](../results/yolo11_obb_synthetic_t4.json)
- **Stage 2 (Degraded Crop Reading):** `tesseract-ocr (default eng)` baseline vs. fine-tuned `microsoft/trocr-base-printed` (6 epochs, `112.25 s` on Tesla T4) on 90 held-out low-DPI blurred synthetic crops.
  - Raw receipt: [`results/stage2_crop_vlm_vs_tesseract_t4.json`](../results/stage2_crop_vlm_vs_tesseract_t4.json)

> **Scope & Domain-Transfer Limit (`synthetic_only: true`):** Both runs use programmatically generated synthetic sheets and degraded crops with SHA-256 split-leakage verification (`zero_leakage: true`). These numbers **do not** measure performance on real scanned A0 aerospace drawings, overlapping leader lines, handwritten markups, or non-standard title blocks.

---

## Stage 1 — Rotated Detection (`YOLOv11n-OBB`, Tesla T4)

| Parameter / Metric | Measured Value |
|---|---|
| Hardware | `Tesla T4` (`device: "0"`) |
| Split (`zero_leakage: true`) | `252` train / `54` val / `54` test |
| Manifest SHA-256 | `6f2e5befbebefa540fac7b6b7ad0b7e2ec33f811b9cb911e788e8d5da5ad106f` |
| Training | `20` epochs, `imgsz=640` |
| `mAP@50` | **`1.0`** |
| `mAP@50-95` | **`0.9501`** |
| Precision / Recall | **`0.9996`** / **`1.0`** |
| Single-image latency | **`12.68 ms`** |

---

## Stage 2 — Degraded Crop Reading (`Tesseract` vs. Fine-Tuned `TrOCR`, Tesla T4)

Dataset split: `360` train / `60` val / `90` test (`zero_leakage: true`, manifest SHA-256: `db6039ebdd0b30738089bcd8f6c8d19523891a3a4f2c887cfd412b43567903d1`).

| Metric (`n = 90` held-out crops) | `tesseract-ocr (default eng)` | Fine-tuned `microsoft/trocr-base-printed` |
|---|---:|---:|
| Overall Exact Match | `0.2000` (20.0%) | **`0.8333` (83.3%)** |
| Overall CER (lower is better) | `0.2676` | **`0.0823`** |
| `±` Symbol Recall | `0.0000` (0.0%) | **`1.0000` (100.0%)** |
| Leading-`.` Decimal Recall | `0.1538` (15.4%) | **`1.0000` (100.0%)** |
| Bubble `B→E` Confusion Rate | `0.0000` | `0.0000` |
| `dim_pm_dot` (`n = 30`) | `0.0000` EM · `0.1788` CER | **`0.9333` EM · `0.0230` CER** |
| `gdt_fcf` (`n = 30`) | `0.1000` EM · `0.2475` CER | **`0.5667` EM · `0.2238` CER** |
| `ref_bubble` (`n = 30`) | `0.5000` EM · `0.3766` CER | **`1.0000` EM · `0.0000` CER** |
| Median Latency / Crop | **`108.86 ms`** (CPU) | `200.23 ms` (T4 GPU `generate`) |

### Key Engineering Takeaway
- Default Tesseract dropped **100% of `±` symbols** and **84.6% of leading decimals** (e.g. `.750`), confirming why generic OCR fails on scanned tolerances.
- Fine-tuning a compact encoder-decoder (`microsoft/trocr-base-printed`) lifted overall exact match from **20.0% to 83.3%** and restored **100% recall** on `±` and leading decimals in under 2 minutes of T4 training (`112.25 s`).
- Pipe-delimited GD&T frames (`gdt_fcf`) remained the hardest class at **`56.7%` EM (`0.2238` CER)**, reinforcing why deterministic syntax/datum validation (`vericad_checks.gdt_fcf`) and human engineering review remain mandatory.
