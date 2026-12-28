"""Pure-Python ISO 10303-242 (STEP AP242) semantic PMI parser and datum auditor.

Zero external dependencies. Extracts declared datums, geometric tolerances,
and dimensional size entities from plain-text STEP files, and flags any
geometric tolerance that references an undeclared datum letter.
"""

from __future__ import annotations

import re
from typing import Any

_SCHEMA_RE = re.compile(r"FILE_SCHEMA\s*\(\s*\(\s*'([^']+)'", re.IGNORECASE)
_ENTITY_RE = re.compile(r"#(\d+)\s*=\s*(?:([A-Z0-9_]+)\s*\((.*)\)|\((.*)\))\s*;", re.DOTALL | re.IGNORECASE)
_REF_RE = re.compile(r"#(\d+)")
_STR_RE = re.compile(r"'([^']*)'")
_NUM_RE = re.compile(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?")
_DATUM_LETTER_RE = re.compile(r"^(?:DATUM(?:_FEATURE)?[_\s-]*)?([A-Z])$", re.IGNORECASE)

_TOL_ENTITY_TYPES: dict[str, str] = {
    "POSITION_TOLERANCE": "position",
    "FLATNESS_TOLERANCE": "flatness",
    "PERPENDICULARITY_TOLERANCE": "perpendicularity",
    "PARALLELISM_TOLERANCE": "parallelism",
    "CONCENTRICITY_TOLERANCE": "concentricity",
    "SURFACE_PROFILE_TOLERANCE": "surface_profile",
    "LINE_PROFILE_TOLERANCE": "line_profile",
    "TOTAL_RUNOUT_TOLERANCE": "total_runout",
    "CIRCULAR_RUNOUT_TOLERANCE": "circular_runout",
    "RUNOUT_TOLERANCE": "runout",
    "ROUNDNESS_TOLERANCE": "roundness",
    "CYLINDRICITY_TOLERANCE": "cylindricity",
    "STRAIGHTNESS_TOLERANCE": "straightness",
    "GEOMETRIC_TOLERANCE": "geometric",
}
_COMPLEX_TOL_RE = re.compile(r"\b([A-Z_]*TOLERANCE)\s*\(", re.IGNORECASE)


def _detect_schema(step_text: str) -> str:
    match = _SCHEMA_RE.search(step_text)
    if match:
        raw = match.group(1).upper()
        if "AP242" in raw or "MANAGED_MODEL_BASED_3D_ENGINEERING" in raw:
            return "AP242"
        if "AP214" in raw or "AUTOMOTIVE_DESIGN" in raw:
            return "AP214"
        if "AP203" in raw or "CONFIG_CONTROL_DESIGN" in raw:
            return "AP203"
        return raw.split()[0]
    upper = step_text.upper()
    if "AP242" in upper:
        return "AP242"
    if "AP214" in upper:
        return "AP214"
    if "AP203" in upper:
        return "AP203"
    return "UNKNOWN"


def _parse_entities(step_text: str) -> dict[int, tuple[str, str]]:
    """Parse STEP DATA statements into ``{entity_id: (entity_type, raw_body)}``."""
    data_idx = step_text.upper().find("DATA;")
    body = step_text[data_idx + 5 :] if data_idx != -1 else step_text
    end_idx = body.upper().find("ENDSEC;")
    if end_idx != -1:
        body = body[:end_idx]

    entities: dict[int, tuple[str, str]] = {}
    for stmt in body.split(";"):
        clean = stmt.strip()
        if not clean.startswith("#"):
            continue
        match = _ENTITY_RE.match(clean + ";")
        if not match:
            continue
        eid = int(match.group(1))
        if match.group(2) is not None:
            entities[eid] = (match.group(2).upper(), match.group(3) or "")
        else:
            inner = match.group(4) or ""
            # Complex entity instance (e.g. AP242 tolerance combining several subtypes)
            tol_m = _COMPLEX_TOL_RE.search(inner)
            etype = tol_m.group(1).upper() if tol_m else "COMPLEX_ENTITY"
            entities[eid] = (etype, inner)
    return entities


def _extract_label(raw_args: str) -> str:
    strings: list[str] = _STR_RE.findall(raw_args)
    for s in strings:
        cleaned = str(s).strip()
        if cleaned:
            return cleaned
    return ""


def _infer_datum_letter(label: str) -> str | None:
    cleaned = label.strip().upper()
    match = _DATUM_LETTER_RE.match(cleaned)
    if match:
        return match.group(1)
    if len(cleaned) == 1 and "A" <= cleaned <= "Z":
        return cleaned
    return None


def _extract_magnitude(
    ref_ids: list[int],
    entities: dict[int, tuple[str, str]],
) -> tuple[float | None, str | None]:
    for rid in ref_ids:
        ent = entities.get(rid)
        if not ent:
            continue
        etype, eargs = ent
        if etype in ("LENGTH_MEASURE_WITH_UNIT", "MEASURE_WITH_UNIT"):
            num_m = _NUM_RE.search(eargs)
            val = float(num_m.group(0)) if num_m else None
            unit = "mm" if "MILLI" in eargs.upper() or "MM" in eargs.upper() else None
            if unit is None:
                for urid in _REF_RE.findall(eargs):
                    uent = entities.get(int(urid))
                    if uent and ("MILLI" in uent[1].upper() or "METRE" in uent[1].upper()):
                        unit = "mm" if "MILLI" in uent[1].upper() else "m"
                        break
            return val, unit
    return None, None


def _collect_datum_refs(
    ref_ids: list[int],
    entities: dict[int, tuple[str, str]],
    datum_id_to_letter: dict[int, str],
) -> tuple[list[int], list[str]]:
    seen: set[int] = set()
    stack = list(ref_ids)
    found_ids: list[int] = []
    found_letters: list[str] = []

    while stack:
        rid = stack.pop(0)
        if rid in seen:
            continue
        seen.add(rid)
        if rid in datum_id_to_letter:
            letter = datum_id_to_letter[rid]
            found_ids.append(rid)
            if letter not in found_letters:
                found_letters.append(letter)
            continue
        ent = entities.get(rid)
        if not ent:
            continue
        etype, eargs = ent
        if etype in ("DATUM_SYSTEM", "DATUM_REFERENCE", "DATUM_REFERENCE_ELEMENT", "DATUM_REFERENCE_COMPARTMENT"):
            label_letter = _infer_datum_letter(_extract_label(eargs))
            nested = [int(x) for x in _REF_RE.findall(eargs)]
            if nested:
                stack.extend(nested)
            elif label_letter and label_letter not in found_letters:
                found_letters.append(label_letter)
    return found_ids, found_letters


def extract_ap242_pmi(step_text: str) -> dict[str, Any]:
    """Extract semantic PMI (datums, geometric tolerances, dimensions) from STEP AP242 text."""
    schema = _detect_schema(step_text)
    entities = _parse_entities(step_text)

    datums: list[dict[str, Any]] = []
    datum_id_to_letter: dict[int, str] = {}
    declared_letters: set[str] = set()

    for eid, (etype, eargs) in sorted(entities.items()):
        if etype in ("DATUM", "DATUM_FEATURE"):
            label = _extract_label(eargs)
            letter = _infer_datum_letter(label)
            datums.append(
                {
                    "entity_id": f"#{eid}",
                    "type": etype,
                    "label": label,
                    "letter": letter,
                }
            )
            if letter:
                datum_id_to_letter[eid] = letter
                declared_letters.add(letter)

    geometric_tolerances: list[dict[str, Any]] = []
    dimensional_sizes: list[dict[str, Any]] = []
    undeclared_datum_refs: list[str] = []
    findings: list[dict[str, Any]] = []

    for eid, (etype, eargs) in sorted(entities.items()):
        if etype in _TOL_ENTITY_TYPES:
            refs = [int(x) for x in _REF_RE.findall(eargs)]
            mag, unit = _extract_magnitude(refs, entities)
            datum_ids, datum_letters = _collect_datum_refs(refs, entities, datum_id_to_letter)
            for letter in datum_letters:
                if letter not in declared_letters:
                    if letter not in undeclared_datum_refs:
                        undeclared_datum_refs.append(letter)
                    findings.append(
                        {
                            "code": "UNDECLARED_DATUM_REF",
                            "severity": "high",
                            "entity_id": f"#{eid}",
                            "message": f"Geometric tolerance #{eid} ({_TOL_ENTITY_TYPES[etype]}) references undeclared datum '{letter}'.",
                        }
                    )
            geometric_tolerances.append(
                {
                    "entity_id": f"#{eid}",
                    "type": _TOL_ENTITY_TYPES[etype],
                    "entity_type": etype,
                    "name": _extract_label(eargs),
                    "magnitude": mag,
                    "unit": unit,
                    "datum_refs": datum_letters,
                    "datum_entity_ids": [f"#{d}" for d in datum_ids],
                }
            )
        elif etype in ("DIMENSIONAL_SIZE", "DIMENSIONAL_LOCATION"):
            dimensional_sizes.append(
                {
                    "entity_id": f"#{eid}",
                    "type": etype,
                    "label": _extract_label(eargs),
                }
            )

    return {
        "schema": schema,
        "is_ap242": schema == "AP242",
        "datums": datums,
        "geometric_tolerances": geometric_tolerances,
        "dimensional_sizes": dimensional_sizes,
        "undeclared_datum_refs": sorted(undeclared_datum_refs),
        "findings": findings,
        "summary": {
            "n_datums": len(datums),
            "n_geometric_tolerances": len(geometric_tolerances),
            "n_dimensional_sizes": len(dimensional_sizes),
            "n_findings": len(findings),
        },
        "human_verified": False,
        "recommendation_only": True,
    }
