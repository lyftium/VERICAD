"""Deterministic ASME Y14.5-2018 Feature Control Frame (FCF) syntax and datum checker.

This module never grants compliance sign-off: every result sets
``human_verified = False`` and ``recommendation_only = True``.
"""

from __future__ import annotations

import re
from typing import Any, Sequence

_SYMBOL_TO_KIND: dict[str, str] = {
    "⌖": "position",
    "⟂": "perpendicularity",
    "⊥": "perpendicularity",
    "∥": "parallelism",
    "⏥": "flatness",
    "○": "circularity",
    "⌭": "cylindricity",
    "⌒": "profile_line",
    "⌓": "profile_surface",
}

_FORM_CONTROLS = frozenset({"flatness", "circularity", "cylindricity"})
_TOLERANCE_RE = re.compile(r"^[Ø⌀]?\s*(\d+(?:\.\d+)?|\.\d+)$")
_DATUM_RE = re.compile(r"^([A-Z])(?:\(([MLPS])\))?$", re.IGNORECASE)


def validate_fcf(frame: str, *, declared_datums: Sequence[str] = ()) -> dict[str, Any]:
    """Validate a pipe-delimited Feature Control Frame without issuing sign-off."""
    raw = str(frame or "").strip()
    tokens = [tok.strip() for tok in raw.strip("[]").split("|") if tok.strip()]
    issues: list[str] = []

    if len(tokens) < 2:
        return {
            "ok": False,
            "frame": raw,
            "characteristic": None,
            "tolerance": None,
            "diameter_zone": False,
            "datums": [],
            "issues": ["Expected at least '| symbol | tolerance |'."],
            "human_verified": False,
            "recommendation_only": True,
        }

    symbol = tokens[0]
    characteristic = _SYMBOL_TO_KIND.get(symbol)
    if characteristic is None:
        issues.append(f"Unsupported geometric characteristic symbol: {symbol!r}.")

    tol_token = tokens[1]
    diameter_zone = tol_token.startswith(("Ø", "⌀"))
    tol_match = _TOLERANCE_RE.match(tol_token)
    tolerance: float | None = None
    if tol_match is None:
        issues.append(f"Invalid tolerance zone token: {tol_token!r}.")
    else:
        parsed_tol = float(tol_match.group(1))
        if parsed_tol <= 0.0:
            issues.append("Tolerance zone must be strictly positive.")
        else:
            tolerance = parsed_tol

    declared_set = {d.strip().upper() for d in declared_datums if d.strip()}
    parsed_datums: list[dict[str, str | None]] = []
    seen_letters: set[str] = set()

    for datum_token in tokens[2:]:
        match = _DATUM_RE.match(datum_token)
        if match is None:
            issues.append(f"Invalid datum reference syntax: {datum_token!r}.")
            continue
        letter = match.group(1).upper()
        modifier = match.group(2).upper() if match.group(2) else None
        if letter in seen_letters:
            issues.append(f"Duplicate datum reference: {letter}.")
        else:
            seen_letters.add(letter)
        if declared_set and letter not in declared_set:
            issues.append(
                f"Undeclared datum reference: {letter} "
                f"(declared: {', '.join(sorted(declared_set))})."
            )
        parsed_datums.append({"letter": letter, "modifier": modifier})

    if characteristic in _FORM_CONTROLS and parsed_datums:
        issues.append(
            f"Form control '{characteristic}' cannot reference datum features."
        )

    return {
        "ok": len(issues) == 0,
        "frame": raw,
        "characteristic": characteristic,
        "tolerance": tolerance,
        "diameter_zone": diameter_zone,
        "datums": parsed_datums,
        "issues": issues,
        "human_verified": False,
        "recommendation_only": True,
    }
