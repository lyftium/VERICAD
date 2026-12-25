"""Clean-room gate: verifies zero private, partner, or internal markers exist in the repo.

Forbidden tokens are checked via truncated SHA-256 digests plus structural regexes so no
private strings are ever stored in the public repository.
"""

from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path

FORBIDDEN_HASH_PREFIXES: frozenset[str] = frozenset(
    [
        "36aa04f4333ebc94",
        "423d16ce8c066ceb",
        "b26a121b694127e5",
        "05dbe47dda2331c0",
        "ec13d55f3c22ba4e",
        "9931d5a73c0b3328",
        "1ae0ed609f9d4e7c",
        "9e04053fbb7d8f55",
        "dce1820a705e1367",
        "32bbc72396a7fe76",
        "272f103827124a5e",
        "4d9d948491469c1d",
        "a929cdacf5a9095c",
        "c3acedc125c1b166"
    ]
)

FORBIDDEN_METRIC_HASHES: frozenset[str] = frozenset(
    [
        "a7bf9b7db2ccd88d",
        "e6cba5572b74d2f2",
    ]
)

METRIC_CONTEXT_RE = re.compile(
    r"\b(?:map|map50|map@50|f1|score|precision|recall|accuracy|eval|detector|benchmark)\b",
    re.IGNORECASE,
)

STRUCTURAL_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("private_drawing_id", re.compile(r"\b(?:ECND\d+|D\d{6}(?:-\d+)?)\b")),
    ("private_model_tag", re.compile(r"\bft_v\d+\b", re.IGNORECASE)),
    (
        "internal_box_path",
        re.compile(
            r"(?:" + "/work" + "space/[a-z0-9_-]+|" + "/var/" + "tmp/de-)",
            re.IGNORECASE,
        ),
    ),
)

SKIP_DIRS: frozenset[str] = frozenset(
    {".git", "__pycache__", ".pytest_cache", ".mypy_cache", "dataset", "pdfs", "pngs"}
)
ALLOWED_SUFFIXES: frozenset[str] = frozenset(
    {".py", ".md", ".toml", ".yml", ".yaml", ".json", ".jsonl", ".txt", ""}
)
TOKEN_RE = re.compile(r"[A-Za-z0-9_./%-]+")


def scan_repo(root: Path) -> list[str]:
    hits: list[str] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.suffix.lower() not in ALLOWED_SUFFIXES and path.name != "Makefile":
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        rel = path.relative_to(root)
        for line_no, line in enumerate(text.splitlines(), start=1):
            for tok in TOKEN_RE.findall(line):
                norm = tok.strip(".,;:()[]{}\"'").lower()
                if not norm:
                    continue
                digest = hashlib.sha256(norm.encode("utf-8")).hexdigest()[:16]
                if digest in FORBIDDEN_HASH_PREFIXES:
                    hits.append(f"{rel}:{line_no}: forbidden_token_hash={digest}")
                elif digest in FORBIDDEN_METRIC_HASHES and METRIC_CONTEXT_RE.search(line):
                    hits.append(f"{rel}:{line_no}: forbidden_metric_hash={digest}")
            for pat_name, pat in STRUCTURAL_PATTERNS:
                if pat.search(line):
                    hits.append(f"{rel}:{line_no}: pattern={pat_name}")
    return hits


def main(argv: list[str] | None = None) -> int:
    root = Path(argv[0]) if argv else Path(__file__).resolve().parents[1]
    hits = scan_repo(root)
    if hits:
        for h in hits:
            print(f"CLEAN-ROOM FAIL: {h}", file=sys.stderr)
        print(f"Clean-room gate FAILED ({len(hits)} hit(s)).", file=sys.stderr)
        return 1
    print("Clean-room gate PASSED (0 hits).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
