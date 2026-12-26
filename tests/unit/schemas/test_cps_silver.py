import re
from pathlib import Path

import polars as pl
import pytest
import yaml
from patito.exceptions import DataFrameValidationError

from src.schemas.silver.cps_silver import column_descriptions, validate_cps_silver

ROOT = Path(__file__).parents[3]


def _valid_df() -> pl.DataFrame:
    return pl.DataFrame(
        {
            "survey_year": [1990, 2015],
            "SERIAL": [1, 1],
            "PERNUM": [1, 2],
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
        ("educ_years", -1.0),
        ("pexp", -0.5),
        ("age", -1),
        ("usual_hours", 100.0),
        ("usual_hours", -1.0),
        ("weeks_worked", 53.0),
        ("weeks_worked", -1.0),
        ("weight", -1.0),
        ("weight", None),
        ("sex", 9),
        ("survey_year", 1961),
        ("survey_year", None),
        ("SERIAL", None),
        ("PERNUM", None),
        ("income_year", None),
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


REQUIRED = ["survey_year", "SERIAL", "PERNUM", "weight"]


def test_key_and_weight_alone_pass() -> None:
    validate_cps_silver(_valid_df().select(REQUIRED))


@pytest.mark.parametrize("column", REQUIRED)
def test_missing_required_column_is_named(column: str) -> None:
    with pytest.raises(ValueError, match=f"required columns missing.*{column}"):
        validate_cps_silver(_valid_df().drop(column))


@pytest.mark.parametrize(
    "column", [c for c in _valid_df().columns if c not in REQUIRED]
)
def test_each_optional_column_may_be_absent(column: str) -> None:
    validate_cps_silver(_valid_df().drop(column))


def test_rejects_duplicate_key() -> None:
    df = _valid_df()
    with pytest.raises(ValueError, match="not unique"):
        validate_cps_silver(pl.concat([df, df.head(1)]))


def test_same_serial_and_pernum_in_another_year_pass() -> None:
    validate_cps_silver(_valid_df().with_columns(PERNUM=pl.lit(1)))


def test_general_limits_have_no_katz_murphy_bounds() -> None:
    # D-93: hours 0-99, any age >= 0 or null, no upper limit on schooling.
    df = _valid_df().with_columns(
        usual_hours=pl.Series([0.0, 99.0]),
        age=pl.Series([0, None]),
        educ_years=pl.Series([25.0, 0.0]),
    )
    validate_cps_silver(df)


def _stg_columns() -> dict[str, str]:
    path = ROOT / "dbt" / "models" / "staging" / "_stg__models.yml"
    models = yaml.safe_load(path.read_text())["models"]
    model = next(m for m in models if m["name"] == "stg_cps_asec")
    return {c["name"]: c["description"] for c in model["columns"]}


def test_staging_repeats_the_schema_descriptions() -> None:
    schema, staging = column_descriptions(), _stg_columns()
    assert {c: staging.get(c) for c in schema} == schema


def test_staging_documents_no_source_code() -> None:
    # D-99: a research may lack any source code, and dbt warns on a documented
    # column the view does not have.
    known = set(column_descriptions()) | {"transformed_at"}
    assert {c for c in _stg_columns() if not c.startswith("_prov_")} == known


def test_descriptions_give_meaning_not_method() -> None:
    # D-94: no decision ids, base year or source codes; PCE only names its deflator.
    prov = {c: t for c, t in _stg_columns().items() if c.startswith("_prov_")}
    for column, text in (column_descriptions() | prov).items():
        assert not re.search(r"D-\d|2008|\b[A-Z_]{4,}\b", text), column
        assert column == "gdp_pce_deflator" or "PCE" not in text, column
