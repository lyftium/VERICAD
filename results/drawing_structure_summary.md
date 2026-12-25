# Synthetic CAD Drawing-to-Structure Benchmark Summary

- **Dataset:** synthetic-cad-drawing-structure-v1
- **Total sheets (n):** 240 (train=160, test_unseen_layout=80)
- **Seed:** 20261225
- **Train layout families (4):** L1_ansi_bottom_right, L2_iso_bottom_strip, L3_split_two_col, L4_compact_header_tb
- **Unseen test layout families (2):** L5_left_bom_grid, L6_rotated_detail_block
- **Hardware:** Intel(R) Xeon(R) Processor (8 vCPU, CPU-only)
- **Total runtime:** 100.1 s

## Reproduced CPU Benchmark Table

| Baseline | Split | n | Dwg# | Rev | Unit | Std | TB Exact | BOM F1 | BOM Defect F1 | Dim Tol F1 | GD&T F1 | Full Exact | Verifier Pass |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| deterministic_pdf | train | 160 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| deterministic_pdf | test_unseen_layout | 80 | 100.0% | 0.0% | 0.0% | 100.0% | 0.0% | 0.0% | 0.0% | 79.6% | 100.0% | 0.0% | 0.0% |
| ocr_tesseract | train | 160 | 100.0% | 93.8% | 100.0% | 100.0% | 93.8% | 66.1% | 52.5% | 79.0% | 0.0% | 0.0% | 0.0% |
| ocr_tesseract | test_unseen_layout | 80 | 100.0% | 0.0% | 0.0% | 100.0% | 0.0% | 0.0% | 0.0% | 70.4% | 1.7% | 0.0% | 0.0% |
