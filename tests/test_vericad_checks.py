"""Unit and property tests for deterministic GD&T FCF and Delta-FAI checks."""

from __future__ import annotations

from hypothesis import given, strategies as st

from vericad_checks import (
    analyze_stackup_1d,
    audit_dxf_text,
    build_partial_form3,
    decode_dxf_gdt_string,
    deterministic_qpid,
    diff_characteristic_ledgers,
    export_ap242_to_qif3,
    extract_ap242_pmi,
    parse_qif3_results,
    validate_fcf,
)


def test_validate_fcf_accepts_valid_position_frame() -> None:
    res = validate_fcf("| ⌖ | Ø0.2 | A(M) | B | C |", declared_datums=("A", "B", "C"))
    assert res["ok"] is True
    assert res["characteristic"] == "position"
    assert res["tolerance"] == 0.2
    assert res["diameter_zone"] is True
    assert [d["letter"] for d in res["datums"]] == ["A", "B", "C"]
    assert res["human_verified"] is False
    assert res["recommendation_only"] is True


def test_validate_fcf_flags_undeclared_and_duplicate_datums() -> None:
    res = validate_fcf("| ⌖ | Ø0.2 | A | D | A |", declared_datums=("A", "B", "C"))
    assert res["ok"] is False
    joined = " ".join(res["issues"])
    assert "Undeclared datum reference: D" in joined
    assert "Duplicate datum reference: A" in joined


def test_validate_fcf_rejects_datum_on_form_control() -> None:
    res = validate_fcf("| ⏥ | 0.05 | A |")
    assert res["ok"] is False
    assert any("cannot reference datum" in issue for issue in res["issues"])


def test_validate_fcf_rejects_bad_tolerance_and_short_frame() -> None:
    assert validate_fcf("| ⌖ | 0 | A |")["ok"] is False
    assert validate_fcf("bad-frame")["ok"] is False


def test_delta_fai_preserves_unchanged_and_reconciles_modified() -> None:
    prior = [
        {"balloon_number": 1, "kind": "dimension", "nominal": 10.0, "tolerance": "±0.05", "units": "mm"},
        {"balloon_number": 2, "kind": "dimension", "nominal": 25.0, "tolerance": "±0.10", "units": "mm"},
        {"balloon_number": 3, "kind": "radius", "nominal": 3.0, "tolerance": "±0.20", "units": "mm"},
    ]
    cand = [
        {"balloon_number": 1, "kind": "dimension", "nominal": 10.0, "tolerance": "±0.05", "units": "mm"},
        {"balloon_number": 2, "kind": "dimension", "nominal": 25.0, "tolerance": "±0.05", "units": "mm"},
        {"balloon_number": 4, "kind": "fcf", "nominal": None, "tolerance": "⌖ Ø0.15 | A", "units": "mm"},
    ]
    pkg = build_partial_form3(prior, cand)
    assert pkg["delta"] == {"n_unchanged": 1, "n_modified": 1, "n_added": 1, "n_removed": 1}
    assert pkg["n_scoped_rows"] == 2
    assert pkg["actuals_all_null"] is True
    assert pkg["as9102_complete"] is False
    assert pkg["status"] == "PRE-PROD"
    assert "balloon_number,delta_status,kind" in pkg["form3_csv"]


def test_reused_balloon_different_kind_is_not_modified() -> None:
    delta = diff_characteristic_ledgers(
        [{"balloon_number": 1, "kind": "fcf", "nominal": None, "tolerance": "⌖ 0.1", "units": "mm"}],
        [{"balloon_number": 1, "kind": "dimension", "nominal": 12.0, "tolerance": "±0.1", "units": "mm"}],
    )
    assert delta["n_modified"] == 0
    assert delta["n_added"] == 1
    assert delta["n_removed"] == 1


_entry_strategy = st.fixed_dictionaries(
    {
        "balloon_number": st.integers(min_value=1, max_value=99),
        "kind": st.sampled_from(["dimension", "radius", "fcf", "thread"]),
        "nominal": st.one_of(st.none(), st.floats(min_value=0.1, max_value=500.0, allow_nan=False, allow_infinity=False)),
        "tolerance": st.sampled_from(["±0.05", "±0.10", "±0.20", "⌖ 0.15 | A"]),
        "units": st.sampled_from(["mm", "in"]),
    }
)


@given(entries=st.lists(_entry_strategy, max_size=25))
def test_property_self_diff_has_zero_changes(entries: list[dict[str, object]]) -> None:
    delta = diff_characteristic_ledgers(entries, entries)
    assert delta["n_unchanged"] == len(entries)
    assert delta["n_modified"] == 0
    assert delta["n_added"] == 0
    assert delta["n_removed"] == 0
    assert delta["as9102_complete"] is False
    assert delta["human_verified"] is False


@given(
    prior=st.lists(_entry_strategy, max_size=20),
    cand=st.lists(_entry_strategy, max_size=20),
)
def test_property_partial_form3_never_populates_actuals(
    prior: list[dict[str, object]],
    cand: list[dict[str, object]],
) -> None:
    pkg = build_partial_form3(prior, cand)
    assert pkg["actuals_all_null"] is True
    assert all(row["actual"] is None for row in pkg["form3_rows"])
    assert pkg["as9102_complete"] is False
    assert pkg["human_verified"] is False


def test_extract_ap242_pmi_valid_and_undeclared_datum() -> None:
    valid_step = """ISO-10303-21;
HEADER;
FILE_SCHEMA(('AP242_MANAGED_MODEL_BASED_3D_ENGINEERING_MIM_LF { 1 0 10303 442 1 1 4 }'));
ENDSEC;
DATA;
#10 = (LENGTH_UNIT()NAMED_UNIT(*)SI_UNIT(.MILLI.,.METRE.));
#11 = LENGTH_MEASURE_WITH_UNIT(LENGTH_MEASURE(0.2),#10);
#20 = DATUM_FEATURE('A',$,#100,.T.);
#21 = DATUM_FEATURE('B',$,#101,.T.);
#22 = DATUM_FEATURE('C',$,#102,.T.);
#30 = DATUM_SYSTEM('ABC',$,$,(#20,#21,#22));
#40 = POSITION_TOLERANCE('Hole Pos',$,#11,#103,#30);
#41 = FLATNESS_TOLERANCE('Top Flat',$,#11,#104);
#50 = DIMENSIONAL_SIZE(#105,'Dia 6.0');
ENDSEC;
END-ISO-10303-21;
"""
    res = extract_ap242_pmi(valid_step)
    assert res["schema"] == "AP242"
    assert res["is_ap242"] is True
    assert res["summary"] == {
        "n_datums": 3,
        "n_geometric_tolerances": 2,
        "n_dimensional_sizes": 1,
        "n_findings": 0,
    }
    assert res["undeclared_datum_refs"] == []
    pos_tol = next(t for t in res["geometric_tolerances"] if t["type"] == "position")
    assert pos_tol["magnitude"] == 0.2
    assert pos_tol["unit"] == "mm"
    assert pos_tol["datum_refs"] == ["A", "B", "C"]

    bad_datum_step = valid_step + """
"""
    bad_datum_step = bad_datum_step.replace(
        "#40 = POSITION_TOLERANCE('Hole Pos',$,#11,#103,#30);",
        "#31 = DATUM_REFERENCE('D',1,$);\n#40 = POSITION_TOLERANCE('Hole Pos',$,#11,#103,#31);",
    )
    res_bad = extract_ap242_pmi(bad_datum_step)
    assert res_bad["undeclared_datum_refs"] == ["D"]
    assert any(f["code"] == "UNDECLARED_DATUM_REF" for f in res_bad["findings"])


def test_extract_ap242_pmi_handles_ap214_without_pmi() -> None:
    ap214 = """ISO-10303-21;
HEADER;
FILE_SCHEMA(('AUTOMOTIVE_DESIGN { 1 0 10303 214 1 1 1 1 }'));
ENDSEC;
DATA;
#1 = CARTESIAN_POINT('',(0.,0.,0.));
ENDSEC;
END-ISO-10303-21;
"""
    res = extract_ap242_pmi(ap214)
    assert res["schema"] == "AP214"
    assert res["is_ap242"] is False
    assert res["datums"] == []
    assert res["geometric_tolerances"] == []
    assert res["dimensional_sizes"] == []
    assert res["findings"] == []


def test_export_ap242_to_qif3_and_parse_results_roundtrip() -> None:
    import xml.etree.ElementTree as ET

    step_text = """ISO-10303-21;
HEADER;
FILE_SCHEMA(('AP242_MANAGED_MODEL_BASED_3D_ENGINEERING_MIM_LF { 1 0 10303 442 1 1 4 }'));
ENDSEC;
DATA;
#10 = (LENGTH_UNIT()NAMED_UNIT(*)SI_UNIT(.MILLI.,.METRE.));
#11 = LENGTH_MEASURE_WITH_UNIT(LENGTH_MEASURE(0.2),#10);
#20 = DATUM_FEATURE('A',$,#100,.T.);
#21 = DATUM_FEATURE('B',$,#101,.T.);
#30 = DATUM_SYSTEM('AB',$,$,(#20,#21));
#40 = POSITION_TOLERANCE('Hole Pos',$,#11,#103,#30);
#50 = DIMENSIONAL_SIZE(#105,'Dia 6.0');
ENDSEC;
END-ISO-10303-21;
"""
    pmi = extract_ap242_pmi(step_text)
    xml_a = export_ap242_to_qif3(pmi, part_name="BRACKET-101", revision="B", unit="mm")
    xml_b = export_ap242_to_qif3(pmi, part_name="BRACKET-101", revision="B", unit="mm")
    assert xml_a == xml_b
    assert deterministic_qpid("BRACKET-101:B:AP242") in xml_a
    assert 'versionQIF="3.0.0"' in xml_a
    assert "http://qifstandards.org/xsd/qif3" in xml_a

    root = ET.fromstring(xml_a)
    local_tags = [elem.tag.split("}", 1)[-1] for elem in root.iter()]
    assert local_tags.count("DatumDefinition") == 2
    assert local_tags.count("CharacteristicItem") == 2
    assert "DatumReferenceFrame" in local_tags
    assert "PositionCharacteristicDefinition" in local_tags
    assert "LinearCharacteristicDefinition" in local_tags

    qif_results_xml = """<?xml version="1.0" encoding="UTF-8"?>
<QIFDocument xmlns="http://qifstandards.org/xsd/qif3" versionQIF="3.0.0">
  <MeasurementResultsSet n="1">
    <MeasurementResults id="10">
      <MeasuredCharacteristics>
        <CharacteristicActual id="11">
          <CharacteristicItemId>7</CharacteristicItemId>
          <Name>Hole Pos</Name>
          <Value>0.14</Value>
          <Status><CharacteristicStatusEnum>PASS</CharacteristicStatusEnum></Status>
        </CharacteristicActual>
        <LinearCharacteristicActual id="12">
          <CharacteristicItemId>9</CharacteristicItemId>
          <Name>Dia 6.0</Name>
          <Value>6.28</Value>
          <Status><CharacteristicStatusEnum>FAIL</CharacteristicStatusEnum></Status>
        </LinearCharacteristicActual>
      </MeasuredCharacteristics>
    </MeasurementResults>
  </MeasurementResultsSet>
</QIFDocument>
"""
    summary = parse_qif3_results(qif_results_xml)
    assert summary["n_measured"] == 2
    assert summary["n_pass"] == 1
    assert summary["n_fail"] == 1
    assert summary["n_indeterminate"] == 0
    assert summary["pass_rate"] == 0.5
    assert summary["human_verified"] is False
    assert summary["recommendation_only"] is True
    assert [r["status"] for r in summary["rows"]] == ["PASS", "FAIL"]


def test_audit_dxf_text_detects_dimfake_and_gdt_undeclared_datum() -> None:
    assert decode_dxf_gdt_string(r"{\Fgdt;j}%%v{\Fgdt;n}0.2%%vA{\Fgdt;m}%%vB%%vC") == "| ⌖ | Ø0.2 | A(M) | B | C |"

    sample_dxf = "\n".join(
        [
            "0", "SECTION", "2", "ENTITIES",
            "0", "TEXT", "5", "T1", "8", "DATUMS", "1", "DATUM A",
            "0", "TEXT", "5", "T2", "8", "DATUMS", "1", "DATUM B",
            "0", "TEXT", "5", "T3", "8", "DATUMS", "1", "DATUM C",
            "0", "DIMENSION", "5", "D1", "8", "DIMS", "42", "10.00", "1", "<>",
            "0", "DIMENSION", "5", "D2", "8", "DIMS", "42", "25.00", "1", "24.50",
            "0", "TOLERANCE", "5", "F1", "8", "GDT", "1", r"{\Fgdt;j}%%v{\Fgdt;n}0.2%%vA{\Fgdt;m}%%vB%%vC",
            "0", "TOLERANCE", "5", "F2", "8", "GDT", "1", r"{\Fgdt;j}%%v{\Fgdt;n}0.15%%vA%%vD",
            "0", "ENDSEC",
            "0", "EOF",
        ]
    )
    res = audit_dxf_text(sample_dxf)
    assert res["declared_datums"] == ["A", "B", "C"]
    assert res["summary"]["n_dimensions"] == 2
    assert res["summary"]["n_tolerances"] == 2
    assert res["summary"]["n_fake_dims"] == 1
    assert res["summary"]["n_gdt_issues"] == 1
    assert res["human_verified"] is False
    assert res["recommendation_only"] is True
    codes = {f["code"] for f in res["findings"]}
    assert codes == {"DXF_FAKE_DIM", "DXF_GDT_ISSUE"}


def test_analyze_stackup_1d_known_gap_and_sensitivity() -> None:
    import math

    res = analyze_stackup_1d(
        [
            {"name": "Housing", "sign": 1, "nominal": 50.0, "tol_plus": 0.2, "tol_minus": 0.1},
            {"name": "Spacer", "sign": -1, "nominal": 24.5, "tol_plus": 0.05, "tol_minus": 0.05},
            {"name": "Bracket", "sign": -1, "nominal": 25.0, "tol_plus": 0.1, "tol_minus": 0.1},
        ],
        spec_min=0.10,
        spec_max=0.90,
        n_mc=5000,
        seed=42,
    )
    # Housing center=50.05, half=0.15; Spacer half=0.05; Bracket half=0.10
    assert math.isclose(res["mean"], 0.55, abs_tol=1e-6)
    assert math.isclose(res["wc_half_tol"], 0.30, abs_tol=1e-6)
    assert math.isclose(res["rss_half_tol"], math.sqrt(0.15**2 + 0.05**2 + 0.10**2), abs_tol=1e-5)
    assert math.isclose(res["bender_half_tol"], 1.5 * res["rss_half_tol"], abs_tol=1e-5)
    assert res["wc_in_spec"] is True
    assert res["rss_in_spec"] is True
    assert res["cp"] is not None and res["cpk"] is not None
    assert res["contributors"][0]["name"] == "Housing"
    assert math.isclose(sum(c["variance_share_pct"] for c in res["contributors"]), 100.0, abs_tol=0.1)
    assert res["human_verified"] is False
    assert res["recommendation_only"] is True


@given(
    tols=st.lists(st.floats(min_value=0.01, max_value=2.0, allow_nan=False, allow_infinity=False), min_size=1, max_size=8)
)
def test_property_stackup_wc_dominates_rss(tols: list[float]) -> None:
    contribs = [{"name": f"c{i}", "sign": 1 if i % 2 == 0 else -1, "nominal": 10.0, "tol_plus": t, "tol_minus": t} for i, t in enumerate(tols)]
    res = analyze_stackup_1d(contribs, n_mc=50, seed=7)
    assert res["wc_half_tol"] + 1e-6 >= res["rss_half_tol"]
    assert abs(sum(c["variance_share_pct"] for c in res["contributors"]) - 100.0) < 0.25
