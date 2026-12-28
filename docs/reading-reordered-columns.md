# When the parts list moves

The original vector reader looked for the item, name, quantity and material in a fixed order. In one example the first two fields are quantity 3 and item 2. Getting those two numbers right still leaves the wrong answer if the reader reverses their roles.

[See the row](https://lyftium.github.io/vericad.html#layout) · [Machine-readable results](../results/layout_comparison.json) · [All scores](../results/layout_comparison.md)

## What changed

1. Match four distinct column headings to their roles. Associate cells with headings by position. Resolve stacked revision, unit and scale fields using the value aligned beneath each label.
2. For a raster image, use Tesseract on the full page. When a unique table title is present but the table is unresolved, retry a crop beneath it with horizontal rules suppressed. Accept a retry only when the four headings and complete rows can be recovered. The window is sized for the generated tables.
3. Hand the reader anonymous filenames and blank identifiers. The runner restores each join key after prediction. The two image readers receive no PDF text in their OCR path. This is input hygiene, not process isolation.
4. Score item numbers with repetition. Removing all balloons from a prediction while leaving the other fields unchanged now fails full-sheet exact match. Balloon ID accuracy does not measure their locations.

## Same 240 synthetic sheets, four readers

| Method | L1–4 BOM row F1, 160 sheets | L5–6 BOM row F1, 80 sheets | L5–6 tolerance F1 | L5–6 balloon ID F1 |
|---|---:|---:|---:|---:|
| Original PDF | 100% | 0% | 79.6% | 100% |
| Header-aware PDF | 100% | 100% | 100% | 100% |
| Original Tesseract | 77.3% | 0% | 72.1% | 0% |
| Header-aware Tesseract | 88.2% | 83.5% | 78.0% | 0% |

F1 is calculated on each sheet and then averaged. Each correct parts-list row must match the item, name, quantity and material. The vector reader recovered all 286 rows on the 80 challenge sheets. I inspected L5 and L6 while building this fix, so these are regression results on known templates. The historical split name is preserved for comparison. The PDFs use this benchmark's own vector writer.

**The remaining failure matters.** The new OCR reader still misses the balloon IDs. Its BOM defect F1 reaches only 3.0% on L5–6 and falls from 9.2% to 8.6% on L1–4. It reads the unit on just 37.5% of L5–6 sheets. An extracted row is insufficient to confirm an assembly or interpret a dimension reliably. The generator assumes a count relationship that need not hold on actual assembly views.

## Reproduce on CPU

From the repository root, use the bench-ocr dependencies and system Tesseract with English data (5.5.5 for this run). Set VERICAD_BENCH_FONT_DIR to a directory containing DejaVuSans.ttf and DejaVuSans-Bold.ttf. The measured run used the fonts included in Matplotlib 3.11.2. The JSON records their SHA-256 digests. Explicitly selecting a missing font fails early.

```bash
python -m pip install -e ".[bench-ocr,dev]" matplotlib
export VERICAD_BENCH_FONT_DIR="$(python -c 'import matplotlib; print(matplotlib.get_data_path())')/fonts/ttf"
OMP_THREAD_LIMIT=1 PYTHONPATH=src python bench/drawing_structure/run.py \
  --baselines deterministic,layout,layout_ocr,ocr --sheets 240 --seed 20261225 \
  --output-dir /tmp/layout-comparison
python -m pytest -q tests/test_layout_pdf.py
```

[Tests](../tests/test_layout_pdf.py) cover 24 column permutations, duplicate or missing cells, a missing font, the OCR retry and removal or duplication of callouts. The next evaluation should reserve new layouts and independently annotate real pages before tuning. The benchmark here is separate from the illustrated local workbench and the public page-92 example.
