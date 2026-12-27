"""Unit and property tests for deterministic GD&T FCF and Delta-FAI checks."""

from __future__ import annotations

from hypothesis import given, strategies as st

from vericad_checks import build_partial_form3, diff_characteristic_ledgers, validate_fcf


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
    assert pkg["human_verified"] is False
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
