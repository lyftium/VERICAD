"""CLI wrapper for compiling VERICAD active-learning datasets."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .compiler import compile_active_learning_pack


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Compile VERICAD drawing-review feedback into YOLO + ChatML SFT training splits.",
    )
    parser.add_argument(
        "--input",
        type=Path,
        required=True,
        help="Path to a sample .json, corpus .jsonl, or feedback corpus directory.",
    )
    parser.add_argument(
        "--out",
        type=Path,
        required=True,
        help="Output directory for yolo/, sft/, hard_negatives.jsonl, and rule_gap_roadmap.md.",
    )
    parser.add_argument(
        "--val-ratio",
        type=float,
        default=0.2,
        help="Validation split fraction grouped by drawing SHA-256 (default: 0.2).",
    )
    parser.add_argument(
        "--anonymize",
        action="store_true",
        help="Apply SHA-256 redaction to drawing identifiers and omit raw sheet PNG copies.",
    )
    args = parser.parse_args(argv)
    result = compile_active_learning_pack(
        args.input,
        args.out,
        val_ratio=args.val_ratio,
        anonymize=bool(args.anonymize),
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
