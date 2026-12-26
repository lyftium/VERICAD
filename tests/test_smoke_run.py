"""End-to-end 20-sheet smoke benchmark test."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bench" / "drawing_structure"))
from run import run_benchmark  # noqa: E402


def test_smoke_run_deterministic_baseline(tmp_path: Path) -> None:
    out_dir = tmp_path / "results"
    summary = run_benchmark(
        num_sheets=20,
        seed=20261225,
        output_dir=out_dir,
        baseline_names=["deterministic"],
    )
    json_path = out_dir / "drawing_structure_summary.json"
    md_path = out_dir / "drawing_structure_summary.md"
    assert json_path.exists()
    assert md_path.exists()

    loaded = json.loads(json_path.read_text(encoding="utf-8"))
    meta = loaded["metadata"]
    assert meta["n_sheets"] == 20
    assert meta["n_train"] == 12
    assert meta["n_test_unseen"] == 8

    det = loaded["baselines"]["deterministic_pdf"]
    assert det["available"] is True
    train_m = det["splits"]["train"]
    test_m = det["splits"]["test_unseen_layout"]

    # Deterministic baseline should score high on train layouts and drop on unseen layouts
    assert train_m["title_block_exact"] >= 0.95
    assert train_m["bom_exact"] >= 0.95
    assert train_m["verifier_pass_rate"] >= 0.95
    assert test_m["title_block_exact"] < train_m["title_block_exact"]
    assert summary["metadata"]["seed"] == 20261225
