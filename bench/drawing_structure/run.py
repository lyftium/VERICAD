"""CLI runner for the synthetic CAD drawing-to-structure benchmark.

Usage:
    PYTHONPATH=src python3 bench/drawing_structure/run.py --smoke
    PYTHONPATH=src python3 bench/drawing_structure/run.py --sheets 240 --seed 20261225
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import tempfile
import time
from dataclasses import replace
from pathlib import Path

from vericad_bench.baselines import (
    BaselinePredictor,
    DeterministicPdfBaseline,
    TesseractOcrBaseline,
)
from vericad_bench.baselines.layout_pdf import LayoutOcrBaseline, LayoutPdfBaseline
from vericad_bench.generator import font_receipt, generate_dataset
from vericad_bench.layouts import TEST_UNSEEN_LAYOUTS, TRAIN_LAYOUTS
from vericad_bench.schema import DrawingRecord, ManifestEntry, PredictorInput
from vericad_bench.scorer import SplitMetrics, score_split


def _predict_blind(pred: BaselinePredictor, e: ManifestEntry) -> DrawingRecord:
    # Sheet IDs, source filenames and layout names can disclose answers.
    # Only the runner restores the join key after the predictor returns.
    with tempfile.TemporaryDirectory() as tmp:
        pdf, png = Path(tmp) / "sheet.pdf", Path(tmp) / "sheet.png"
        shutil.copyfile(e.pdf_path, pdf)
        shutil.copyfile(e.png_path, png)
        anonymous = PredictorInput(sheet_id="", drawing_number="", layout_family="",
                                   split="", pdf_path=str(pdf), png_path=str(png))
        output = pred.predict(anonymous)
    return replace(output, sheet_id=e.sheet_id, layout_family=e.layout_family, split=e.split)


def _hardware_label() -> str:
    cpu = platform.processor() or platform.machine() or "unknown-cpu"
    try:
        with open("/proc/cpuinfo", encoding="utf-8") as fh:
            for line in fh:
                if line.lower().startswith("model name"):
                    cpu = line.split(":", 1)[1].strip()
                    break
    except OSError:
        pass
    cores = os.cpu_count() or 1
    return f"{cpu} ({cores} vCPU, CPU-only)"


def _build_baselines(names: list[str]) -> list[BaselinePredictor]:
    registry: dict[str, BaselinePredictor] = {
        "deterministic": DeterministicPdfBaseline(),
        "deterministic_pdf": DeterministicPdfBaseline(),
        "layout": LayoutPdfBaseline(),
        "layout_ocr": LayoutOcrBaseline(),
        "layout_pdf": LayoutPdfBaseline(),
        "ocr": TesseractOcrBaseline(),
        "ocr_tesseract": TesseractOcrBaseline(),
    }
    selected: list[BaselinePredictor] = []
    seen: set[str] = set()
    for raw in names:
        key = raw.strip().lower()
        if not key:
            continue
        if key not in registry:
            raise ValueError(
                f"Unknown baseline {raw!r}. Choices: deterministic, layout, ocr, layout_ocr"
            )
        predictor = registry[key]
        if predictor.name not in seen:
            selected.append(predictor)
            seen.add(predictor.name)
    return selected


def _pct(val: float) -> str:
    return f"{val * 100.0:.1f}%"


def render_markdown_summary(summary: dict[str, object]) -> str:
    """Render reproducible Markdown report from summary dict."""
    meta = summary["metadata"]
    if not isinstance(meta, dict):
        raise ValueError("Invalid summary metadata")
    lines: list[str] = [
        "# Synthetic CAD Drawing-to-Structure Benchmark Summary",
        "",
        f"- **Dataset:** {meta['dataset']}",
        f"- **Total sheets (n):** {meta['n_sheets']} "
        f"(train={meta['n_train']}, test_unseen_layout={meta['n_test_unseen']})",
        f"- **Seed:** {meta['seed']}",
        f"- **Train layout families (4):** {', '.join(TRAIN_LAYOUTS)}",
        f"- **Challenge layout families (2):** {', '.join(TEST_UNSEEN_LAYOUTS)}",
        f"- **Fonts:** {meta.get('fonts', 'unrecorded')}",
        f"- **Hardware:** {meta['hardware']}",
        f"- **Total runtime:** {meta['runtime_sec']} s",
        "",
        "Scoring v2 includes balloon IDs with multiplicity, without location matching.",
        "L5 and L6 are regression cases for layout_pdf. The historical split name is retained.",
        "",
        "## Reproduced CPU Benchmark Table",
        "",
        "| Baseline | Split | n | Dwg# | Rev | Unit | Std | TB Exact | "
        "BOM F1 | Balloon ID F1 | BOM Defect F1 | Dim Tol F1 | GD&T F1 | "
        "Full Exact | Verifier Pass |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | "
        "---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    baselines = summary["baselines"]
    if isinstance(baselines, dict):
        for bname, bdata in baselines.items():
            if not isinstance(bdata, dict):
                continue
            if not bdata.get("available", False):
                lines.append(
                    f"| {bname} | *unavailable* | - | - | - | - | - | - | "
                    "- | - | - | - | - | - | - |"
                )
                continue
            splits = bdata.get("splits", {})
            if not isinstance(splits, dict):
                continue
            for sp_name in ("train", "test_unseen_layout"):
                m = splits.get(sp_name)
                if not isinstance(m, dict):
                    continue
                lines.append(
                    f"| {bname} | {sp_name} | {m['n_sheets']} | "
                    f"{_pct(float(m['dwg_no_acc']))} | "
                    f"{_pct(float(m['revision_acc']))} | "
                    f"{_pct(float(m['unit_acc']))} | "
                    f"{_pct(float(m['standard_acc']))} | "
                    f"{_pct(float(m['title_block_exact']))} | "
                    f"{_pct(float(m['bom_row_f1']))} | "
                    f"{_pct(float(m['balloon_id_f1']))} | "
                    f"{_pct(float(m['bom_defect_f1']))} | "
                    f"{_pct(float(m['dim_tolerance_f1']))} | "
                    f"{_pct(float(m['gdt_frame_f1']))} | "
                    f"{_pct(float(m['full_sheet_exact']))} | "
                    f"{_pct(float(m['verifier_pass_rate']))} |"
                )
    lines.append("")
    return "\n".join(lines)


def run_benchmark(
    num_sheets: int,
    seed: int,
    output_dir: Path,
    baseline_names: list[str],
    data_dir: Path | None = None,
) -> dict[str, object]:
    """Generate dataset, run baselines, score splits, and write JSON + Markdown summaries."""
    t0 = time.perf_counter()
    output_dir.mkdir(parents=True, exist_ok=True)
    ds_dir = data_dir if data_dir is not None else (output_dir / "dataset")

    entries: list[ManifestEntry] = generate_dataset(
        output_dir=ds_dir,
        num_sheets=num_sheets,
        seed=seed,
    )
    gt_records: list[DrawingRecord] = [
        DrawingRecord.from_dict(json.loads(Path(e.gt_path).read_text(encoding="utf-8")))
        for e in entries
    ]
    train_entries = [e for e in entries if e.split == "train"]
    test_entries = [e for e in entries if e.split == "test_unseen_layout"]
    train_gt = [g for g in gt_records if g.split == "train"]
    test_gt = [g for g in gt_records if g.split == "test_unseen_layout"]

    predictors = _build_baselines(baseline_names)
    baseline_results: dict[str, object] = {}

    for pred in predictors:
        if not pred.is_available():
            baseline_results[pred.name] = {
                "available": False,
                "reason": "required runtime binary not found on PATH",
                "splits": {},
            }
            continue
        bt0 = time.perf_counter()
        train_preds = [_predict_blind(pred, e) for e in train_entries]
        test_preds = [_predict_blind(pred, e) for e in test_entries]
        b_elapsed = round(time.perf_counter() - bt0, 2)

        m_train: SplitMetrics = score_split("train", train_gt, train_preds)
        m_test: SplitMetrics = score_split("test_unseen_layout", test_gt, test_preds)
        baseline_results[pred.name] = {
            "challenge_rows": {
                "reference": sum(len(r.bom_rows) for r in test_gt),
                "extracted": sum(len(r.bom_rows) for r in test_preds),
            },
            "available": True,
            "runtime_sec": b_elapsed,
            "splits": {
                "train": m_train.to_dict(),
                "test_unseen_layout": m_test.to_dict(),
            },
        }

    total_sec = round(time.perf_counter() - t0, 2)
    summary: dict[str, object] = {
        "metadata": {
            "dataset": "synthetic-cad-drawing-structure-v1",
            "fonts": font_receipt(),
            "anonymous_inputs": True,
            "scoring": "v2-balloon-id-multiset",
            "n_sheets": len(entries),
            "n_train": len(train_entries),
            "n_test_unseen": len(test_entries),
            "n_defective_sheets": sum(1 for e in entries if e.has_bom_defect),
            "seed": seed,
            "train_layouts": list(TRAIN_LAYOUTS),
            "test_unseen_layouts": list(TEST_UNSEEN_LAYOUTS),
            "hardware": _hardware_label(),
            "runtime_sec": total_sec,
        },
        "baselines": baseline_results,
    }

    json_path = output_dir / "drawing_structure_summary.json"
    md_path = output_dir / "drawing_structure_summary.md"
    json_path.write_text(
        json.dumps(summary, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    md_text = render_markdown_summary(summary)
    md_path.write_text(md_text, encoding="utf-8")
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the synthetic CAD drawing-to-structure benchmark on CPU."
    )
    parser.add_argument(
        "--sheets",
        type=int,
        default=240,
        help="Total synthetic sheets to generate and evaluate (default: 240).",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=20261225,
        help="Deterministic generator seed (default: 20261225).",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("results"),
        help="Directory for summary JSON/Markdown and generated dataset (default: results).",
    )
    parser.add_argument(
        "--baselines",
        type=str,
        default="deterministic,ocr",
        help="Choices: deterministic,layout,ocr,layout_ocr (default: deterministic,ocr).",
    )
    parser.add_argument(
        "--smoke",
        action="store_true",
        help="Run the 20-sheet CI smoke subset (12 train + 8 unseen-layout test).",
    )
    args = parser.parse_args(argv)
    n_sheets = 20 if args.smoke else int(args.sheets)
    bnames = [b.strip() for b in str(args.baselines).split(",") if b.strip()]

    summary = run_benchmark(
        num_sheets=n_sheets,
        seed=int(args.seed),
        output_dir=args.output_dir,
        baseline_names=bnames,
    )
    print(render_markdown_summary(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
