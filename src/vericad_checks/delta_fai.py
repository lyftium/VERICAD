"""Deterministic AS9102-style Delta-FAI ledger diffing and partial Form 3 export.

All generated rows keep ``actual = None`` and ``as9102_complete = False``.
"""

from __future__ import annotations

import csv
import io
from typing import Any, Mapping, Sequence

CSV_COLUMNS: tuple[str, ...] = (
    "balloon_number",
    "delta_status",
    "kind",
    "nominal",
    "tolerance",
    "units",
    "actual",
)


def _norm_str(value: Any) -> str:
    return str(value if value is not None else "").strip()


def _balloon_key(entry: Mapping[str, Any]) -> tuple[str, str] | None:
    balloon = _norm_str(entry.get("balloon_number"))
    kind = _norm_str(entry.get("kind")).lower()
    if not balloon or not kind:
        return None
    return (balloon, kind)


def _struct_key(entry: Mapping[str, Any]) -> tuple[str, str, str, str, str]:
    nominal = "" if entry.get("nominal") is None else _norm_str(entry.get("nominal"))
    return (
        _norm_str(entry.get("kind")).lower(),
        _norm_str(entry.get("balloon_number")),
        nominal,
        _norm_str(entry.get("tolerance")),
        _norm_str(entry.get("units")).lower(),
    )


def diff_characteristic_ledgers(
    prior_entries: Sequence[Mapping[str, Any]],
    candidate_entries: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Classify characteristic rows as unchanged, modified, added, or removed."""
    prior_map: dict[tuple[str, str, str, str, str], list[Mapping[str, Any]]] = {}
    cand_map: dict[tuple[str, str, str, str, str], list[Mapping[str, Any]]] = {}
    for entry in prior_entries:
        prior_map.setdefault(_struct_key(entry), []).append(entry)
    for entry in candidate_entries:
        cand_map.setdefault(_struct_key(entry), []).append(entry)

    unchanged: list[dict[str, Any]] = []
    modified: list[dict[str, Any]] = []
    added: list[dict[str, Any]] = []
    removed: list[dict[str, Any]] = []

    unmatched_prior: list[Mapping[str, Any]] = []
    unmatched_cand: list[Mapping[str, Any]] = []

    for key in sorted(set(prior_map) | set(cand_map)):
        lefts = list(prior_map.get(key, ()))
        rights = list(cand_map.get(key, ()))
        paired = min(len(lefts), len(rights))
        for idx in range(paired):
            row = dict(rights[idx])
            row["delta_status"] = "unchanged"
            unchanged.append(row)
        unmatched_prior.extend(lefts[paired:])
        unmatched_cand.extend(rights[paired:])

    prior_by_balloon: dict[tuple[str, str], list[Mapping[str, Any]]] = {}
    no_balloon_prior: list[Mapping[str, Any]] = []
    for entry in unmatched_prior:
        bkey = _balloon_key(entry)
        if bkey is not None:
            prior_by_balloon.setdefault(bkey, []).append(entry)
        else:
            no_balloon_prior.append(entry)

    for entry in unmatched_cand:
        bkey = _balloon_key(entry)
        if bkey is not None and prior_by_balloon.get(bkey):
            left = prior_by_balloon[bkey].pop(0)
            row = dict(entry)
            row["delta_status"] = "modified"
            row["prior_nominal"] = left.get("nominal")
            row["prior_tolerance"] = left.get("tolerance")
            row["prior_units"] = left.get("units")
            modified.append(row)
        else:
            row = dict(entry)
            row["delta_status"] = "added"
            added.append(row)

    for remaining in prior_by_balloon.values():
        no_balloon_prior.extend(remaining)
    for entry in no_balloon_prior:
        row = dict(entry)
        row["delta_status"] = "removed"
        removed.append(row)

    return {
        "schema": "vericad.delta_fai.v1",
        "status": "PRE-PROD",
        "n_prior": len(prior_entries),
        "n_candidate": len(candidate_entries),
        "n_unchanged": len(unchanged),
        "n_modified": len(modified),
        "n_added": len(added),
        "n_removed": len(removed),
        "unchanged": unchanged,
        "modified": modified,
        "added": added,
        "removed": removed,
        "as9102_complete": False,
        "human_verified": False,
    }


def build_partial_form3(
    prior_entries: Sequence[Mapping[str, Any]],
    candidate_entries: Sequence[Mapping[str, Any]],
    *,
    include: Sequence[str] = ("added", "modified"),
) -> dict[str, Any]:
    """Build a PRE-PROD partial Form 3 scaffold with null actuals."""
    delta = diff_characteristic_ledgers(prior_entries, candidate_entries)
    wanted = {item.strip().lower() for item in include if item.strip()} or {"added", "modified"}
    rows: list[dict[str, Any]] = []
    for bucket in ("added", "modified", "unchanged", "removed"):
        if bucket not in wanted:
            continue
        for entry in delta[bucket]:
            rows.append(
                {
                    "balloon_number": entry.get("balloon_number"),
                    "delta_status": entry["delta_status"],
                    "kind": entry.get("kind"),
                    "nominal": entry.get("nominal"),
                    "tolerance": entry.get("tolerance"),
                    "units": entry.get("units"),
                    "actual": None,
                }
            )

    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=CSV_COLUMNS)
    writer.writeheader()
    for row in rows:
        writer.writerow({k: ("" if row[k] is None else row[k]) for k in CSV_COLUMNS})

    return {
        "schema": "vericad.partial_form3.v1",
        "status": "PRE-PROD",
        "delta": {
            "n_unchanged": delta["n_unchanged"],
            "n_modified": delta["n_modified"],
            "n_added": delta["n_added"],
            "n_removed": delta["n_removed"],
        },
        "n_scoped_rows": len(rows),
        "form3_rows": rows,
        "form3_csv": buf.getvalue(),
        "actuals_all_null": all(r["actual"] is None for r in rows),
        "as9102_complete": False,
        "human_verified": False,
    }
