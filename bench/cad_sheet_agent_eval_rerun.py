#!/usr/bin/env python3
"""Rerun of the NASA sheet agent loop with an explicit [0, 1] box prompt."""

from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
from types import ModuleType

_EVAL_PATH = Path(__file__).resolve().parent / "cad_sheet_agent_eval.py"
_SPEC = importlib.util.spec_from_file_location("cad_sheet_agent_eval", _EVAL_PATH)
if _SPEC is None or _SPEC.loader is None:
    raise ImportError("cannot load cad_sheet_agent_eval")
_EVAL: ModuleType = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_EVAL)

TURN1_PROMPT = (
    "This image is one engineering drawing sheet. "
    "Find the List of Material table. "
    "Reply with JSON only: {\"bbox\":[x0,y0,x1,y1]}. "
    "Each of x0, y0, x1, and y1 must be a normalized decimal in the "
    "closed interval [0, 1], equal to a fraction of image width or height. "
    "Example of the required form: {\"bbox\":[0.10,0.20,0.40,0.55]}. "
    "Do not use pixel coordinates. Do not use values greater than 1. "
    "Do not list part numbers."
)
TURN2_PROMPT = (
    "This image is a crop from an engineering drawing. "
    "Read the List of Material rows for items 1 through 14. "
    "Reply with JSON only: {\"part_numbers\":[...]} "
    "using the PART NO. values. Do not include the assembly row."
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--mmproj", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--work", type=Path, default=Path("/tmp/vericad-cad-eval-rerun")
    )
    args = parser.parse_args(argv)

    args.work.mkdir(parents=True, exist_ok=True)
    full_png = args.work / "nasa_p092_z3.png"
    crop_png = args.work / "nasa_p092_bom_crop.png"
    width, height = _EVAL.render_page(_EVAL.FULL_ZOOM, full_png)

    turn1_raw, turn1_s = _EVAL.run_model(
        args.cli, args.model, args.mmproj, full_png, TURN1_PROMPT, 128
    )
    bbox = _EVAL.parse_bbox(_EVAL.extract_json(turn1_raw))
    turn2_raw = ""
    turn2_s = 0.0
    predicted: list[str] = []
    if bbox is not None:
        _EVAL.crop_page(bbox, crop_png)
        turn2_raw, turn2_s = _EVAL.run_model(
            args.cli, args.model, args.mmproj, crop_png, TURN2_PROMPT, 256
        )
        predicted = _EVAL.parse_part_numbers(_EVAL.extract_json(turn2_raw))

    gold = _EVAL.load_gold()
    passed = bbox is not None and set(predicted) == set(gold)
    result = {
        "n": 1,
        "fixture": "NASA GSFC-X-673-64-1F PDF page 92",
        "pdf": str(_EVAL.PDF_PATH.relative_to(_EVAL.REPO_ROOT)),
        "pass_rule": "bench/PASS_RULE_RERUN.md",
        "prior_published_result": "results/nasa-p092-qwen2vl-2b-q4.json",
        "prior_published_pass": "0/1",
        "model_cli": str(args.cli),
        "model": str(args.model),
        "mmproj": str(args.mmproj),
        "temperature": 0,
        "full_page_px": [width, height],
        "crop_zoom": _EVAL.CROP_ZOOM,
        "turn1_prompt": TURN1_PROMPT,
        "turn2_prompt": TURN2_PROMPT,
        "turn1_raw": turn1_raw,
        "turn2_raw": turn2_raw,
        "bbox": bbox,
        "predicted_part_numbers": predicted,
        "gold_part_numbers": gold,
        "passed": passed,
        "turn1_seconds": round(turn1_s, 3),
        "turn2_seconds": round(turn2_s, 3),
        "agent_called_answer_checker": False,
        "limits": [
            "n=1 public NASA sheet",
            "one Qwen2-VL-2B Q4_K_M run, CPU, temperature 0",
            "same [0, 1] parser as the first published run",
            "not a YOLO or LLaVA score",
            "NIST STEP file is published but not scored: no verifier in this repo",
            "not a production CAD-agent score",
            "does not rewrite the first published 0/1",
        ],
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"passed": passed, "bbox": bbox, "predicted": predicted}, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
