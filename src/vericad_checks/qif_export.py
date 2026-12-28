"""Pure-Python ISO 23952 (QIF 3.0) XML exporter and QIF-Results parser.

Zero external dependencies. Maps STEP AP242 semantic PMI audits into
QIF 3.0 ``QIFDocument`` XML with deterministic ``QPId`` UUIDs and sequential
AS9102-style balloon item IDs, and parses QIF-Results actuals back into a
Form 3-ready inspection summary.
"""

from __future__ import annotations

import uuid
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Any

QIF3_NS = "http://qifstandards.org/xsd/qif3"
_UNIT_TO_SI: dict[str, str] = {
    "mm": "millimeter",
    "m": "meter",
    "in": "inch",
}
_TOL_TO_QIF_DEF: dict[str, str] = {
    "position": "PositionCharacteristicDefinition",
    "flatness": "FlatnessCharacteristicDefinition",
    "perpendicularity": "PerpendicularityCharacteristicDefinition",
    "parallelism": "ParallelismCharacteristicDefinition",
    "concentricity": "ConcentricityCharacteristicDefinition",
    "surface_profile": "SurfaceProfileCharacteristicDefinition",
    "line_profile": "LineProfileCharacteristicDefinition",
    "total_runout": "TotalRunoutCharacteristicDefinition",
    "circular_runout": "CircularRunoutCharacteristicDefinition",
    "runout": "CircularRunoutCharacteristicDefinition",
    "roundness": "RoundnessCharacteristicDefinition",
    "cylindricity": "CylindricityCharacteristicDefinition",
    "straightness": "StraightnessCharacteristicDefinition",
    "geometric": "GeometricCharacteristicDefinition",
}


def deterministic_qpid(namespace_key: str) -> str:
    """Return a deterministic QIF ``QPId`` UUIDv5 for persistent digital-thread linkage."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"vericad:qif3:{namespace_key}"))


def _qif_tag(local: str) -> str:
    return f"{{{QIF3_NS}}}{local}"


def export_ap242_to_qif3(
    pmi_audit: dict[str, Any],
    *,
    part_name: str = "PART",
    revision: str = "A",
    unit: str = "mm",
) -> str:
    """Export an ``extract_ap242_pmi`` result dictionary to ISO 23952 QIF 3.0 XML."""
    ET.register_namespace("", QIF3_NS)
    doc_key = f"{part_name}:{revision}:{pmi_audit.get('schema', 'AP242')}"
    root = ET.Element(
        _qif_tag("QIFDocument"),
        {
            "versionQIF": "3.0.0",
            "idMax": "1",
        },
    )

    qpid_el = ET.SubElement(root, _qif_tag("QPId"))
    qpid_el.text = deterministic_qpid(doc_key)

    header = ET.SubElement(root, _qif_tag("Header"))
    app = ET.SubElement(header, _qif_tag("Application"))
    app_name = ET.SubElement(app, _qif_tag("Name"))
    app_name.text = "VERICAD"
    app_ver = ET.SubElement(app, _qif_tag("Version"))
    app_ver.text = "1.0"
    ts = ET.SubElement(header, _qif_tag("TimeStamp"))
    ts.text = datetime(2026, 1, 1, tzinfo=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    desc = ET.SubElement(header, _qif_tag("Description"))
    desc.text = f"STEP AP242 PMI export for {part_name} Rev {revision} (recommendation_only=true)"

    next_id = 1

    def alloc_id() -> str:
        nonlocal next_id
        val = str(next_id)
        next_id += 1
        return val

    # Units
    file_units = ET.SubElement(root, _qif_tag("FileUnits"))
    primary = ET.SubElement(file_units, _qif_tag("PrimaryUnits"))
    lin_unit = ET.SubElement(primary, _qif_tag("LinearUnit"))
    si_name = ET.SubElement(lin_unit, _qif_tag("SIUnitName"))
    si_name.text = _UNIT_TO_SI.get(unit.lower(), "millimeter")
    unit_name = ET.SubElement(lin_unit, _qif_tag("UnitName"))
    unit_name.text = unit.lower()

    # Product metadata
    product = ET.SubElement(root, _qif_tag("Product"))
    part_set = ET.SubElement(product, _qif_tag("PartSet"))
    part_el = ET.SubElement(part_set, _qif_tag("Part"), {"id": alloc_id()})
    p_name = ET.SubElement(part_el, _qif_tag("Name"))
    p_name.text = part_name
    p_ver = ET.SubElement(part_el, _qif_tag("Version"))
    p_ver.text = revision
    part_qpid = ET.SubElement(part_el, _qif_tag("QPId"))
    part_qpid.text = deterministic_qpid(f"part:{part_name}:{revision}")

    # Datums
    datums_in = pmi_audit.get("datums") or []
    datum_letter_to_id: dict[str, str] = {}
    if datums_in:
        datum_defs = ET.SubElement(root, _qif_tag("DatumDefinitions"))
        for d in datums_in:
            letter = str(d.get("letter") or d.get("label") or "").strip().upper()
            if not letter or letter in datum_letter_to_id:
                continue
            did = alloc_id()
            datum_letter_to_id[letter] = did
            d_el = ET.SubElement(datum_defs, _qif_tag("DatumDefinition"), {"id": did})
            d_label = ET.SubElement(d_el, _qif_tag("DatumLabel"))
            d_label.text = letter
            d_step = ET.SubElement(d_el, _qif_tag("Description"))
            d_step.text = f"STEP {d.get('entity_id', '')} ({d.get('type', 'DATUM_FEATURE')})"

    # Datum Reference Frames (unique ordered combinations referenced by tolerances)
    geom_tols = pmi_audit.get("geometric_tolerances") or []
    dim_sizes = pmi_audit.get("dimensional_sizes") or []
    drf_map: dict[tuple[str, ...], str] = {}
    needed_drfs: list[tuple[str, ...]] = []
    for tol in geom_tols:
        refs = tuple(str(r).strip().upper() for r in (tol.get("datum_refs") or []) if str(r).strip())
        if refs and refs not in drf_map:
            drf_map[refs] = alloc_id()
            needed_drfs.append(refs)

    if needed_drfs:
        drfs_el = ET.SubElement(root, _qif_tag("DatumReferenceFrames"))
        for refs in needed_drfs:
            drf_id = drf_map[refs]
            drf_el = ET.SubElement(drfs_el, _qif_tag("DatumReferenceFrame"), {"id": drf_id})
            datums_list = ET.SubElement(drf_el, _qif_tag("Datums"))
            for prec_idx, letter in enumerate(refs, start=1):
                dref = ET.SubElement(datums_list, _qif_tag("Datum"), {"n": str(prec_idx)})
                simple = ET.SubElement(dref, _qif_tag("SimpleDatum"))
                if letter in datum_letter_to_id:
                    ref_el = ET.SubElement(simple, _qif_tag("DatumDefinitionId"))
                    ref_el.text = datum_letter_to_id[letter]
                else:
                    # Preserve undeclared datum provenance visibly for downstream review
                    note_el = ET.SubElement(simple, _qif_tag("DatumLabel"))
                    note_el.text = f"UNDECLARED:{letter}"

    # Characteristics
    chars_el = ET.SubElement(root, _qif_tag("Characteristics"))
    char_defs = ET.SubElement(chars_el, _qif_tag("CharacteristicDefinitions"))
    char_items = ET.SubElement(chars_el, _qif_tag("CharacteristicItems"))

    balloon_num = 1
    for tol in geom_tols:
        tol_type = str(tol.get("type") or "geometric").lower()
        def_tag = _TOL_TO_QIF_DEF.get(tol_type, "GeometricCharacteristicDefinition")
        def_id = alloc_id()
        item_id = alloc_id()
        step_eid = str(tol.get("entity_id") or "")
        name = str(tol.get("name") or f"{tol_type}_{balloon_num}")

        cdef = ET.SubElement(char_defs, _qif_tag(def_tag), {"id": def_id})
        cname = ET.SubElement(cdef, _qif_tag("Name"))
        cname.text = name
        mag = tol.get("magnitude")
        if mag is not None:
            tval = ET.SubElement(
                cdef,
                _qif_tag("ToleranceValue"),
                {"linearUnit": _UNIT_TO_SI.get(str(tol.get("unit") or unit).lower(), "millimeter")},
            )
            tval.text = str(mag)
        refs = tuple(str(r).strip().upper() for r in (tol.get("datum_refs") or []) if str(r).strip())
        if refs and refs in drf_map:
            drf_ref = ET.SubElement(cdef, _qif_tag("DatumReferenceFrameId"))
            drf_ref.text = drf_map[refs]

        citem = ET.SubElement(char_items, _qif_tag("CharacteristicItem"), {"id": item_id})
        iname = ET.SubElement(citem, _qif_tag("Name"))
        iname.text = name
        iqpid = ET.SubElement(citem, _qif_tag("QPId"))
        iqpid.text = deterministic_qpid(f"{doc_key}:char:{step_eid or balloon_num}")
        idef_ref = ET.SubElement(citem, _qif_tag("CharacteristicDefinitionId"))
        idef_ref.text = def_id
        balloon_el = ET.SubElement(citem, _qif_tag("CharacteristicDesignator"))
        b_id = ET.SubElement(balloon_el, _qif_tag("Designator"))
        b_id.text = str(balloon_num)
        cdesc = ET.SubElement(citem, _qif_tag("Description"))
        cdesc.text = f"STEP {step_eid} ({tol.get('entity_type', tol_type)})"
        balloon_num += 1

    for dim in dim_sizes:
        def_id = alloc_id()
        item_id = alloc_id()
        step_eid = str(dim.get("entity_id") or "")
        label = str(dim.get("label") or f"dim_{balloon_num}")

        cdef = ET.SubElement(char_defs, _qif_tag("LinearCharacteristicDefinition"), {"id": def_id})
        cname = ET.SubElement(cdef, _qif_tag("Name"))
        cname.text = label

        citem = ET.SubElement(char_items, _qif_tag("CharacteristicItem"), {"id": item_id})
        iname = ET.SubElement(citem, _qif_tag("Name"))
        iname.text = label
        iqpid = ET.SubElement(citem, _qif_tag("QPId"))
        iqpid.text = deterministic_qpid(f"{doc_key}:dim:{step_eid or balloon_num}")
        idef_ref = ET.SubElement(citem, _qif_tag("CharacteristicDefinitionId"))
        idef_ref.text = def_id
        balloon_el = ET.SubElement(citem, _qif_tag("CharacteristicDesignator"))
        b_id = ET.SubElement(balloon_el, _qif_tag("Designator"))
        b_id.text = str(balloon_num)
        cdesc = ET.SubElement(citem, _qif_tag("Description"))
        cdesc.text = f"STEP {step_eid} ({dim.get('type', 'DIMENSIONAL_SIZE')})"
        balloon_num += 1

    root.set("idMax", str(max(1, next_id - 1)))
    ET.indent(root, space="  ")
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode") + "\n"


def _local_name(tag: str) -> str:
    if "}" in tag:
        return tag.split("}", 1)[1]
    return tag


def _find_child_text(elem: ET.Element, name: str) -> str | None:
    for child in elem:
        if _local_name(child.tag) == name and child.text is not None:
            return child.text.strip()
    return None


def _parse_status(actual_elem: ET.Element) -> str:
    for child in actual_elem:
        if _local_name(child.tag) == "Status":
            enum_txt = _find_child_text(child, "CharacteristicStatusEnum")
            if enum_txt:
                up = enum_txt.upper()
                if "PASS" in up:
                    return "PASS"
                if "FAIL" in up:
                    return "FAIL"
                return up
            if child.text and child.text.strip():
                up = child.text.strip().upper()
                if "PASS" in up:
                    return "PASS"
                if "FAIL" in up:
                    return "FAIL"
                return up
    return "INDETERMINATE"


def parse_qif3_results(xml_text: str) -> dict[str, Any]:
    """Parse QIF 3.0 ``CharacteristicActual`` records into an AS9102 Form 3-ready summary."""
    root = ET.fromstring(xml_text)
    rows: list[dict[str, Any]] = []
    n_pass = 0
    n_fail = 0

    for elem in root.iter():
        local = _local_name(elem.tag)
        if not local.endswith("CharacteristicActual"):
            continue
        item_id = _find_child_text(elem, "CharacteristicItemId")
        name = _find_child_text(elem, "Name") or ""
        raw_val = _find_child_text(elem, "Value")
        value: float | None = None
        if raw_val is not None:
            try:
                value = float(raw_val)
            except ValueError:
                value = None
        status = _parse_status(elem)
        if status == "PASS":
            n_pass += 1
        elif status == "FAIL":
            n_fail += 1
        rows.append(
            {
                "characteristic_item_id": item_id,
                "name": name,
                "value": value,
                "status": status,
                "actual_type": local,
            }
        )

    n_measured = len(rows)
    pass_rate = round(n_pass / n_measured, 4) if n_measured > 0 else 0.0
    return {
        "schema": "vericad.qif3_results_summary.v1",
        "n_measured": n_measured,
        "n_pass": n_pass,
        "n_fail": n_fail,
        "n_indeterminate": n_measured - n_pass - n_fail,
        "pass_rate": pass_rate,
        "rows": rows,
        "human_verified": False,
        "recommendation_only": True,
    }
