import polars as pl
import pytest

from src.cleaning.base import Pipeline
from src.cleaning.context import CleaningContext, SourceProfile
from src.cleaning.steps.crosswalk_map import CrosswalkMap

FLAG = "_prov_bridge_missing"


def _crosswalk(**extra: list) -> pl.DataFrame:
    # 10 -> 1 in both eras; 20 -> 2 only before 1992; 30 -> 3 only from 1992.
    data = {
        "EDUC": [10, 20, 10, 30],
        "start_year": [1962, 1962, 1992, 1992],
        "end_year": [1991, 1991, 2025, 2025],
        "educ_group": [1, 2, 1, 3],
    }
    data.update(extra)
    return pl.DataFrame(data)


def _context(cw: pl.DataFrame | None = None) -> CleaningContext:
    return CleaningContext(
        source_profile=SourceProfile(kind="ipums_cps_asec"),
        crosswalks={"xw": _crosswalk() if cw is None else cw},
    )


def _step(**kwargs) -> CrosswalkMap:
    params = {
        "crosswalk_key": "xw",
        "code_column": "EDUC",
        "output_column": "educ_group",
        "missing_values": [999],
    }
    return CrosswalkMap("bridge", **{**params, **kwargs})


def test_range_ends_are_inclusive() -> None:
    df = pl.DataFrame(
        {
            "YEAR": [1962, 1991, 1992, 2025],
            "EDUC": [20, 20, 30, 30],
        }
    )
    out, report = _step().apply(df, _context())

    assert out["educ_group"].to_list() == [2, 2, 3, 3]
    assert out[FLAG].to_list() == [False] * 4
    assert report.branches_taken["mapped"] == 4


def test_code_mapped_in_one_era_is_unmapped_in_the_other() -> None:
    df = pl.DataFrame({"YEAR": [1991, 1992, 1991, 1992], "EDUC": [20, 20, 30, 30]})
    out, report = _step().apply(df, _context())

    assert out["educ_group"].to_list() == [2, None, None, 3]
    assert out[FLAG].to_list() == [False, True, True, False]
    assert report.branches_taken["unmapped"] == 2


def test_year_outside_every_range_is_unmapped() -> None:
    df = pl.DataFrame({"YEAR": [1961, 2026], "EDUC": [10, 10]})
    out, report = _step().apply(df, _context())

    assert out["educ_group"].to_list() == [None, None]
    assert report.branches_taken["unmapped"] == 2


def test_branches_warning_and_unchanged_rows() -> None:
    df = pl.DataFrame(
        {
            "YEAR": [1970, 1970, 1980, 2000, 2000, 1970],
            "EDUC": [10, 999, None, 77, 77, 55],
            "OTHER": [1, 2, 3, 4, 5, 6],
        }
    )
    out, report = _step().apply(df, _context())

    assert out["educ_group"].to_list() == [1, None, None, None, None, None]
    assert out[FLAG].to_list() == [False, True, True, True, True, True]
    assert out.select("YEAR", "EDUC", "OTHER").equals(df)
    assert report.n_in == report.n_out == 6
    assert report.branches_taken == {
        "mapped": 1,
        "missing_code": 1,
        "null_code": 1,
        "unmapped": 3,
    }
    assert sum(report.branches_taken.values()) == report.n_in
    assert len(report.warnings) == 1
    assert "[(1970, 55), (2000, 77)]" in report.warnings[0]


def test_no_warning_without_unmapped_codes() -> None:
    df = pl.DataFrame({"YEAR": [1970, 1970], "EDUC": [10, 999]})
    _, report = _step().apply(df, _context())

    assert report.warnings == []


def test_missing_values_default_empty_treats_code_as_unmapped() -> None:
    df = pl.DataFrame({"YEAR": [1970], "EDUC": [999]})
    _, report = _step(missing_values=[]).apply(df, _context())

    assert report.branches_taken["missing_code"] == 0
    assert report.branches_taken["unmapped"] == 1


def test_output_dtype_cast_and_default() -> None:
    df = pl.DataFrame({"YEAR": [1970], "EDUC": [10]})

    default, _ = _step().apply(df, _context())
    cast, _ = _step(output_dtype="Int8").apply(df, _context())

    assert default["educ_group"].dtype == pl.Int64
    assert cast["educ_group"].dtype == pl.Int8


def test_row_order_kept_with_code_dtype_mismatch() -> None:
    df = pl.DataFrame(
        {"YEAR": [2000, 1970, 2000], "EDUC": [30, 10, 10]},
        schema={"YEAR": pl.Int64, "EDUC": pl.Int16},
    )
    out, _ = _step().apply(df, _context())

    assert out["educ_group"].to_list() == [3, 1, 1]


def test_null_year_raises() -> None:
    df = pl.DataFrame({"YEAR": [1970, None], "EDUC": [10, 10]})

    with pytest.raises(ValueError, match="null YEAR"):
        _step().apply(df, _context())


def test_step_contract() -> None:
    step = _step()

    assert step.required_columns == {"YEAR", "EDUC"}
    assert step.produced_columns == {"educ_group", FLAG}
    assert step.is_idempotent


def test_valid_context_has_no_issues() -> None:
    assert _step().validate_context(_context()) == []


def test_validate_missing_crosswalk() -> None:
    ctx = CleaningContext(source_profile=SourceProfile(kind="ipums_cps_asec"))

    issues = _step().validate_context(ctx)

    assert len(issues) == 1
    assert "'xw'" in issues[0]


def test_validate_missing_columns() -> None:
    cw = _crosswalk().drop("end_year", "educ_group")

    issues = _step().validate_context(_context(cw))

    assert len(issues) == 2
    assert any("'end_year'" in i for i in issues)
    assert any("'educ_group'" in i for i in issues)


def test_validate_start_after_end() -> None:
    cw = _crosswalk(start_year=[1962, 1962, 2030, 1992])

    issues = _step().validate_context(_context(cw))

    assert len(issues) == 1
    assert "start_year > end_year" in issues[0]


def test_validate_overlapping_ranges() -> None:
    # Code 10 is mapped for 1962-1991 and again for 1991-2025.
    cw = _crosswalk(start_year=[1962, 1962, 1991, 1992])

    issues = _step().validate_context(_context(cw))

    assert len(issues) == 1
    assert "overlapping" in issues[0]
    assert "[10]" in issues[0]


def test_validate_adjacent_ranges_do_not_overlap() -> None:
    cw = pl.DataFrame(
        {
            "start_year": [1962, 1992],
            "end_year": [1991, 2025],
            "EDUC": [10, 10],
            "educ_group": [1, 1],
        }
    )

    assert _step().validate_context(_context(cw)) == []


def test_validate_output_dtype_not_a_polars_dtype() -> None:
    issues = _step(output_dtype="Int88").validate_context(_context())

    assert len(issues) == 1
    assert "'Int88'" in issues[0]


def test_validate_missing_value_that_is_a_crosswalk_code() -> None:
    issues = _step(missing_values=[999, 20]).validate_context(_context())

    assert len(issues) == 1
    assert "[20]" in issues[0]


def _keyed_context() -> CleaningContext:
    # Code 10 maps to 1 for sex 1 and 2 for sex 2, in 1962-2025.
    cw = pl.DataFrame(
        {
            "start_year": [1962, 1962],
            "end_year": [2025, 2025],
            "EDUC": [10, 10],
            "sex": [1, 2],
            "educ_group": [1, 2],
        }
    )
    return _context(cw)


def test_key_columns_select_the_matching_cell() -> None:
    df = pl.DataFrame({"YEAR": [2000, 2000], "EDUC": [10, 10], "sex": [2, 1]})
    out, report = _step(key_columns=["sex"]).apply(df, _keyed_context())

    assert out["educ_group"].to_list() == [2, 1]
    assert out[FLAG].to_list() == [False, False]
    assert report.branches_taken["mapped"] == 2


def test_null_key_gives_null_flag_and_key_missing_without_warning() -> None:
    df = pl.DataFrame(
        {"YEAR": [2000, 2000], "EDUC": [10, 10], "sex": [None, 1]},
        schema_overrides={"sex": pl.Int64},
    )
    out, report = _step(key_columns=["sex"]).apply(df, _keyed_context())

    assert out["educ_group"].to_list() == [None, 1]
    assert out[FLAG].to_list() == [True, False]
    assert report.branches_taken["key_missing"] == 1
    assert report.branches_taken["unmapped"] == 0
    assert report.branches_taken["mapped"] == 1
    assert report.warnings == []


def test_missing_values_apply_to_the_code_not_the_keys() -> None:
    df = pl.DataFrame({"YEAR": [2000, 2000], "EDUC": [999, 10], "sex": [999, 999]})
    out, report = _step(key_columns=["sex"]).apply(df, _keyed_context())

    assert report.branches_taken["missing_code"] == 1
    assert report.branches_taken["unmapped"] == 1  # sex 999 is a value, not a code
    assert out[FLAG].to_list() == [True, True]


def test_no_key_columns_has_no_key_missing_branch() -> None:
    df = pl.DataFrame({"YEAR": [1970], "EDUC": [20]})
    _, report = _step().apply(df, _context())

    assert "key_missing" not in report.branches_taken


def test_validate_overlap_is_per_code_and_keys() -> None:
    # Same code and years for sex 1 and 2 is fine; sex 1 twice overlaps.
    ok = _keyed_context()
    assert _step(key_columns=["sex"]).validate_context(ok) == []

    cw = pl.DataFrame(
        {
            "start_year": [1962, 1990],
            "end_year": [1991, 2025],
            "EDUC": [10, 10],
            "sex": [1, 1],
            "educ_group": [1, 1],
        }
    )
    issues = _step(key_columns=["sex"]).validate_context(_context(cw))

    assert len(issues) == 1
    assert "overlapping" in issues[0]


def test_validate_missing_key_column_in_crosswalk() -> None:
    issues = _step(key_columns=["sex"]).validate_context(_context())

    assert issues == ["crosswalk 'xw' has no column 'sex'"]


def test_key_columns_are_required_columns() -> None:
    assert "sex" in _step(key_columns=["sex"]).required_columns


def test_scheme_column_names_the_crosswalk_on_every_row() -> None:
    # Mapped, missing code, null code, unmapped code (D-79).
    df = pl.DataFrame({"YEAR": [1970] * 4, "EDUC": [10, 999, None, 55]})
    step = _step(scheme_column="educ_scheme")
    out, _ = step.apply(df, _context())

    assert out["educ_group"].to_list() == [1, None, None, None]
    assert out["educ_scheme"].to_list() == ["xw"] * 4
    assert out["educ_scheme"].dtype == pl.String
    assert step.produced_columns == {"educ_group", FLAG, "educ_scheme"}


def test_no_scheme_column_by_default() -> None:
    df = pl.DataFrame({"YEAR": [1970], "EDUC": [10]})
    out, _ = _step().apply(df, _context())

    assert out.columns == ["YEAR", "EDUC", "educ_group", FLAG]


def test_scheme_column_changes_the_pipeline_hash() -> None:
    without = Pipeline([_step()], name="p")
    with_scheme = Pipeline([_step(scheme_column="educ_scheme")], name="p")

    assert without.compute_hash() != with_scheme.compute_hash()


def _occupation_step(**kwargs) -> CrosswalkMap:
    params = {
        "crosswalk_key": "xw",
        "code_column": "OCC",
        "table_code_column": "code",
        "table_value_column": "target",
        "output_column": "occ",
        "year_range": {"start_year": 1968, "end_year": 2025},
    }
    return CrosswalkMap("occ", **{**params, **kwargs})


def _occupation_context() -> CleaningContext:
    # Code 7 -> 23; code 0 has no occupation. The table also covers 1960-1967, so
    # that only `year_range` keeps the step out of those years.
    return _context(
        pl.DataFrame(
            {
                "start_year": [1960, 1960],
                "end_year": [2025, 2025],
                "code": [7, 0],
                "target": [23, None],
            }
        )
    )


def test_null_target_gives_null_and_true_flag_without_warning() -> None:
    df = pl.DataFrame({"YEAR": [1970, 1970], "OCC": [7, 0]})

    out, report = _occupation_step().apply(df, _occupation_context())

    assert out["occ"].to_list() == [23, None]
    assert out["_prov_occ_missing"].to_list() == [False, True]
    assert report.warnings == []
    assert report.branches_taken == {
        "mapped": 1,
        "missing_code": 0,
        "null_code": 0,
        "unmapped": 0,
        "no_target": 1,
    }


def test_rows_outside_year_range_are_null_without_the_columns() -> None:
    # 1967: a mapped code, a null code and an unknown one, none counted elsewhere.
    df = pl.DataFrame({"YEAR": [1967, 1967, 1967, 1968], "OCC": [7, None, 55, 7]})

    out, report = _occupation_step().apply(df, _occupation_context())

    assert out["occ"].to_list() == [None, None, None, 23]
    assert out["_prov_occ_missing"].to_list() == [None, None, None, False]
    assert report.warnings == []
    assert report.branches_taken == {
        "mapped": 1,
        "missing_code": 0,
        "null_code": 0,
        "unmapped": 0,
        "outside_year_range": 3,
    }


def test_rows_outside_year_range_keep_the_existing_columns() -> None:
    df = pl.DataFrame(
        {
            "YEAR": [1967, 2026, 2025],
            "OCC": [7, 7, 7],
            "occ": [5, 6, 9],
            "_prov_occ_missing": [True, False, True],
            "scheme": ["a", "b", "c"],
        }
    )

    out, _ = _occupation_step(scheme_column="scheme").apply(df, _occupation_context())

    assert out["occ"].to_list() == [5, 6, 23]
    assert out["_prov_occ_missing"].to_list() == [True, False, False]
    assert out["scheme"].to_list() == ["a", "b", "xw"]


def test_validate_reads_the_table_columns_it_is_given() -> None:
    context = _occupation_context()

    assert _occupation_step().validate_context(context) == []
    assert _occupation_step(table_value_column="x").validate_context(context) == [
        "crosswalk 'xw' has no column 'x'"
    ]
