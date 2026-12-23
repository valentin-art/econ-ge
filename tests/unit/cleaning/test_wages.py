from pathlib import Path

import polars as pl

from src.cleaning.context import CleaningContext
from src.cleaning.custom_functions import wage_annual_from_components, wage_rates
from src.cleaning.steps.topcode_adjuster import TopcodeAdjuster

PRODUCTION = Path(__file__).parents[3] / "config" / "cleaning" / "cps"
MISSING = [99999998, 99999999]


def _run(rows: list[tuple]) -> pl.DataFrame:
    """Rows are (YEAR, INCLONGJ, OINCWAGE, SRCEARN), run through the production
    component topcode configs and the combining function.
    """
    context = CleaningContext.from_config(
        config_dir=PRODUCTION,
        source="ipums_cps_asec",
        crosswalks_dir=PRODUCTION.parent / "crosswalks",
    )
    year, longest, other, src = zip(*rows, strict=True)
    df = pl.DataFrame(
        {
            "YEAR": year,
            "survey_year": year,
            "INCLONGJ": longest,
            "OINCWAGE": other,
            "SRCEARN": src,
            "wage_annual_nom": [None] * len(rows),
            "_prov_wage_topcode_hit": [None] * len(rows),
            "_prov_wage_topcode_missing": [False] * len(rows),
        },
        schema_overrides={
            "INCLONGJ": pl.Float64,
            "OINCWAGE": pl.Float64,
            "wage_annual_nom": pl.Float64,
            "_prov_wage_topcode_hit": pl.Boolean,
        },
    )
    for name, column, key, output in [
        ("longest_job_topcode", "INCLONGJ", "wage_longest_job", "wage_longest_job_nom"),
        ("other_wage_topcode", "OINCWAGE", "wage_other", "wage_other_nom"),
    ]:
        step = TopcodeAdjuster(
            name,
            column=column,
            topcode_key=key,
            output_column=output,
            year_range={"start_year": 1988, "end_year": 2025},
            missing_values=MISSING,
        )
        df, _ = step.apply(df, context)
    return wage_annual_from_components(
        df, context, first_year=1988, wage_srcearn_codes=[1]
    )


def test_components_sum_with_each_topcode_and_multiplier() -> None:
    # MAXER 99999 / MAXWG 99999 in 1988; 150000 / 25000 in 1996; 200000 / 35000 in 2003.
    # 1988: 99999 >= 99999 hit -> 149998.5; + 5000 (no hit)         = 154998.5
    # 1996: 100000 < 150000 no hit; 25000 >= 25000 hit -> 37500    = 137500
    # 2003: 200000 hit -> 300000; 34999 < 35000 no hit             = 334999
    result = _run(
        [
            (1988, 99999.0, 5000.0, 1),
            (1996, 100000.0, 25000.0, 1),
            (2003, 200000.0, 34999.0, 1),
        ]
    )

    assert result["wage_annual_nom"].to_list() == [154998.5, 137500.0, 334999.0]
    assert result["_prov_wage_topcode_hit"].to_list() == [True, True, True]
    assert result["_prov_wage_topcode_missing"].to_list() == [False] * 3


def test_no_hit_in_either_component_is_false() -> None:
    result = _run([(1996, 100000.0, 24999.0, 1)])

    assert result["wage_annual_nom"].to_list() == [124999.0]
    assert result["_prov_wage_topcode_hit"].to_list() == [False]


def test_non_wage_longest_job_contributes_zero_and_its_flags_are_ignored() -> None:
    # SRCEARN 2 (self-employed): the topcoded 150000 is dropped, the wage is OINCWAGE only.
    result = _run([(1996, 150000.0, 1000.0, 2)])

    assert result["wage_annual_nom"].to_list() == [1000.0]
    assert result["_prov_wage_topcode_hit"].to_list() == [False]


def test_missing_code_in_a_needed_component_gives_null_and_missing_flag() -> None:
    result = _run(
        [
            (1990, 99999999.0, 100.0, 1),  # longest job missing
            (1990, 20000.0, 99999998.0, 1),  # other wage missing
            (1990, 99999999.0, 100.0, 2),  # missing longest job not needed: 0 + 100
            (1988, 99999999.0, 99999.0, 1),  # other wage hit, but the wage is null
        ]
    )

    assert result["wage_annual_nom"].to_list() == [None, None, 100.0, None]
    assert result["_prov_wage_topcode_missing"].to_list() == [True, True, False, True]
    assert result["_prov_wage_topcode_hit"].to_list() == [None, None, False, None]


def test_null_component_gives_null_wage() -> None:
    result = _run([(1990, None, 100.0, 1), (1990, 20000.0, None, 1)])

    assert result["wage_annual_nom"].to_list() == [None, None]
    assert result["_prov_wage_topcode_hit"].to_list() == [None, None]


def test_rows_before_first_year_are_unchanged() -> None:
    # 1987 keeps the INCWAGE-based value and flags set by wage_topcode.
    context = CleaningContext.from_config(
        config_dir=PRODUCTION,
        source="ipums_cps_asec",
        crosswalks_dir=PRODUCTION.parent / "crosswalks",
    )
    df = pl.DataFrame(
        {
            "survey_year": [1987],
            "SRCEARN": [1],
            "wage_annual_nom": [1234.0],
            "wage_longest_job_nom": [
                None,
            ],
            "wage_other_nom": [None],
            "_prov_wage_topcode_hit": [True],
            "_prov_wage_topcode_missing": [False],
            "_prov_longest_job_topcode_hit": [None],
            "_prov_longest_job_topcode_missing": [False],
            "_prov_other_wage_topcode_hit": [None],
            "_prov_other_wage_topcode_missing": [False],
        },
        schema_overrides={
            "wage_longest_job_nom": pl.Float64,
            "wage_other_nom": pl.Float64,
            "_prov_longest_job_topcode_hit": pl.Boolean,
            "_prov_other_wage_topcode_hit": pl.Boolean,
        },
    )

    result = wage_annual_from_components(
        df, context, first_year=1988, wage_srcearn_codes=[1]
    )

    assert result["wage_annual_nom"].to_list() == [1234.0]
    assert result["_prov_wage_topcode_hit"].to_list() == [True]
    assert result["_prov_wage_topcode_missing"].to_list() == [False]


def _rates(rows: list[tuple]) -> pl.DataFrame:
    """Rows are (wage_annual_nom, weeks_worked, usual_hours, deflator)."""
    wage, weeks, hours, defl = zip(*rows, strict=True)
    df = pl.DataFrame(
        {
            "wage_annual_nom": wage,
            "weeks_worked": weeks,
            "usual_hours": hours,
            "gdp_pce_deflator": defl,
        },
        schema={
            c: pl.Float64
            for c in [
                "wage_annual_nom",
                "weeks_worked",
                "usual_hours",
                "gdp_pce_deflator",
            ]
        },
    )
    return wage_rates(df, None, deflator_column="gdp_pce_deflator")  # type: ignore[arg-type]


def test_rates_nominal_and_real_values() -> None:
    row = _rates([(26000.0, 52.0, 40.0, 1.5)]).row(0, named=True)
    assert row["wage_nom_wk"] == 500.0  # 26000 / 52
    assert row["wage_nom_hr"] == 12.5  # 500 / 40
    assert row["wage_real_wk"] == 750.0  # 500 * 1.5
    assert row["wage_real_hr"] == 18.75  # 12.5 * 1.5


def test_rates_zero_weeks_or_zero_wage_give_null() -> None:
    out = _rates([(26000.0, 0.0, 40.0, 1.0), (0.0, 52.0, 40.0, 1.0)])
    for column in ["wage_nom_wk", "wage_nom_hr", "wage_real_wk", "wage_real_hr"]:
        assert out[column].to_list() == [None, None]


def test_rates_null_or_zero_hours_give_weekly_only() -> None:
    out = _rates([(26000.0, 52.0, None, 2.0), (26000.0, 52.0, 0.0, 2.0)])
    assert out["wage_nom_wk"].to_list() == [500.0, 500.0]
    assert out["wage_real_wk"].to_list() == [1000.0, 1000.0]  # 500 * 2
    assert out["wage_nom_hr"].to_list() == [None, None]
    assert out["wage_real_hr"].to_list() == [None, None]


def test_rates_bridged_weeks_and_imputed_hours_pre_1976() -> None:
    # Fractional bridged weeks 40.5 and imputed hours 37.5 are used as they are.
    row = _rates([(8100.0, 40.5, 37.5, 0.5)]).row(0, named=True)
    assert row["wage_nom_wk"] == 200.0  # 8100 / 40.5
    assert row["wage_nom_hr"] == 200.0 / 37.5
    assert row["wage_real_wk"] == 100.0  # 200 * 0.5


def test_rates_null_deflator_keeps_nominal_nulls_real() -> None:
    row = _rates([(26000.0, 52.0, 40.0, None)]).row(0, named=True)
    assert row["wage_nom_wk"] == 500.0
    assert row["wage_nom_hr"] == 12.5
    assert row["wage_real_wk"] is None
    assert row["wage_real_hr"] is None


def test_rates_self_employed_row_gets_a_rate() -> None:
    df = pl.DataFrame(
        {
            "self_employed": [True],
            "wage_annual_nom": [10400.0],
            "weeks_worked": [52.0],
            "usual_hours": [40.0],
            "gdp_pce_deflator": [1.0],
        }
    )
    out = wage_rates(df, None, deflator_column="gdp_pce_deflator")  # type: ignore[arg-type]
    assert out["wage_nom_wk"].to_list() == [200.0]  # 10400 / 52
    assert out["wage_nom_hr"].to_list() == [5.0]  # 200 / 40
