#!/usr/bin/env python3
"""Cold-start repository verification harness for VERICAD."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent

_SCAN_SUFFIXES = {".py", ".md", ".toml", ".yml", ".yaml", ".json", ".jsonl"}


def _check_agents_md() -> dict[str, Any]:
    agents_path = REPO_ROOT / "AGENTS.md"
    if not agents_path.is_file():
        return {"ok": False, "error": "AGENTS.md missing"}

    text = agents_path.read_text(encoding="utf-8")
    lines = text.splitlines()
    missing_paths: list[str] = []
    checked_paths: list[str] = []
    for token in re.findall(r"`([^`\n]+)`", text):
        candidate = token.strip().rstrip("/")
        if "/" not in candidate or candidate.startswith(("http://", "https://", "/")):
            continue
        if any(ch in candidate for ch in ("*", "{", "}", " ", "<", ">")):
            continue
        if (REPO_ROOT / candidate).exists():
            checked_paths.append(candidate)
        else:
            missing_paths.append(candidate)

    ok = len(lines) <= 80 and not missing_paths
    return {
        "ok": ok,
        "line_count": len(lines),
        "checked_paths": len(checked_paths),
        "missing_paths": missing_paths,
    }


def _check_docs_and_screenshots() -> dict[str, Any]:
    docs_to_check = [REPO_ROOT / "README.md", REPO_ROOT / "docs" / "CAD_AI_ARCHITECTURE.md"]
    broken_links: list[str] = []
    referenced_screenshots: set[str] = set()

    link_re = re.compile(r"!?\[[^\]]*\]\(([^)#?\s]+)\)")
    for doc in docs_to_check:
        if not doc.is_file():
            broken_links.append(str(doc.relative_to(REPO_ROOT)))
            continue
        content = doc.read_text(encoding="utf-8")
        for target in link_re.findall(content):
            if target.startswith(("http://", "https://", "mailto:")):
                continue
            resolved = (doc.parent / target).resolve()
            if not resolved.exists():
                broken_links.append(f"{doc.relative_to(REPO_ROOT)} -> {target}")
            elif resolved.parent == (REPO_ROOT / "docs" / "screenshots").resolve():
                referenced_screenshots.add(resolved.name)

    actual_screenshots = {
        p.name for p in (REPO_ROOT / "docs" / "screenshots").glob("*.png") if p.is_file()
    }
    orphaned_screenshots = sorted(actual_screenshots - referenced_screenshots)
    ok = not broken_links and not orphaned_screenshots and len(actual_screenshots) > 0
    return {
        "ok": ok,
        "broken_links": broken_links,
        "screenshots_verified": sorted(referenced_screenshots),
        "orphaned_screenshots": orphaned_screenshots,
    }


def _check_privacy() -> dict[str, Any]:
    """Privacy check delegated to the hash-based clean-room gate (working tree).

    The gate stores markers only as salted hashes, so this verifier no longer
    carries any identifier list. Output lists paths and opaque marker ids only.
    """
    import subprocess
    import sys

    gate = Path(__file__).resolve().parent / "clean_room_gate.py"
    proc = subprocess.run(
        [sys.executable, str(gate), "--repo", str(REPO_ROOT)],
        capture_output=True,
        text=True,
    )
    hits = [line for line in proc.stdout.splitlines() if line.startswith("FAIL ")]
    # Editorial rule kept from the previous verifier (not a confidential marker).
    for path in sorted(REPO_ROOT.rglob("*")):
        if path.is_file() and ".git" not in path.parts and path.suffix.lower() in {
            ".html", ".md", ".txt", ".xml", ".yml", ".yaml", ".py", ".toml", ".json", ".jsonl", ".svg",
        }:
            if "fail-" + "closed" in path.read_text(encoding="utf-8", errors="ignore").lower():
                hits.append(f"{path.relative_to(REPO_ROOT)} (editorial rule)")
    if proc.returncode not in (0, 1):
        hits.append(f"clean-room gate error (exit {proc.returncode})")
    return {"ok": proc.returncode == 0 and not hits, "matches": hits}


def _run_compiler_e2e() -> dict[str, Any]:
    sample = REPO_ROOT / "examples" / "nasa_gsfc_active_learning_sample.json"
    if not sample.is_file():
        return {"ok": False, "error": "NASA sample missing"}

    sample_obj = json.loads(sample.read_text(encoding="utf-8"))
    raw_dn = str(sample_obj["drawing_number"])
    raw_sid = str(sample_obj["sample_id"])

    env = dict(os.environ)
    src_path = str(REPO_ROOT / "src")
    env["PYTHONPATH"] = f"{src_path}{os.pathsep}{env['PYTHONPATH']}" if env.get("PYTHONPATH") else src_path

    with tempfile.TemporaryDirectory() as tmp:
        raw_out = Path(tmp) / "raw_pack"
        raw_proc = subprocess.run(
            [
                sys.executable,
                "-m",
                "vericad_active_learning.cli",
                "--input",
                str(sample),
                "--out",
                str(raw_out),
                "--val-ratio",
                "0.0",
            ],
            cwd=str(REPO_ROOT),
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        if raw_proc.returncode != 0:
            return {"ok": False, "stage": "raw", "stderr": raw_proc.stderr}
        raw_res = json.loads(raw_proc.stdout)

        anon_out = Path(tmp) / "anon_pack"
        anon_proc = subprocess.run(
            [
                sys.executable,
                "-m",
                "vericad_active_learning.cli",
                "--input",
                str(sample),
                "--out",
                str(anon_out),
                "--val-ratio",
                "0.0",
                "--anonymize",
            ],
            cwd=str(REPO_ROOT),
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        if anon_proc.returncode != 0:
            return {"ok": False, "stage": "anonymize", "stderr": anon_proc.stderr}
        anon_res = json.loads(anon_proc.stdout)

        sft_anon = (anon_out / "sft" / "train.jsonl").read_text(encoding="utf-8")
        hn_anon = (anon_out / "hard_negatives.jsonl").read_text(encoding="utf-8")
        leak_found = (
            raw_dn in sft_anon
            or raw_sid in sft_anon
            or raw_dn in hn_anon
            or raw_sid in hn_anon
        )
        raw_ok = (
            raw_res.get("ok") is True
            and (raw_out / "yolo" / "data.yaml").is_file()
            and (raw_out / "sft" / "train.jsonl").is_file()
            and (raw_out / "rule_gap_roadmap.md").is_file()
            and raw_res.get("sft_train") == 2
            and raw_res.get("summary", {}).get("total_bom_items") == 14
            and raw_res.get("summary", {}).get("precision_pct") == 100.0
        )
        anon_ok = (
            anon_res.get("ok") is True
            and anon_res.get("yolo_images_train") == 0
            and anon_res.get("yolo_images_val") == 0
            and not leak_found
        )
        return {
            "ok": raw_ok and anon_ok,
            "raw_sft_train": raw_res.get("sft_train"),
            "raw_precision_pct": raw_res.get("summary", {}).get("precision_pct"),
            "raw_bom_items": raw_res.get("summary", {}).get("total_bom_items"),
            "anon_images_copied": anon_res.get("yolo_images_train", 0) + anon_res.get("yolo_images_val", 0),
            "anon_leak_found": leak_found,
        }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run cold-start verification checks on VERICAD.")
    parser.add_argument("--out", type=Path, default=Path("/tmp/vericad_repo_proof"))
    args = parser.parse_args(argv)

    checks = {
        "agents_md": _check_agents_md(),
        "docs_and_screenshots": _check_docs_and_screenshots(),
        "privacy": _check_privacy(),
        "compiler_e2e": _run_compiler_e2e(),
    }
    report = {"ok": all(bool(item.get("ok")) for item in checks.values()), "checks": checks}

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
