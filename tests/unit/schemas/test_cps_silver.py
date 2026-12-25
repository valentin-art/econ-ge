from pathlib import Path

import polars as pl
import pytest
import yaml
from patito.exceptions import DataFrameValidationError

from src.schemas.silver.cps_silver import column_descriptions, validate_cps_silver


def _valid_df() -> pl.DataFrame:
    return pl.DataFrame(
        {
            "survey_year": [1990, 2015],
            "income_year": [1989, 2014],
            "sex": [1, 2],
            "age": [17, 90],
            "weight": [0.0, 1500.5],
            "wage_annual_nom": [None, 30000.0],
            "earn_longest_job_nom": [None, 30000.0],
            "wage_other_nom": [None, 0.0],
            "wage_worker": [True, None],
            "self_employed": [False, None],
            "government_worker": [None, True],
            "educ_group": [1, None],
            "educ_scheme": ["cps_educ_educ4"] * 2,
            "race3": [1, 3],
            "educ_years": [12.0, None],
            "pexp": [10.0, None],
            "usual_hours": [40.0, None],
            "weeks_worked": [0.0, 52.0],
            "full_year": [True, None],
            "full_time": [None, False],
            "full_time_self": [None, None],
            "nilf": [False, None],
            "wgt_wks": [0.0, 78026.0],
            "wgt_hrs": [None, None],
            "wgt_hrs_ft": [None, None],
            "cpi_deflator": [0.6, None],
            "gdp_pce_deflator": [None, None],
            "wage_nom_wk": [500.0, None],
            "wage_nom_hr": [12.5, None],
            "wage_real_wk": [None, None],
            "wage_real_hr": [None, None],
            "wage_low_wk": [False, None],
            "wage_low_hr": [False, None],
            "wage_low_wk_km": [False, None],
            "wage_low_hr_km": [False, None],
        },
        schema_overrides={
            "wgt_wks": pl.Float64,
            "wgt_hrs": pl.Float64,
            "wgt_hrs_ft": pl.Float64,
            "usual_hours": pl.Float64,
            "weeks_worked": pl.Float64,
            "full_year": pl.Boolean,
            "full_time": pl.Boolean,
            "full_time_self": pl.Boolean,
            "nilf": pl.Boolean,
            "survey_year": pl.Int16,
            "income_year": pl.Int16,
            "sex": pl.Int8,
            "educ_group": pl.Int8,
            "race3": pl.Int8,
            "educ_years": pl.Float64,
            "pexp": pl.Float64,
            "gdp_pce_deflator": pl.Float64,
            "cpi_deflator": pl.Float64,
            "wage_annual_nom": pl.Float64,
            "earn_longest_job_nom": pl.Float64,
            "wage_other_nom": pl.Float64,
            "wage_nom_wk": pl.Float64,
            "wage_nom_hr": pl.Float64,
            "wage_real_wk": pl.Float64,
            "wage_real_hr": pl.Float64,
            "wage_low_wk": pl.Boolean,
            "wage_low_hr": pl.Boolean,
            "wage_low_wk_km": pl.Boolean,
            "wage_low_hr_km": pl.Boolean,
        },
    )


def test_valid_frame_passes() -> None:
    validate_cps_silver(_valid_df())


@pytest.mark.parametrize(
    "column",
    [
        "wage_worker",
        "self_employed",
        "government_worker",
        "full_year",
        "full_time",
        "full_time_self",
        "nilf",
    ],
)
def test_rejects_non_boolean_class_flag(column: str) -> None:
    df = _valid_df().with_columns(pl.Series(column, ["yes", "no"]))
    with pytest.raises(DataFrameValidationError):
        validate_cps_silver(df)


def test_class_flag_descriptions_present() -> None:
    desc = column_descriptions()
    assert all(desc[c] for c in ("wage_worker", "self_employed", "government_worker"))


def test_null_deflators_and_sex_pass() -> None:
    df = _valid_df().with_columns(
        cpi_deflator=pl.lit(None, dtype=pl.Float64),
        sex=pl.lit(None, dtype=pl.Int8),
    )
    validate_cps_silver(df)


def test_educ_group_has_no_upper_bound() -> None:
    validate_cps_silver(
        _valid_df().with_columns(educ_group=pl.Series([5, 1], dtype=pl.Int8))
    )


def test_extra_source_and_prov_columns_pass() -> None:
    df = _valid_df().with_columns(
        QINCWAGE=pl.lit(0), _prov_x_hit=pl.lit(False), AGE_SRC=pl.lit(40)
    )
    validate_cps_silver(df)


@pytest.mark.parametrize(
    "column, value",
    [
        ("educ_group", 0),
        ("educ_scheme", None),
        ("race3", 4),
        ("race3", 0),
        ("educ_years", 18.5),
        ("educ_years", -1.0),
        ("pexp", -0.5),
        ("age", 91),
        ("usual_hours", 99.0),
        ("usual_hours", 0.0),
        ("weeks_worked", 53.0),
        ("weeks_worked", -1.0),
        ("weight", -1.0),
        ("weight", None),
        ("sex", 9),
        ("survey_year", 1961),
        ("wage_annual_nom", -5.0),
        ("wage_other_nom", -5.0),
        ("wage_nom_wk", 0.0),
        ("wage_nom_hr", -1.0),
        ("wage_real_wk", 0.0),
        ("wage_real_hr", -1.0),
    ],
)
def test_rejects_bad_value(column: str, value) -> None:
    df = _valid_df()
    df = df.with_columns(
        pl.Series(column, [value, df[column][1]], dtype=df[column].dtype)
    )
    with pytest.raises(DataFrameValidationError):
        validate_cps_silver(df)


def test_rejects_income_year_not_survey_year_minus_one() -> None:
    df = _valid_df().with_columns(income_year=pl.Series([1990, 2014], dtype=pl.Int16))
    with pytest.raises(ValueError, match="income_year"):
        validate_cps_silver(df)


def test_rejects_case_insensitive_column_pair() -> None:
    df = _valid_df().with_columns(AGE=pl.lit(40))
    with pytest.raises(ValueError, match="case-insensitively"):
        validate_cps_silver(df)


def test_column_descriptions_cover_wage_without_provisional_mark() -> None:
    descriptions = column_descriptions()
    assert "D-35" not in descriptions["wage_annual_nom"]
    assert set(descriptions) >= {"survey_year", "income_year", "sex", "age", "weight"}


def test_deflator_descriptions_name_the_yaml_base_year() -> None:
    # D-26: the schema text must not drift from config/cleaning/cps/deflators/*.yaml.
    root = Path(__file__).parents[3] / "config" / "cleaning" / "cps" / "deflators"
    descriptions = column_descriptions()

    for table, column in (("cpi", "cpi_deflator"), ("gdp_pce", "gdp_pce_deflator")):
        base_year = yaml.safe_load((root / f"{table}.yaml").read_text())["base_year"]
        assert f"base year {base_year}" in descriptions[column]
