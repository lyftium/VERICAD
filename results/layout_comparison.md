# Synthetic CAD Drawing-to-Structure Benchmark Summary

- **Dataset:** synthetic-cad-drawing-structure-v1
- **Total sheets (n):** 240 (train=160, test_unseen_layout=80)
- **Seed:** 20261225
- **Train layout families (4):** L1_ansi_bottom_right, L2_iso_bottom_strip, L3_split_two_col, L4_compact_header_tb
- **Challenge layout families (2):** L5_left_bom_grid, L6_rotated_detail_block
- **Fonts:** {'regular': 'DejaVuSans.ttf 3fdf69cabf06049ea70a00b5919340e2ce1e6d02b0cc3c4b44fb6801bd1e0d22', 'bold': 'DejaVuSans-Bold.ttf b184b89e3c1075f22f6b71575b6fc20d4972b3cfd3b23322ca6fd596dcaef167'}
- **Hardware:** arm (10 vCPU, CPU-only)
- **Total runtime:** 242.94 s

Scoring v2 includes balloon IDs with multiplicity, without location matching.
L5 and L6 are regression cases for layout_pdf. The historical split name is retained.

## Reproduced CPU Benchmark Table

| Baseline | Split | n | Dwg# | Rev | Unit | Std | TB Exact | BOM F1 | Balloon ID F1 | BOM Defect F1 | Dim Tol F1 | GD&T F1 | Full Exact | Verifier Pass |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| deterministic_pdf | train | 160 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| deterministic_pdf | test_unseen_layout | 80 | 100.0% | 0.0% | 0.0% | 100.0% | 0.0% | 0.0% | 100.0% | 0.0% | 79.6% | 100.0% | 0.0% | 0.0% |
| layout_pdf | train | 160 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| layout_pdf | test_unseen_layout | 80 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| layout_ocr | train | 160 | 100.0% | 95.6% | 100.0% | 100.0% | 95.6% | 88.2% | 0.0% | 8.6% | 82.5% | 0.0% | 0.0% | 0.0% |
| layout_ocr | test_unseen_layout | 80 | 100.0% | 93.8% | 37.5% | 100.0% | 37.5% | 83.5% | 0.0% | 3.0% | 78.0% | 1.7% | 0.0% | 0.0% |
| ocr_tesseract | train | 160 | 100.0% | 95.6% | 100.0% | 100.0% | 95.6% | 77.3% | 0.0% | 9.2% | 82.5% | 0.0% | 0.0% | 0.0% |
| ocr_tesseract | test_unseen_layout | 80 | 100.0% | 0.0% | 0.0% | 100.0% | 0.0% | 0.0% | 0.0% | 0.0% | 72.1% | 1.7% | 0.0% | 0.0% |
