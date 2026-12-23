#!/usr/bin/env python3
"""Held-out NASA sheet agent loop. Gold labels stay in the scorer only."""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import time
from pathlib import Path
from typing import Any

import pymupdf

REPO_ROOT = Path(__file__).resolve().parent.parent
PDF_PATH = REPO_ROOT / "examples" / "public_cad" / "NASA_GSFC-X-673-64-1F.pdf"
GOLD_PATH = Path(__file__).resolve().parent / "gold_nasa_p092_part_numbers.json"
PAGE_INDEX = 91
FULL_ZOOM = 3.0
CROP_ZOOM = 6.0

TURN1_PROMPT = (
    "This image is one engineering drawing sheet. "
    "Find the List of Material table. "
    "Reply with JSON only: {\"bbox\":[x0,y0,x1,y1]} "
    "where each value is a fraction of image width or height in [0, 1]. "
    "Do not list part numbers."
)
TURN2_PROMPT = (
    "This image is a crop from an engineering drawing. "
    "Read the List of Material rows for items 1 through 14. "
    "Reply with JSON only: {\"part_numbers\":[...]} "
    "using the PART NO. values. Do not include the assembly row."
)

_JSON_RE = re.compile(r"\{.*\}", re.DOTALL)


def load_gold() -> list[str]:
    payload = json.loads(GOLD_PATH.read_text(encoding="utf-8"))
    numbers = payload["part_numbers"]
    if not isinstance(numbers, list) or len(numbers) != 14:
        raise ValueError("gold part_numbers must be a list of 14 strings")
    return [str(item) for item in numbers]


def render_page(zoom: float, dest: Path) -> tuple[int, int]:
    doc = pymupdf.open(PDF_PATH)
    page = doc[PAGE_INDEX]
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
    dest.parent.mkdir(parents=True, exist_ok=True)
    pix.save(dest)
    return pix.width, pix.height


def extract_json(text: str) -> dict[str, Any] | None:
    match = _JSON_RE.search(text)
    if match is None:
        return None
    try:
        payload = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None
    if isinstance(payload, dict):
        return payload
    return None


def parse_bbox(payload: dict[str, Any] | None) -> list[float] | None:
    if payload is None:
        return None
    raw = payload.get("bbox")
    if not isinstance(raw, list) or len(raw) != 4:
        return None
    try:
        box = [float(value) for value in raw]
    except (TypeError, ValueError):
        return None
    x0, y0, x1, y1 = box
    if min(box) < 0.0 or max(box) > 1.0:
        return None
    if x1 <= x0 or y1 <= y0:
        return None
    area = (x1 - x0) * (y1 - y0)
    if area < 0.01 or area > 0.50:
        return None
    return box


def crop_page(box: list[float], dest: Path) -> None:
    doc = pymupdf.open(PDF_PATH)
    page = doc[PAGE_INDEX]
    rect = page.rect
    x0, y0, x1, y1 = box
    clip = pymupdf.Rect(
        rect.x0 + x0 * rect.width,
        rect.y0 + y0 * rect.height,
        rect.x0 + x1 * rect.width,
        rect.y0 + y1 * rect.height,
    )
    pix = page.get_pixmap(
        matrix=pymupdf.Matrix(CROP_ZOOM, CROP_ZOOM),
        clip=clip,
        alpha=False,
    )
    dest.parent.mkdir(parents=True, exist_ok=True)
    pix.save(dest)


def parse_part_numbers(payload: dict[str, Any] | None) -> list[str]:
    if payload is None:
        return []
    raw = payload.get("part_numbers")
    if not isinstance(raw, list):
        return []
    parsed: list[str] = []
    for item in raw:
        text = str(item).strip().upper()
        if text:
            parsed.append(text)
    return parsed


def run_model(
    cli: Path,
    model: Path,
    mmproj: Path,
    image: Path,
    prompt: str,
    n_predict: int,
) -> tuple[str, float]:
    command = [
        str(cli),
        "-m",
        str(model),
        "--mmproj",
        str(mmproj),
        "--image",
        str(image),
        "-p",
        prompt,
        "--temp",
        "0",
        "-n",
        str(n_predict),
        "-c",
        "4096",
        "-t",
        "4",
        "--jinja",
        "--image-min-tokens",
        "1024",
        "--no-mmproj-offload",
    ]
    started = time.perf_counter()
    proc = subprocess.run(
        command,
        check=False,
        capture_output=True,
        text=True,
    )
    elapsed = time.perf_counter() - started
    stdout = proc.stdout or ""
    stderr = proc.stderr or ""
    if proc.returncode != 0:
        raise RuntimeError(
            f"model CLI failed with code {proc.returncode}: {stderr[-2000:]}"
        )
    return stdout, elapsed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cli", type=Path, required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--mmproj", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--work", type=Path, default=Path("/tmp/vericad-cad-eval"))
    args = parser.parse_args(argv)

    args.work.mkdir(parents=True, exist_ok=True)
    full_png = args.work / "nasa_p092_z3.png"
    crop_png = args.work / "nasa_p092_bom_crop.png"
    width, height = render_page(FULL_ZOOM, full_png)

    turn1_raw, turn1_s = run_model(
        args.cli, args.model, args.mmproj, full_png, TURN1_PROMPT, 128
    )
    bbox = parse_bbox(extract_json(turn1_raw))
    turn2_raw = ""
    turn2_s = 0.0
    predicted: list[str] = []
    if bbox is not None:
        crop_page(bbox, crop_png)
        turn2_raw, turn2_s = run_model(
            args.cli, args.model, args.mmproj, crop_png, TURN2_PROMPT, 256
        )
        predicted = parse_part_numbers(extract_json(turn2_raw))

    gold = load_gold()
    passed = bbox is not None and set(predicted) == set(gold)
    result = {
        "n": 1,
        "fixture": "NASA GSFC-X-673-64-1F PDF page 92",
        "pdf": str(PDF_PATH.relative_to(REPO_ROOT)),
        "pass_rule": "bench/PASS_RULE.md",
        "model_cli": str(args.cli),
        "model": str(args.model),
        "mmproj": str(args.mmproj),
        "temperature": 0,
        "full_page_px": [width, height],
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
            "not a YOLO or LLaVA score",
            "NIST STEP file is published but not scored in this loop",
            "not a production CAD-agent score",
        ],
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"passed": passed, "bbox": bbox, "predicted": predicted}, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
