# NASA sheet agent pass rule — rerun

Frozen before this scored rerun. Do not change this rule after seeing model
output. Do not loosen the `[0, 1]` parser after the first published run.

The first published NASA page-92 loop stays `n=1`, pass `0/1`. This file
does not rewrite that result.

## Why a new rule

The first rule in `bench/PASS_RULE.md` already asked for fractions in
`[0, 1]`. Turn 1 returned pixel values `[454, 234, 545, 319]`, which the
frozen parser rejected. This rerun keeps that parser and asks more
explicitly for normalized `[0, 1]` boxes. Pixel values still fail.

## Fixture

- PDF: `examples/public_cad/NASA_GSFC-X-673-64-1F.pdf`
- Page: 92 (1-indexed), Figure 34 sample assembly drawing
- Other NASA pages in this PDF were inspected from the text layer before
  this freeze. Only page 92 has a filled list of material with extractable
  part numbers. Empty title-block samples, placeholder `GXXXXXX` numbers,
  and figure sheets without a parts list are not scored.
- NIST `examples/public_cad/nist_ctc_02_asme1_ap242-e2.stp` is not scored.
  This repository has no STEP verifier.
- The agent never receives `examples/nasa_gsfc_active_learning_sample.json`,
  ChatML pairs, `pdftotext` output, or the gold part-number list

## Loop

n = 1 sheet. One run. Temperature 0. No retries.
Runtime: `llama-mtmd-cli`, `--jinja`, `--image-min-tokens 1024`.

1. Render page 92 with PyMuPDF zoom 3.0 to PNG. The model sees only that
   image.
2. Turn 1 prompt asks only for a normalized list-of-material bounding box
   `{"bbox":[x0,y0,x1,y1]}`. Each value must be a decimal in `[0, 1]`.
   The prompt states that pixel coordinates are not accepted. The prompt
   does not ask for part numbers.
3. The harness uses the same parser as the first run. It rejects a missing,
   non-numeric, inverted, or out-of-range box, or a box whose area is
   `< 0.01` or `> 0.50`. Values outside `[0, 1]`, including pixel
   coordinates, fail the sheet. The parser is not converted from pixels.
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
- Not a rewrite of the first published `0/1`
- Not the drawing-review generator-text check

If the model cannot load or cannot accept the page image, no score is
published.
