# Two-Stage Drawing Extraction Benchmark (Tesla T4, Synthetic Only)

Controlled, zero-leakage Kaggle **Tesla T4** evaluation of a two-stage engineering drawing extraction pipeline:

- **Stage 1 (Rotated Localization):** `yolo11n-obb.pt` (YOLOv11-OBB) on 360 synthetic rotated drawing sheets (`0°`, `90°`, `±45°`; classes: `gdt_fcf`, `dimension`, `ref_bubble`).
  - Raw receipt: [`results/yolo11_obb_synthetic_t4.json`](../results/yolo11_obb_synthetic_t4.json)
- **Stage 2 (Degraded Crop Reading & Constrained Decoding Ablation):** `tesseract-ocr (default eng)` vs. fine-tuned `microsoft/trocr-base-printed` (whole-crop and compartment cell-split + ASME Y14.5 CFG logit mask) on 90 held-out low-DPI blurred synthetic crops.
  - Raw receipt (v4, seeded): [`results/stage2_crop_vlm_vs_tesseract_t4.json`](../results/stage2_crop_vlm_vs_tesseract_t4.json)

> **Scope, Saturation & Domain-Transfer Limit (`synthetic_only: true`):** Both runs use programmatically generated synthetic sheets and degraded crops with SHA-256 split-leakage verification (`zero_leakage: true`). On the v4 seeded run, **both TrOCR arms saturate at 100.0% EM on this 5-template synthetic distribution** — proving why default Tesseract fails (`20.0%` EM, `0%` `±`, `15.4%` leading-`.`) and surfacing a real byte-level BPE logit-mask bug (below), **not** predicting accuracy on real scanned A0 aerospace drawings with overlapping leader lines, arbitrary fonts, or handwritten markups.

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

## Stage 2 — Degraded Crop Reading (Tesla T4, `manifest_sha256: db6039ebdd0b30738089bcd8f6c8d19523891a3a4f2c887cfd412b43567903d1`)

Dataset split: `360` train / `60` val / `90` test (`zero_leakage: true`, 30 crops per category).

### Verified v4 Seeded Comparison (`seed=42`, latest receipt)

| Metric (`n = 90` held-out crops) | `tesseract-ocr (default eng)` | Fine-tuned `trocr-base-printed` (whole-crop) | Fine-tuned `trocr-base-printed` (cell-split + ASME Y14.5 CFG) |
|---|---:|---:|---:|
| Overall Exact Match | `0.2000` (20.0%) | **`1.0000` (100.0%)** | **`1.0000` (100.0%)** |
| Overall CER (lower is better) | `0.2676` | **`0.0000`** | **`0.0000`** |
| `±` Symbol Recall | `0.0000` (0.0%) | **`1.0000` (100.0%)** | **`1.0000` (100.0%)** |
| Leading-`.` Decimal Recall | `0.1538` (15.4%) | **`1.0000` (100.0%)** | **`1.0000` (100.0%)** |
| Bubble `B→E` Confusion Rate | `0.0000` | `0.0000` | `0.0000` |
| `dim_pm_dot` (`n = 30`) | `0.0000` EM · `0.1788` CER | **`1.0000` EM · `0.0000` CER** | **`1.0000` EM · `0.0000` CER** |
| `gdt_fcf` (`n = 30`) | `0.1000` EM · `0.2475` CER | **`1.0000` EM · `0.0000` CER** | **`1.0000` EM · `0.0000` CER** |
| `ref_bubble` (`n = 30`) | `0.5000` EM · `0.3766` CER | **`1.0000` EM · `0.0000` CER** | **`1.0000` EM · `0.0000` CER** |
| Train time (6 epochs, T4) | — | `113.38 s` | `211.40 s` (`457` FCF cells, `100%` split rate) |
| Median Latency / Crop | **`114.25 ms`** (CPU) | `184.30 ms` (T4 GPU `generate`) | `203.85 ms` (T4 GPU `generate`) |

### Multi-Run Variance & Byte-Level BPE `Ø` Constrained-Decoding Finding (v2 → v3 → v4)

All three runs evaluated the exact same dataset manifest (`db6039ebdd0b30738089bcd8f6c8d19523891a3a4f2c887cfd412b43567903d1`):

| Run | Whole-crop `trocr-base-printed` EM (`gdt_fcf` EM) | Cell-split + ASME Y14.5 CFG EM (`gdt_fcf` EM / CER) | What Changed |
|---|---:|---:|---|
| v2 (unseeded) | `83.3%` (`56.7%`) | — | Initial T4 baseline (`112.25 s`) |
| v3 (unseeded) | `98.9%` (`100.0%`) | `77.8%` (**`36.7%` / `0.0242`**) | Added FCF compartment splitting + naive character-level token allowlist |
| v4 (`seed=42`) | **`100.0%` (`100.0%`)** | **`100.0%` (`100.0%` / `0.0000`)** | Unioned `tokenizer.encode(sample)` byte-level BPE sub-tokens for `Ø` + fixed training seed |

### Key Engineering Takeaways
1. **Default Tesseract drops critical symbols:** `0.0%` `±` recall, `15.4%` leading-decimal recall (e.g. `.750`), `Ø49.04 ±0.20 → 49.04 +0.20`, and empty outputs on `ref_bubble` crops (`LBL .43 REF → ""`).
2. **Naive character-filtered logit masks break multi-byte UTF-8 glyphs:** TrOCR uses a byte-level BPE tokenizer that splits `Ø` into multiple byte tokens whose individual decoded strings are not `"Ø"`. Filtering vocabulary pieces strictly against `set("Ø0123456789.")` blocked `Ø` in v3 (`36.7%` `gdt_fcf` EM despite `0.0242` CER). Unioning encoded sub-token IDs restored `gdt_fcf` to `100.0%` EM in v4.
3. **Synthetic saturation means real scans are the next gate:** Reaching `100.0%` on a 5-template synthetic benchmark indicates benchmark saturation, not production perfection. Deterministic datum/GD&T validation (`vericad_checks.gdt_fcf`), QIF 3.0 / AP242 semantic checks (`vericad_checks.qif_export`, `vericad_checks.ap242_pmi`), and human engineering review remain mandatory.

---

## Stage 2.6 — De-Saturated Hard Multi-Font Skewed/Crossed-Line Benchmark (Tesla T4)

To break the 5-template saturation above, a second zero-leakage benchmark (`480` train / `80` val / `120` test, `manifest_sha256: 9a74c01e42ba7a6e96067056cf7ca04fbecfce8886502e0c72c744b862498e1a`, raw receipt: [`results/stage2_hard_ocr_t4.json`](../results/stage2_hard_ocr_t4.json)) adds **multiple fonts (DejaVu/Liberation sans & mono), ±4.5° skew, crossing dashed/solid leader lines, stronger downscale/blur, contrast drop, scan speckle noise, and 10 ASME Y14.5 GD&T templates** (`POS`, `PERP`, `FLAT`, `PARA`, `CONC`, `RUNOUT`, `PROF` with `(M)`/`(L)`).

| Metric (`n = 120` held-out hard crops) | `tesseract-ocr (default eng)` | Fine-tuned `trocr-base-printed` (unconstrained) | Fine-tuned `trocr-base-printed` (+ byte-BPE FCF CFG) |
|---|---:|---:|---:|
| Overall Exact Match | `0.0417` (**4.2%**) | **`0.9583` (95.8%)** | `0.9417` (94.2%) |
| Overall CER (lower is better) | `0.5795` | `0.0059` | **`0.0057`** |
| `±` Symbol Recall | `0.0000` (0.0%) | **`1.0000` (100.0%)** | **`1.0000` (100.0%)** |
| Leading-`.` Decimal Recall | `0.0000` (0.0%) | **`1.0000` (100.0%)** | **`1.0000` (100.0%)** |
| Bubble `B→E` Confusion Rate | `0.0435` (4.4%) | **`0.0000`** | **`0.0000`** |
| `dim_pm_dot` (`n = 40`) | `0.0000` EM · `0.3557` CER | `0.9250` EM · `0.0136` CER | **`0.9750` EM · `0.0021` CER** |
| `gdt_fcf` (`n = 40`) | `0.0250` EM · `0.6922` CER | **`1.0000` EM · `0.0000` CER** | `0.9500` EM · `0.0075` CER |
| `ref_bubble` (`n = 40`) | `0.1000` EM · `0.6907` CER | **`0.9500` EM · `0.0041` CER** | `0.9000` EM · `0.0074` CER |
| Train time (6 epochs, T4) | — | `160.85 s` | `162.40 s` |
| Median Latency / Crop | **`107.05 ms`** (CPU) | `180.81 ms` (T4) | `177.89 ms` (T4) |

### What the Hard Errors Show
- Default Tesseract collapses under skew + crossing leader lines (`4.2%` EM, `0%` `±` and leading-`.` recall, blank outputs on bubbles).
- Fine-tuned TrOCR preserves `95.8%` EM (`0.0059` CER) unconstrained vs. `94.2%` EM (`0.0057` CER) with the byte-BPE FCF logit mask — **and** its real failure modes are subtle single-digit visual confusions (`176.72 → 178.72`, `100.30 → 160.30`, `195.43 → 105.43`, `.37 → .57`) plus two dropped datum letters (`| POS | Ø0.03 | A | B | C | → | POS | Ø0.03 | A | C |`). A valid syntax mask fixes *syntax*, not visual digit/datum omissions — keeping deterministic checks and human review essential.
