# NASA sheet agent pass rule

Frozen before the scored run. Do not change this rule after seeing model
output.

## Fixture

- PDF: `examples/public_cad/NASA_GSFC-X-673-64-1F.pdf`
- Page: 92 (1-indexed), Figure 34 sample assembly drawing
- The agent never receives `examples/nasa_gsfc_active_learning_sample.json`,
  ChatML pairs, `pdftotext` output, or the gold part-number list

## Loop

n = 1 sheet. One run. Temperature 0. No retries.
Runtime: `llama-mtmd-cli`, `--jinja`, `--image-min-tokens 1024`.

1. Render page 92 with PyMuPDF zoom 3.0 to PNG. The model sees only that
   image.
2. Turn 1 prompt asks only for a normalized list-of-material bounding box
   `{"bbox":[x0,y0,x1,y1]}` with values in `[0, 1]`. The prompt does not
   ask for part numbers.
3. The harness rejects a missing, non-numeric, inverted, or out-of-range
   box, or a box whose area is `< 0.01` or `> 0.50`. A rejected box fails
   the sheet.
4. The harness crops a PyMuPDF zoom 6.0 render of the same page with that
   box. The crop is an image, not OCR text.
5. Turn 2 prompt asks only for JSON
   `{"part_numbers":[...]}` for list-of-material items 1 through 14.
6. Parse strings, strip, uppercase. Pass if and only if the set of parsed
   part numbers equals the 14 gold part numbers read from the page-92 text
   layer. Extra or missing numbers fail. The assembly row is not required.

Gold part numbers are loaded only by the scorer after turn 2. They are not
placed in either prompt.

## What this is not

- Not a YOLO or LLaVA score
- Not a NIST STEP score
- Not a production CAD-agent score
- Not the drawing-review generator-text check

If the model cannot load or cannot accept the page image, no score is
published.
