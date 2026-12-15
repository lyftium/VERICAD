"""Leak-free Ultralytics YOLO, ChatML SFT, hard-negative, and roadmap compiler."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import statistics
from typing import Any, TypeGuard

YOLO_CLASS_MAP: dict[str, int] = {
    "title_block": 0,
    "revision_block": 1,
    "bom_table": 2,
    "balloon": 3,
    "dimension": 4,
    "gdt_fcf": 5,
    "note_block": 6,
    "hole_callout": 7,
}

_SAFE_ID_RE = re.compile(r"[^A-Za-z0-9_.-]+")


def redact_identifier(value: Any, *, prefix: str = "ANON-") -> str:
    """Return a deterministic SHA-256 pseudonym for sensitive CAD identifiers."""
    text = str(value or "").strip()
    if not text:
        return ""
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:8].upper()
    return f"{prefix}{digest}"


def assign_leak_free_split(group_key: str, val_ratio: float = 0.2) -> str:
    """Deterministically map a drawing group key to ``train`` or ``val``.

    All sheets sharing the same ``document_sha256`` or ``drawing_number`` hash to
    the same split, preventing cross-sheet leakage into validation metrics.
    """
    clamped = max(0.0, min(1.0, float(val_ratio)))
    if clamped <= 0.0:
        return "train"
    if clamped >= 1.0:
        return "val"
    bucket = int(hashlib.sha256(group_key.encode("utf-8")).hexdigest()[:8], 16) % 100
    return "val" if bucket < int(round(clamped * 100)) else "train"


def _load_records(input_path: Path) -> tuple[list[dict[str, Any]], Path]:
    resolved = input_path.resolve()
    records: list[dict[str, Any]] = []
    if resolved.is_file():
        asset_root = resolved.parent
        raw_text = resolved.read_text(encoding="utf-8")
        if resolved.suffix.lower() == ".json":
            obj = json.loads(raw_text)
            if isinstance(obj, list):
                records.extend(r for r in obj if isinstance(r, dict))
            elif isinstance(obj, dict):
                records.append(obj)
        else:
            for line in raw_text.splitlines():
                if line.strip():
                    obj = json.loads(line)
                    if isinstance(obj, dict):
                        records.append(obj)
        return records, asset_root

    if resolved.is_dir():
        corpus_jsonl = resolved / "corpus.jsonl"
        if corpus_jsonl.is_file():
            for line in corpus_jsonl.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    obj = json.loads(line)
                    if isinstance(obj, dict):
                        records.append(obj)
        else:
            for json_file in sorted(resolved.glob("*.json")):
                obj = json.loads(json_file.read_text(encoding="utf-8"))
                if isinstance(obj, dict):
                    records.append(obj)
        return records, resolved

    raise FileNotFoundError(f"Input path does not exist: {input_path}")


def summarize_corpus(records: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """Compute aggregate TP/FP precision, SFT counts, CAD systems, and rule gaps."""
    drawings: set[str] = set()
    gap_counts: Counter[str] = Counter()
    fp_counts: Counter[str] = Counter()
    cad_counts: Counter[str] = Counter()

    total_samples = 0
    total_tp = 0
    total_fp = 0
    total_yolo_boxes = 0
    total_sft_pairs = 0
    total_remarks = 0
    total_bom_items = 0

    for rec in records:
        if not isinstance(rec, Mapping):
            continue
        total_samples += 1
        dn = str(rec.get("drawing_number") or rec.get("document_sha256") or rec.get("sample_id") or "")
        if dn:
            drawings.add(dn)
        raw_stats = rec.get("stats")
        stats: Mapping[str, Any] = raw_stats if isinstance(raw_stats, Mapping) else {}
        total_tp += int(stats.get("n_tp") or 0)
        total_fp += int(stats.get("n_fp") or 0)
        total_yolo_boxes += int(stats.get("n_yolo_labels") or 0)
        total_sft_pairs += int(stats.get("n_sft_pairs") or 0)
        total_remarks += int(stats.get("n_remarks") or 0)
        total_bom_items += int(stats.get("n_bom_items") or 0)

        gap = rec.get("rule_gap_telemetry")
        if isinstance(gap, Mapping):
            for rule_id in gap.get("insufficient_proof_rules") or []:
                gap_counts[str(rule_id)] += 1
            for rule_id in gap.get("manual_review_rules") or []:
                gap_counts[str(rule_id)] += 1

        fp_source = rec.get("hard_negatives") or [
            det
            for det in (rec.get("yolo_detections") or [])
            if isinstance(det, Mapping) and str(det.get("label_quality") or "").upper() == "FP"
        ]
        for hn in fp_source:
            if isinstance(hn, Mapping) and hn.get("rule_id"):
                fp_counts[str(hn["rule_id"])] += 1

        tb = rec.get("title_block")
        if isinstance(tb, Mapping):
            cad = str(tb.get("cad_system") or "").strip()
            if cad:
                cad_counts[cad] += 1

    verified = total_tp + total_fp
    precision_pct = round(100.0 * total_tp / verified, 1) if verified > 0 else None
    return {
        "total_samples": total_samples,
        "unique_drawings": len(drawings),
        "total_tp": total_tp,
        "total_fp": total_fp,
        "precision_pct": precision_pct,
        "total_yolo_boxes": total_yolo_boxes,
        "total_sft_pairs": total_sft_pairs,
        "total_remarks": total_remarks,
        "total_bom_items": total_bom_items,
        "top_rule_gaps": [{"rule_id": r, "count": n} for r, n in gap_counts.most_common(10)],
        "top_fp_rules": [{"rule_id": r, "count": n} for r, n in fp_counts.most_common(5)],
        "cad_systems": dict(cad_counts.most_common()),
    }


def _valid_xywh(xywh: Any) -> TypeGuard[list[int | float]]:
    """Return True if *xywh* contains 4 finite normalized floats in [0.0, 1.0]."""
    if not isinstance(xywh, list) or len(xywh) != 4:
        return False
    for val in xywh:
        if isinstance(val, bool) or not isinstance(val, (int, float)):
            return False
        fval = float(val)
        if not math.isfinite(fval) or fval < 0.0 or fval > 1.0:
            return False
    return True


def _positive_yolo_and_fp(
    rec: Mapping[str, Any],
) -> tuple[list[str], list[dict[str, Any]], bool]:
    """Filter out ``FP`` detections from positive YOLO labels into hard negatives."""
    detections = rec.get("yolo_detections")
    if isinstance(detections, list) and detections:
        pos_lines: list[str] = []
        fp_items: list[dict[str, Any]] = []
        for det in detections:
            if not isinstance(det, Mapping):
                continue
            cls_id = det.get("class_id")
            xywh = det.get("xywh_center")
            if (
                isinstance(cls_id, bool)
                or not isinstance(cls_id, int)
                or cls_id < 0
                or not _valid_xywh(xywh)
            ):
                continue
            if str(det.get("label_quality") or "").upper() == "FP":
                fp_items.append(dict(det))
            else:
                pos_lines.append(
                    f"{cls_id} {float(xywh[0])} {float(xywh[1])} {float(xywh[2])} {float(xywh[3])}"
                )
        return pos_lines, fp_items, True

    fallback_lines = [str(line) for line in (rec.get("yolo_txt_labels") or []) if str(line).strip()]
    fallback_fp = [
        dict(item) for item in (rec.get("hard_negatives") or []) if isinstance(item, Mapping)
    ]
    return fallback_lines, fallback_fp, False


def compile_active_learning_pack(
    input_path: Path,
    out_dir: Path,
    *,
    val_ratio: float = 0.2,
    anonymize: bool = False,
) -> dict[str, Any]:
    """Compile VERICAD feedback records into YOLO, ChatML SFT, and roadmap outputs."""
    records, asset_root = _load_records(Path(input_path))
    summary = summarize_corpus(records)

    out_root = Path(out_dir).resolve()
    yolo_dir = out_root / "yolo"
    sft_dir = out_root / "sft"
    for split in ("train", "val"):
        (yolo_dir / "images" / split).mkdir(parents=True, exist_ok=True)
        (yolo_dir / "labels" / split).mkdir(parents=True, exist_ok=True)
    sft_dir.mkdir(parents=True, exist_ok=True)

    names_lines = "\n".join(
        f"  {idx}: {label}" for label, idx in sorted(YOLO_CLASS_MAP.items(), key=lambda kv: kv[1])
    )
    data_yaml = (
        f"path: {yolo_dir}\n"
        "train: images/train\n"
        "val: images/val\n"
        f"nc: {len(YOLO_CLASS_MAP)}\n"
        "names:\n"
        f"{names_lines}\n"
    )
    yolo_yaml_path = yolo_dir / "data.yaml"
    yolo_yaml_path.write_text(data_yaml, encoding="utf-8")

    sft_splits: dict[str, list[str]] = {"train": [], "val": []}
    hard_neg_lines: list[str] = []
    yolo_images: dict[str, int] = {"train": 0, "val": 0}
    yolo_labels: dict[str, int] = {"train": 0, "val": 0}
    durations: list[float] = []

    for idx, rec in enumerate(records):
        raw_sid = str(rec.get("sample_id") or f"sample_{idx}").strip()
        safe_sid = _SAFE_ID_RE.sub("_", raw_sid).strip("_") or f"sample_{idx}"
        out_sid = redact_identifier(safe_sid, prefix="SAMPLE-") if anonymize else safe_sid

        group_key = str(rec.get("document_sha256") or rec.get("drawing_number") or safe_sid)
        split = assign_leak_free_split(group_key, val_ratio=val_ratio)

        raw_dn = str(rec.get("drawing_number") or "").strip()
        out_dn = redact_identifier(raw_dn) if (anonymize and raw_dn) else raw_dn
        tb = rec.get("title_block")
        tb_dn = str(tb.get("drawing_number") or "").strip() if isinstance(tb, Mapping) else ""

        eng = rec.get("engineer_telemetry")
        if isinstance(eng, Mapping):
            dur = eng.get("session_duration_s")
            if isinstance(dur, (int, float)) and not isinstance(dur, bool) and dur >= 0:
                durations.append(float(dur))

        pos_lines, fp_items, has_explicit_detections = _positive_yolo_and_fp(rec)
        if not anonymize:
            png_src = asset_root / f"{raw_sid}.png"
            if png_src.is_file():
                shutil.copy2(png_src, yolo_dir / "images" / split / f"{out_sid}.png")
                yolo_images[split] += 1

        txt_src = asset_root / f"{raw_sid}.yolo.txt"
        if pos_lines:
            (yolo_dir / "labels" / split / f"{out_sid}.txt").write_text(
                "\n".join(pos_lines) + "\n", encoding="utf-8"
            )
            yolo_labels[split] += 1
        elif not has_explicit_detections and txt_src.is_file():
            shutil.copy2(txt_src, yolo_dir / "labels" / split / f"{out_sid}.txt")
            yolo_labels[split] += 1

        redact_pairs: list[tuple[str, str]] = []
        if anonymize:
            candidates: dict[str, str] = {}
            if raw_sid and raw_sid != out_sid:
                candidates[raw_sid] = out_sid
            if safe_sid and safe_sid != out_sid:
                candidates[safe_sid] = out_sid
            if raw_dn and out_dn:
                candidates[raw_dn] = out_dn
            if tb_dn:
                candidates[tb_dn] = out_dn if tb_dn == raw_dn and out_dn else redact_identifier(tb_dn)
            redact_pairs = sorted(candidates.items(), key=lambda kv: len(kv[0]), reverse=True)

        for pair in rec.get("sft_instruction_pairs") or []:
            if not isinstance(pair, Mapping):
                continue
            prompt = str(pair.get("prompt") or "")
            completion = str(pair.get("completion") or "")
            for secret, replacement in redact_pairs:
                prompt = prompt.replace(secret, replacement)
                completion = completion.replace(secret, replacement)
            chat_row = {
                "messages": [
                    {
                        "role": "system",
                        "content": "You are VERICAD, a mechanical & aerospace drawing verification assistant.",
                    },
                    {"role": "user", "content": prompt},
                    {"role": "assistant", "content": completion},
                ],
                "metadata": {
                    "sample_id": out_sid,
                    "drawing_group": out_dn or out_sid,
                    "rule_id": str(pair.get("source_rule_id") or ""),
                    "human_verified": bool(pair.get("human_verified")),
                    "split": split,
                },
            }
            sft_splits[split].append(json.dumps(chat_row, ensure_ascii=False))

        for hn in fp_items:
            hard_neg_lines.append(
                json.dumps(
                    {
                        "sample_id": out_sid,
                        "drawing_number": out_dn,
                        "rule_id": hn.get("rule_id"),
                        "class_id": hn.get("class_id"),
                        "xywh_center": hn.get("xywh_center"),
                        "observed_text": "" if anonymize else hn.get("observed_text"),
                    },
                    ensure_ascii=False,
                )
            )

    (sft_dir / "train.jsonl").write_text(
        "\n".join(sft_splits["train"]) + ("\n" if sft_splits["train"] else ""),
        encoding="utf-8",
    )
    (sft_dir / "val.jsonl").write_text(
        "\n".join(sft_splits["val"]) + ("\n" if sft_splits["val"] else ""),
        encoding="utf-8",
    )
    hard_neg_path = out_root / "hard_negatives.jsonl"
    hard_neg_path.write_text(
        "\n".join(hard_neg_lines) + ("\n" if hard_neg_lines else ""),
        encoding="utf-8",
    )

    med_dur = f"{round(statistics.median(durations), 1)} s" if durations else "—"
    prec_str = f"{summary['precision_pct']} %" if summary.get("precision_pct") is not None else "—"
    roadmap_lines = [
        "# VERICAD — Rule-Gap & Field-Accuracy Roadmap",
        "",
        f"- **Generated (UTC):** {datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}",
        f"- **Corpus Samples / Unique Drawings:** {summary['total_samples']} / {summary['unique_drawings']}",
        f"- **Field Precision (TP / (TP + FP)):** {prec_str} ({summary['total_tp']} TP, {summary['total_fp']} FP)",
        f"- **Median Review Duration:** {med_dur}",
        f"- **YOLO Label Files (train / val):** {yolo_labels['train']} / {yolo_labels['val']}",
        f"- **SFT ChatML Pairs (train / val):** {len(sft_splits['train'])} / {len(sft_splits['val'])}",
        f"- **Hard Negatives Extracted:** {len(hard_neg_lines)}",
        "",
        "## Top 10 Rule Gaps (`Preuve insuffisante` / `Revue manuelle`)",
    ]
    for item in summary["top_rule_gaps"]:
        roadmap_lines.append(f"- `{item['rule_id']}` — {item['count']} occurrence(s)")
    if not summary["top_rule_gaps"]:
        roadmap_lines.append("- _None recorded._")

    roadmap_lines.extend(["", "## Top 5 False-Positive Rules (`Mauvaise zone`)"])
    for item in summary["top_fp_rules"]:
        roadmap_lines.append(f"- `{item['rule_id']}` — {item['count']} rejection(s)")
    if not summary["top_fp_rules"]:
        roadmap_lines.append("- _None recorded._")

    roadmap_path = out_root / "rule_gap_roadmap.md"
    roadmap_path.write_text("\n".join(roadmap_lines) + "\n", encoding="utf-8")

    return {
        "ok": True,
        "out_dir": str(out_root),
        "yolo_data_yaml": str(yolo_yaml_path),
        "yolo_images_train": yolo_images["train"],
        "yolo_images_val": yolo_images["val"],
        "yolo_labels_train": yolo_labels["train"],
        "yolo_labels_val": yolo_labels["val"],
        "sft_train": len(sft_splits["train"]),
        "sft_val": len(sft_splits["val"]),
        "hard_negatives": len(hard_neg_lines),
        "roadmap_md": str(roadmap_path),
        "summary": summary,
    }
