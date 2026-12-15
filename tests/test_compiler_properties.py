"""Hypothesis property-based tests for the VERICAD active-learning compiler."""

from __future__ import annotations

import json
from pathlib import Path
import re
import tempfile

from hypothesis import given, settings, strategies as st

from vericad_active_learning import (
    assign_leak_free_split,
    compile_active_learning_pack,
    redact_identifier,
)

_SAFE_ALNUM_ID = st.text(
    alphabet="ABCDEFGHJKLMNPQRSTUVWXYZ0123456789-",
    min_size=6,
    max_size=14,
).filter(lambda s: s[0].isalnum() and s[-1].isalnum() and not s.startswith(("ANON-", "SAMPLE-")))

_COORD = st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False)


def _make_record(
    sample_id: str,
    *,
    doc_sha: str,
    drawing_number: str,
    detections: list[dict[str, object]],
    tb_drawing_number: str | None = None,
) -> dict[str, object]:
    tb_dn = tb_drawing_number if tb_drawing_number is not None else drawing_number
    return {
        "schema": "vericad.training_sample.v1",
        "sample_id": sample_id,
        "document_sha256": doc_sha,
        "drawing_number": drawing_number,
        "title_block": {"drawing_number": tb_dn, "cad_system": "CATIA V5"},
        "yolo_detections": detections,
        "sft_instruction_pairs": [
            {
                "prompt": f"Check drawing {drawing_number} sample {sample_id} title {tb_dn}",
                "completion": f"Verified {drawing_number} ({tb_dn}) on {sample_id}",
                "source_rule_id": "TB-04",
                "human_verified": True,
            }
        ],
        "rule_gap_telemetry": {"insufficient_proof_rules": [], "manual_review_rules": []},
        "stats": {
            "n_tp": sum(1 for d in detections if d.get("label_quality") == "TP"),
            "n_fp": sum(1 for d in detections if d.get("label_quality") == "FP"),
            "n_yolo_labels": len(detections),
            "n_sft_pairs": 1,
            "n_remarks": 0,
            "n_bom_items": 1,
        },
    }


@settings(max_examples=40, deadline=None)
@given(
    group_specs=st.lists(
        st.tuples(
            st.text(alphabet="0123456789abcdef", min_size=16, max_size=16),
            st.integers(min_value=1, max_value=3),
        ),
        min_size=2,
        max_size=5,
        unique_by=lambda item: item[0],
    ),
    val_ratio=st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False),
)
def test_multisheet_splits_never_leak_across_train_and_val(
    group_specs: list[tuple[str, int]],
    val_ratio: float,
) -> None:
    """Sheets sharing ``document_sha256`` always land in the same split."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        corpus_dir = root / "corpus"
        corpus_dir.mkdir()

        expected_splits: dict[str, set[str]] = {}
        for g_idx, (sha_prefix, sheet_count) in enumerate(group_specs):
            doc_sha = sha_prefix.ljust(64, "0")
            dn = f"DWG-{g_idx:03d}"
            split = assign_leak_free_split(doc_sha, val_ratio=val_ratio)
            expected_splits.setdefault(split, set())
            for page in range(1, sheet_count + 1):
                sid = f"{dn}_p{page}"
                expected_splits[split].add(sid)
                rec = _make_record(
                    sid,
                    doc_sha=doc_sha,
                    drawing_number=dn,
                    detections=[
                        {
                            "rule_id": "TB-04",
                            "class_id": 0,
                            "label_quality": "TP",
                            "xywh_center": [0.5, 0.5, 0.2, 0.1],
                            "observed_text": dn,
                        }
                    ],
                )
                (corpus_dir / f"{sid}.json").write_text(json.dumps(rec), encoding="utf-8")

        out_dir = root / "compiled"
        compile_active_learning_pack(corpus_dir, out_dir, val_ratio=val_ratio)

        train_groups: set[str] = set()
        val_groups: set[str] = set()
        for split, bucket in (("train", train_groups), ("val", val_groups)):
            for line in (out_dir / "sft" / f"{split}.jsonl").read_text(encoding="utf-8").splitlines():
                if line.strip():
                    bucket.add(json.loads(line)["metadata"]["drawing_group"])
            actual_labels = {
                p.stem for p in (out_dir / "yolo" / "labels" / split).glob("*.txt")
            }
            assert actual_labels == expected_splits.get(split, set())

        assert train_groups.isdisjoint(val_groups)


@settings(max_examples=40, deadline=None)
@given(
    qualities=st.lists(st.sampled_from(["TP", "FP"]), min_size=1, max_size=8),
    coords=st.lists(
        st.tuples(_COORD, _COORD, _COORD, _COORD),
        min_size=8,
        max_size=8,
    ),
)
def test_false_positives_never_enter_positive_yolo_labels_even_with_stale_txt(
    qualities: list[str],
    coords: list[tuple[float, float, float, float]],
) -> None:
    """FP detections route strictly to ``hard_negatives.jsonl`` and never positive labels."""
    detections = [
        {
            "rule_id": f"RULE-{idx}",
            "class_id": idx % 8,
            "label_quality": q,
            "xywh_center": [c[0], c[1], c[2], c[3]],
            "observed_text": f"OBS-{idx}",
        }
        for idx, (q, c) in enumerate(zip(qualities, coords))
    ]
    n_tp = sum(1 for q in qualities if q == "TP")
    n_fp = sum(1 for q in qualities if q == "FP")

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        corpus_dir = root / "corpus"
        corpus_dir.mkdir()
        sid = "DWG-FP_p1"
        rec = _make_record(sid, doc_sha="a" * 64, drawing_number="DWG-FP", detections=detections)
        (corpus_dir / f"{sid}.json").write_text(json.dumps(rec), encoding="utf-8")
        # Plant a legacy fallback file to prove 100%-FP lists do NOT fall back to it.
        (corpus_dir / f"{sid}.yolo.txt").write_text("0 0.5 0.5 0.1 0.1\n", encoding="utf-8")

        out_dir = root / "out"
        result = compile_active_learning_pack(corpus_dir, out_dir, val_ratio=0.0)
        assert result["hard_negatives"] == n_fp

        label_file = out_dir / "yolo" / "labels" / "train" / f"{sid}.txt"
        if n_tp == 0:
            assert not label_file.exists()
        else:
            lines = [ln for ln in label_file.read_text(encoding="utf-8").splitlines() if ln.strip()]
            assert len(lines) == n_tp


@settings(max_examples=35, deadline=None)
@given(
    drawing_number=_SAFE_ALNUM_ID,
    sample_id=_SAFE_ALNUM_ID,
    tb_drawing_number=_SAFE_ALNUM_ID,
)
def test_anonymize_eliminates_raw_identifiers_and_images(
    drawing_number: str,
    sample_id: str,
    tb_drawing_number: str,
) -> None:
    """``anonymize=True`` leaves zero raw IDs in outputs and copies zero PNGs."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        corpus_dir = root / "corpus"
        corpus_dir.mkdir()
        rec = _make_record(
            sample_id,
            doc_sha="c" * 64,
            drawing_number=drawing_number,
            tb_drawing_number=tb_drawing_number,
            detections=[
                {
                    "rule_id": "TB-04",
                    "class_id": 0,
                    "label_quality": "FP",
                    "xywh_center": [0.5, 0.5, 0.2, 0.1],
                    "observed_text": f"{drawing_number} / {sample_id}",
                }
            ],
        )
        (corpus_dir / f"{sample_id}.json").write_text(json.dumps(rec), encoding="utf-8")
        (corpus_dir / f"{sample_id}.png").write_bytes(b"\x89PNG\r\n\x1a\n")

        out_dir = root / "anon"
        result = compile_active_learning_pack(corpus_dir, out_dir, val_ratio=0.0, anonymize=True)
        assert result["yolo_images_train"] == 0
        assert result["yolo_images_val"] == 0
        assert not list((out_dir / "yolo" / "images").rglob("*.png"))

        for artifact in (
            out_dir / "sft" / "train.jsonl",
            out_dir / "sft" / "val.jsonl",
            out_dir / "hard_negatives.jsonl",
            out_dir / "rule_gap_roadmap.md",
        ):
            text = artifact.read_text(encoding="utf-8")
            assert drawing_number not in text
            assert sample_id not in text
            assert tb_drawing_number not in text


@given(key=st.text(min_size=1, max_size=64))
def test_split_boundaries_and_redaction_format(key: str) -> None:
    """Boundary val ratios and deterministic redaction format always hold."""
    assert assign_leak_free_split(key, val_ratio=0.0) == "train"
    assert assign_leak_free_split(key, val_ratio=1.0) == "val"
    assert assign_leak_free_split(key, val_ratio=0.2) == assign_leak_free_split(key, val_ratio=0.2)
    redacted = redact_identifier(key.strip() or "X")
    assert re.fullmatch(r"ANON-[0-9A-F]{8}", redacted) is not None
