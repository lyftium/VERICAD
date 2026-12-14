"""Unit tests for the VERICAD active-learning compiler."""

from __future__ import annotations

import json
from pathlib import Path

from vericad_active_learning import (
    YOLO_CLASS_MAP,
    assign_leak_free_split,
    compile_active_learning_pack,
    redact_identifier,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
NASA_SAMPLE = REPO_ROOT / "examples" / "nasa_gsfc_active_learning_sample.json"


def _minimal_record(
    sample_id: str,
    *,
    doc_sha: str,
    drawing_number: str,
    detections: list[dict],
) -> dict:
    return {
        "schema": "vericad.training_sample.v1",
        "sample_id": sample_id,
        "document_sha256": doc_sha,
        "drawing_number": drawing_number,
        "title_block": {"drawing_number": drawing_number, "cad_system": "CATIA V5"},
        "yolo_detections": detections,
        "sft_instruction_pairs": [
            {
                "prompt": f"Verify title block {drawing_number}",
                "completion": f"Verified {drawing_number}",
                "source_rule_id": "TB-04",
                "human_verified": True,
            }
        ],
        "rule_gap_telemetry": {
            "insufficient_proof_rules": ["Y145-ABSENT"],
            "manual_review_rules": [],
        },
        "engineer_telemetry": {"session_duration_s": 42.0},
        "stats": {
            "n_tp": sum(1 for d in detections if d.get("label_quality") == "TP"),
            "n_fp": sum(1 for d in detections if d.get("label_quality") == "FP"),
            "n_yolo_labels": len(detections),
            "n_sft_pairs": 1,
            "n_remarks": 0,
            "n_bom_items": 2,
        },
    }


def test_multisheet_leak_free_grouping(tmp_path: Path) -> None:
    corpus_dir = tmp_path / "corpus"
    corpus_dir.mkdir()
    doc_sha = "f" * 64
    for page_num in (1, 2):
        rec = _minimal_record(
            f"NASA-DWG-01_p{page_num}",
            doc_sha=doc_sha,
            drawing_number="NASA-DWG-01",
            detections=[
                {
                    "rule_id": "TB-04",
                    "class_id": YOLO_CLASS_MAP["title_block"],
                    "label_quality": "TP",
                    "xywh_center": [0.8, 0.85, 0.2, 0.1],
                    "observed_text": "NASA-DWG-01",
                }
            ],
        )
        (corpus_dir / f"sheet_{page_num}.json").write_text(json.dumps(rec), encoding="utf-8")

    out_dir = tmp_path / "compiled"
    result = compile_active_learning_pack(corpus_dir, out_dir, val_ratio=0.5)
    assert result["ok"] is True

    expected_split = assign_leak_free_split(doc_sha, val_ratio=0.5)
    other_split = "val" if expected_split == "train" else "train"
    expected_labels = list((out_dir / "yolo" / "labels" / expected_split).glob("*.txt"))
    other_labels = list((out_dir / "yolo" / "labels" / other_split).glob("*.txt"))
    assert len(expected_labels) == 2
    assert len(other_labels) == 0


def test_false_positives_routed_to_hard_negatives(tmp_path: Path) -> None:
    corpus_path = tmp_path / "corpus.jsonl"
    rec = _minimal_record(
        "NASA-FP-CHECK_p1",
        doc_sha="a" * 64,
        drawing_number="NASA-FP-CHECK",
        detections=[
            {
                "rule_id": "TB-04",
                "class_id": 0,
                "label_quality": "TP",
                "xywh_center": [0.75, 0.85, 0.2, 0.1],
                "observed_text": "TITLE BLOCK",
            },
            {
                "rule_id": "MV-08",
                "class_id": 7,
                "label_quality": "FP",
                "xywh_center": [0.22, 0.35, 0.1, 0.05],
                "observed_text": "FALSE CALLOUT",
            },
        ],
    )
    corpus_path.write_text(json.dumps(rec) + "\n", encoding="utf-8")

    out_dir = tmp_path / "out"
    result = compile_active_learning_pack(corpus_path, out_dir, val_ratio=0.0)
    assert result["hard_negatives"] == 1
    assert result["summary"]["precision_pct"] == 50.0

    yolo_txt = (out_dir / "yolo" / "labels" / "train" / "NASA-FP-CHECK_p1.txt").read_text(
        encoding="utf-8"
    )
    lines = [ln for ln in yolo_txt.splitlines() if ln.strip()]
    assert len(lines) == 1
    assert lines[0].startswith("0 ")

    hn_rows = [
        json.loads(ln)
        for ln in (out_dir / "hard_negatives.jsonl").read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ]
    assert len(hn_rows) == 1
    assert hn_rows[0]["rule_id"] == "MV-08"


def test_anonymize_redacts_identifiers_and_skips_png(tmp_path: Path) -> None:
    corpus_dir = tmp_path / "corpus"
    corpus_dir.mkdir()
    rec = _minimal_record(
        "SECRET-PART-99_p1",
        doc_sha="b" * 64,
        drawing_number="SECRET-PART-99",
        detections=[],
    )
    (corpus_dir / "SECRET-PART-99_p1.json").write_text(json.dumps(rec), encoding="utf-8")
    (corpus_dir / "SECRET-PART-99_p1.png").write_bytes(b"\x89PNG\r\n\x1a\n")

    out_dir = tmp_path / "anon_out"
    result = compile_active_learning_pack(corpus_dir, out_dir, val_ratio=0.0, anonymize=True)
    assert result["yolo_images_train"] == 0
    sft_text = (out_dir / "sft" / "train.jsonl").read_text(encoding="utf-8")
    assert "SECRET-PART-99" not in sft_text
    assert redact_identifier("SECRET-PART-99") in sft_text


def test_compile_public_nasa_example(tmp_path: Path) -> None:
    assert NASA_SAMPLE.is_file()
    out_dir = tmp_path / "nasa_pack"
    result = compile_active_learning_pack(NASA_SAMPLE, out_dir, val_ratio=0.0)
    assert result["ok"] is True
    assert result["sft_train"] == 2
    assert (out_dir / "yolo" / "data.yaml").is_file()
    assert (out_dir / "rule_gap_roadmap.md").is_file()
    assert result["summary"]["total_bom_items"] == 14
    assert result["summary"]["precision_pct"] == 100.0
