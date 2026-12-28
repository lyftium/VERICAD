"""Pure-Python ASCII DXF DIMENSION/TOLERANCE and DimFake override auditor.

Zero external dependencies. Reads ``DIMENSION``, ``TOLERANCE``, ``TEXT``, and
``MTEXT`` entities from ASCII DXF ``ENTITIES`` sections, flags overridden
``DIMENSION`` text values that disagree with the geometric measurement (group 42),
decodes AutoCAD/CATIA GDT font sequences in ``TOLERANCE`` entities, and validates
each decoded Feature Control Frame against ``vericad_checks.gdt_fcf.validate_fcf``.
"""

from __future__ import annotations

import re
from typing import Any

from vericad_checks.gdt_fcf import validate_fcf

_GDT_MAP: dict[str, str] = {
    "j": "⌖",
    "c": "⏥",
    "b": "⊥",
    "f": "∥",
    "r": "◎",
    "d": "⌒",
    "e": "⌭",
    "u": "⏢",
    "h": "↗",
    "t": "⌰",
    "n": "Ø",
    "m": "(M)",
    "l": "(L)",
    "p": "(P)",
}
_FGDT_RE = re.compile(r"\{\\F[^;]*;([A-Za-z])\}", re.IGNORECASE)
_MTEXT_WRAP_RE = re.compile(r"\\[A-Za-z][^;]*;")
_NUM_RE = re.compile(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)")
_DATUM_TEXT_RE = re.compile(r"\bDATUM\s+([A-Z])\b", re.IGNORECASE)


def decode_dxf_gdt_string(raw: str) -> str:
    """Decode AutoCAD/CATIA DXF ``TOLERANCE`` font tokens into a canonical FCF string."""
    txt = _FGDT_RE.sub(lambda m: _GDT_MAP.get(m.group(1).lower(), m.group(1)), raw)
    txt = txt.replace("{", "").replace("}", "")
    txt = _MTEXT_WRAP_RE.sub("", txt)
    txt = txt.replace("%%v", " | ").replace("%%V", " | ")
    txt = txt.replace("%%c", "Ø").replace("%%C", "Ø").replace("%%p", "±").replace("%%P", "±")
    parts = [p.strip() for p in txt.split("|") if p.strip()]
    if not parts:
        return ""
    return "| " + " | ".join(parts) + " |"


def _iter_dxf_pairs(dxf_text: str) -> list[tuple[int, str]]:
    lines = [ln.rstrip("\r") for ln in dxf_text.splitlines()]
    pairs: list[tuple[int, str]] = []
    idx = 0
    while idx + 1 < len(lines):
        raw_code = lines[idx].strip()
        val = lines[idx + 1].strip()
        idx += 2
        try:
            code = int(raw_code)
        except ValueError:
            continue
        pairs.append((code, val))
    return pairs


def _extract_entities(dxf_text: str) -> list[tuple[str, dict[int, list[str]]]]:
    pairs = _iter_dxf_pairs(dxf_text)
    in_entities = False
    entities: list[tuple[str, dict[int, list[str]]]] = []
    cur_type: str | None = None
    cur_fields: dict[int, list[str]] = {}

    def _flush() -> None:
        nonlocal cur_type, cur_fields
        if cur_type is not None:
            entities.append((cur_type, cur_fields))
        cur_type = None
        cur_fields = {}

    i = 0
    while i < len(pairs):
        code, val = pairs[i]
        if code == 0 and val.upper() == "SECTION" and i + 1 < len(pairs) and pairs[i + 1][0] == 2:
            in_entities = pairs[i + 1][1].upper() == "ENTITIES"
            i += 2
            continue
        if in_entities and code == 0:
            _flush()
            if val.upper() == "ENDSEC":
                in_entities = False
            else:
                cur_type = val.upper()
                cur_fields = {}
        elif in_entities and cur_type is not None:
            cur_fields.setdefault(code, []).append(val)
        i += 1
    _flush()
    return entities


def _discover_datums(entities: list[tuple[str, dict[int, list[str]]]]) -> tuple[str, ...]:
    found: list[str] = []
    for etype, fields in entities:
        if etype not in {"TEXT", "MTEXT"}:
            continue
        text = " ".join(fields.get(1, []))
        for match in _DATUM_TEXT_RE.finditer(text):
            letter = match.group(1).upper()
            if letter not in found:
                found.append(letter)
    return tuple(found)


def audit_dxf_text(
    dxf_text: str,
    *,
    declared_datums: tuple[str, ...] | None = None,
    fake_dim_tol: float = 1e-3,
) -> dict[str, Any]:
    """Audit ASCII DXF ``DIMENSION`` overrides (DimFake) and ``TOLERANCE`` GD&T frames."""
    entities = _extract_entities(dxf_text)
    datums = declared_datums if declared_datums is not None else _discover_datums(entities)

    dimensions: list[dict[str, Any]] = []
    tolerances: list[dict[str, Any]] = []
    findings: list[dict[str, Any]] = []

    for idx, (etype, fields) in enumerate(entities):
        handle = (fields.get(5) or [f"E{idx}"])[0]
        layer = (fields.get(8) or ["0"])[0]
        if etype == "DIMENSION":
            override_raw = (fields.get(1) or [""])[0].strip()
            actual_val: float | None = None
            raw_42 = (fields.get(42) or [""])[0].strip()
            if raw_42:
                try:
                    actual_val = float(raw_42)
                except ValueError:
                    actual_val = None
            status = "OK"
            if override_raw and "<>" not in override_raw:
                nm = _NUM_RE.search(override_raw.replace(",", "."))
                if nm is not None and actual_val is not None:
                    override_num = float(nm.group(0))
                    if abs(override_num - actual_val) > fake_dim_tol:
                        status = "DXF_FAKE_DIM"
                        findings.append(
                            {
                                "code": "DXF_FAKE_DIM",
                                "severity": "high",
                                "entity": handle,
                                "layer": layer,
                                "message": (
                                    f"Dimension {handle} overrides measured {actual_val:g} "
                                    f"with '{override_raw}' (delta={override_num - actual_val:+g})."
                                ),
                            }
                        )
                else:
                    status = "DXF_TEXT_OVERRIDE"
                    findings.append(
                        {
                            "code": "DXF_TEXT_OVERRIDE",
                            "severity": "medium",
                            "entity": handle,
                            "layer": layer,
                            "message": f"Dimension {handle} replaces associative '<>' with '{override_raw}'.",
                        }
                    )
            dimensions.append(
                {
                    "handle": handle,
                    "layer": layer,
                    "actual_value": actual_val,
                    "override_text": override_raw,
                    "status": status,
                }
            )
        elif etype == "TOLERANCE":
            raw_gdt = " ".join(fields.get(1, []))
            decoded = decode_dxf_gdt_string(raw_gdt)
            check = validate_fcf(decoded, declared_datums=datums)
            if not check["ok"]:
                findings.append(
                    {
                        "code": "DXF_GDT_ISSUE",
                        "severity": "high",
                        "entity": handle,
                        "layer": layer,
                        "message": f"Tolerance {handle} ({decoded}): " + "; ".join(check["issues"]),
                    }
                )
            tolerances.append(
                {
                    "handle": handle,
                    "layer": layer,
                    "raw": raw_gdt,
                    "decoded_fcf": decoded,
                    "ok": bool(check["ok"]),
                    "issues": list(check["issues"]),
                }
            )

    n_fake = sum(1 for f in findings if f["code"] == "DXF_FAKE_DIM")
    n_gdt_issues = sum(1 for f in findings if f["code"] == "DXF_GDT_ISSUE")
    return {
        "schema": "vericad.dxf_audit.v1",
        "declared_datums": list(datums),
        "dimensions": dimensions,
        "tolerances": tolerances,
        "findings": findings,
        "summary": {
            "n_dimensions": len(dimensions),
            "n_tolerances": len(tolerances),
            "n_fake_dims": n_fake,
            "n_gdt_issues": n_gdt_issues,
            "n_findings": len(findings),
        },
        "human_verified": False,
        "recommendation_only": True,
    }
