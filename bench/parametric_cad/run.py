#!/usr/bin/env python3
"""Run the synthetic parametric-CAD benchmark on CPU and write a JSON receipt.

Usage (from the repository root):

    PYTHONPATH=src python3 bench/parametric_cad/run.py --output-dir results

For each case the generator writes a STEP file, the verifier reads that file
back from disk, and the reported violation codes are compared with the expected
ones. The receipt records the dataset name, seed, case count, violation
detection accuracy / precision / recall, exact violation-code match rate,
per-category results, latency and SHA-256 digests of the generated STEP files.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import statistics
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "src"))

from vericad_parametric.benchmark import (  # noqa: E402
    DATASET_NAME,
    DEFAULT_SEED,
    build_cases,
    render_case,
)
from vericad_parametric.verifier import verify_step_file  # noqa: E402


def _ratio(num: int, den: int) -> float:
    return round(num / den, 6) if den else 0.0


def run(seed: int, step_dir: Path) -> dict[str, Any]:
    cases = build_cases(seed)
    rows: list[dict[str, Any]] = []
    latencies: list[float] = []
    tp = fp = tn = fn = 0
    exact = 0
    for case in cases:
        spec, text = render_case(case)
        path = step_dir / f"{case.case_id}.step"
        path.write_text(text, encoding="ascii", newline="\n")
        start = time.perf_counter()
        report = verify_step_file(str(path), spec)
        elapsed_ms = (time.perf_counter() - start) * 1000.0
        latencies.append(elapsed_ms)
        predicted = not report.passed
        expected = case.expected_violation
        if expected and predicted:
            tp += 1
        elif expected and not predicted:
            fn += 1
        elif not expected and predicted:
            fp += 1
        else:
            tn += 1
        codes_match = report.codes == case.expected_codes
        exact += int(codes_match)
        rows.append(
            {
                "case_id": case.case_id,
                "family": case.family,
                "category": case.category,
                "mutation": case.mutation,
                "expected_violation": expected,
                "predicted_violation": predicted,
                "expected_codes": case.expected_codes,
                "reported_codes": report.codes,
                "codes_match": codes_match,
                "detection_correct": expected == predicted,
                "step_sha256": hashlib.sha256(text.encode("ascii")).hexdigest(),
                "verify_latency_ms": round(elapsed_ms, 4),
            }
        )
    n = len(cases)
    by_category: dict[str, dict[str, int]] = {}
    for row in rows:
        bucket = by_category.setdefault(
            row["category"], {"n": 0, "detection_correct": 0, "codes_match": 0}
        )
        bucket["n"] += 1
        bucket["detection_correct"] += int(row["detection_correct"])
        bucket["codes_match"] += int(row["codes_match"])
    suite_digest = hashlib.sha256(
        "\n".join(f"{r['case_id']}:{r['step_sha256']}" for r in rows).encode("ascii")
    ).hexdigest()
    return {
        "benchmark": "vericad-parametric-cad-verifier",
        "dataset": DATASET_NAME,
        "dataset_kind": "synthetic",
        "split": "all",
        "seed": seed,
        "n": n,
        "n_valid": tn + fp,
        "n_violating": tp + fn,
        "positive_class": "case violates at least one requirement",
        "confusion": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
        "accuracy": _ratio(tp + tn, n),
        "precision": _ratio(tp, tp + fp),
        "recall": _ratio(tp, tp + fn),
        "exact_code_match_rate": _ratio(exact, n),
        "exact_code_match_count": exact,
        "by_category": dict(sorted(by_category.items())),
        "latency_ms": {
            "scope": "read STEP file from disk, parse, reconstruct, verify",
            "mean": round(statistics.fmean(latencies), 4),
            "median": round(statistics.median(latencies), 4),
            "max": round(max(latencies), 4),
            "total": round(sum(latencies), 4),
        },
        "step_suite_sha256": suite_digest,
        "runtime": {
            "python": platform.python_version(),
            "implementation": platform.python_implementation(),
            "device": "cpu",
            "dependencies": "python standard library only",
        },
        "cases": rows,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--output-dir", type=Path, default=REPO_ROOT / "results")
    parser.add_argument(
        "--step-dir", type=Path, default=None, help="where to write generated STEP files"
    )
    args = parser.parse_args(argv)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="vericad-parametric-") as tmp:
        step_dir = args.step_dir or Path(tmp)
        step_dir.mkdir(parents=True, exist_ok=True)
        receipt = run(args.seed, step_dir)
    out = args.output_dir / "parametric_cad_receipt.json"
    out.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    keys = ("dataset", "n", "accuracy", "precision", "recall", "exact_code_match_rate")
    summary = {k: receipt[k] for k in keys}
    summary["latency_mean_ms"] = receipt["latency_ms"]["mean"]
    summary["receipt"] = str(out)
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0 if receipt["exact_code_match_count"] == receipt["n"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
