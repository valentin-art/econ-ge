from pathlib import Path
from types import SimpleNamespace

import polars as pl
import pytest

from src.cleaning.base import Pipeline
from src.cleaning.context import CleaningContext, TopcodeConfig
from src.cleaning.custom_functions import (
    wage_annual_from_components,
    wage_bottom_code,
    wage_rate_topcode,
    wage_rates,
)
from src.cleaning.steps.registry import STEP_BUILDERS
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


def test_gte_hit_is_replaced_by_threshold_times_multiplier() -> None:
    # D-63: 1996 MAXER 150000: 300000 >= 150000 -> 150000 x 1.5 = 225000, + 5000 (no hit)
    result = _run([(1996, 300000.0, 5000.0, 1)])

    assert result["wage_annual_nom"].to_list() == [230000.0]
    assert result["_prov_wage_topcode_hit"].to_list() == [True]


def test_year_without_thresholds_passes_without_multiplier_or_hit() -> None:
    # 2010: no bands yet; 250000 + 50000 unchanged, hit null, not missing.
    result = _run([(2010, 250000.0, 50000.0, 1)])

    assert result["wage_annual_nom"].to_list() == [300000.0]
    assert result["_prov_wage_topcode_hit"].to_list() == [None]
    assert result["_prov_wage_topcode_missing"].to_list() == [False]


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


def _production_context() -> CleaningContext:
    return CleaningContext.from_config(
        config_dir=PRODUCTION,
        source="ipums_cps_asec",
        crosswalks_dir=PRODUCTION.parent / "crosswalks",
    )


def _capped(rows: list[tuple], context: CleaningContext | None = None) -> pl.DataFrame:
    """Rows are (survey_year, wage_nom_wk, wage_nom_hr, deflator)."""
    year, wk, hr, defl = zip(*rows, strict=True)
    df = pl.DataFrame(
        {
            "survey_year": year,
            "wage_nom_wk": wk,
            "wage_nom_hr": hr,
            "gdp_pce_deflator": defl,
            "wage_real_hr": [
                None if h is None or d is None else h * d
                for h, d in zip(hr, defl, strict=True)
            ],
        },
        schema={
            "survey_year": pl.Int16,
            "wage_nom_wk": pl.Float64,
            "wage_nom_hr": pl.Float64,
            "gdp_pce_deflator": pl.Float64,
            "wage_real_hr": pl.Float64,
        },
    )
    return wage_rate_topcode(
        df,
        context or _production_context(),
        topcode_key_groups=[["wage"], ["wage_longest_job", "wage_other"]],
        deflator_column="gdp_pce_deflator",
    )


def test_rate_flag_boundary_1964_1965_uses_90000_then_99900() -> None:
    # limit 90000 x 1.5 = 135000 (wk 3375, hr 96.43); 99900 x 1.5 = 149850 (wk 3746.25, hr 107.04)
    out = _capped([(1964, 3500.0, 100.0, 1.0), (1965, 3500.0, 100.0, 1.0)])
    assert out["_prov_wage_rate_topcode_wk"].to_list() == [True, False]
    assert out["_prov_wage_rate_topcode_hr"].to_list() == [True, False]


def test_rate_flag_boundary_1967_1968() -> None:
    # 1967: 149850 / 40 = 3746.25; 1968: 50000 x 1.5 / 40 = 1875
    out = _capped([(1967, 3000.0, 1.0, 1.0), (1968, 3000.0, 1.0, 1.0)])
    assert out["_prov_wage_rate_topcode_wk"].to_list() == [False, True]


def test_rate_flag_boundary_1987_1988_adds_the_component_topcodes() -> None:
    # 1987: 99999 x 1.5 / 40 = 3749.9625; 1988: (99999 + 99999) x 1.5 / 40 = 7499.925
    out = _capped([(1987, 5000.0, 1.0, 1.0), (1988, 5000.0, 1.0, 1.0)])
    assert out["_prov_wage_rate_topcode_wk"].to_list() == [True, False]


def test_rate_flag_2009_limit_adds_the_2009_component_topcodes() -> None:
    # 2009: (200000 + 35000) x 1.5 / 40 = 8812.5; equal is not flagged
    out = _capped([(2009, 8812.5, 1.0, 1.0), (2009, 8812.6, 1.0, 1.0)])
    assert out["_prov_wage_rate_topcode_wk"].to_list() == [False, True]


def test_rate_equal_to_the_limit_is_not_flagged() -> None:
    # 1996: (150000 + 25000) x 1.5 = 262500; / 40 = 6562.5; / 1400 = 187.5
    out = _capped(
        [(1996, 6562.5, 187.5, 1.0), (1996, 6562.6, 187.6, 1.0)],
    )
    assert out["_prov_wage_rate_topcode_wk"].to_list() == [False, True]
    assert out["_prov_wage_rate_topcode_hr"].to_list() == [False, True]


def test_hourly_cap_value_and_recomputed_real_hourly() -> None:
    # 1964: cap = 135000 / 1400; real = cap x 2. Weekly wage is not capped.
    out = _capped([(1964, 9000.0, 200.0, 2.0)]).row(0, named=True)
    assert out["wage_nom_hr"] == pytest.approx(135000 / 1400)
    assert out["wage_real_hr"] == pytest.approx(2 * 135000 / 1400)
    assert out["wage_nom_wk"] == 9000.0


def test_unflagged_hourly_wage_is_unchanged() -> None:
    out = _capped([(1965, 100.0, 100.0, 2.0)]).row(0, named=True)
    assert out["wage_nom_hr"] == 100.0
    assert out["wage_real_hr"] == 200.0


def test_cap_with_null_deflator_gives_null_real_hourly() -> None:
    out = _capped([(1964, 9000.0, 200.0, None)]).row(0, named=True)
    assert out["wage_nom_hr"] == pytest.approx(135000 / 1400)
    assert out["wage_real_hr"] is None


def test_null_rates_give_null_flags() -> None:
    out = _capped([(1996, None, None, 1.0), (1996, 100.0, None, 1.0)])
    assert out["_prov_wage_rate_topcode_wk"].to_list() == [None, False]
    assert out["_prov_wage_rate_topcode_hr"].to_list() == [None, None]
    assert out["wage_nom_hr"].to_list() == [None, None]


def test_uncovered_year_gives_null_flags_and_no_cap() -> None:
    # 2010: no key covers it yet (uncovered_years: warning).
    out = _capped([(2010, 1e9, 1e9, 1.0)]).row(0, named=True)
    assert out["_prov_wage_rate_topcode_wk"] is None
    assert out["_prov_wage_rate_topcode_hr"] is None
    assert out["wage_nom_hr"] == 1e9


def _config(multiplier: float, policy: str = "warning") -> TopcodeConfig:
    return TopcodeConfig(
        multiplier=multiplier,
        uncovered_years=policy,
        bands=[{"start_year": 1990, "end_year": 1990, "threshold": 1000}],
    )


def test_keys_disagreeing_on_the_multiplier_raise() -> None:
    context = SimpleNamespace(topcode={"a": _config(1.5), "b": _config(1.0)})
    df = pl.DataFrame(
        {"survey_year": [1990], "wage_nom_wk": [1.0], "wage_nom_hr": [1.0]}
    )
    with pytest.raises(ValueError, match="disagree"):
        wage_rate_topcode(
            df,
            context,  # type: ignore[arg-type]
            topcode_key_groups=[["a", "b"]],
            deflator_column="d",
        )


def test_uncovered_year_with_error_policy_raises() -> None:
    context = SimpleNamespace(topcode={"a": _config(1.5, "error")})
    df = pl.DataFrame(
        {"survey_year": [1991], "wage_nom_wk": [1.0], "wage_nom_hr": [1.0]}
    )
    with pytest.raises(ValueError, match="1991"):
        wage_rate_topcode(
            df,
            context,  # type: ignore[arg-type]
            topcode_key_groups=[["a"]],
            deflator_column="d",
        )


def test_group_covering_a_year_only_partly_raises() -> None:
    other = TopcodeConfig(
        multiplier=1.5,
        uncovered_years="warning",
        bands=[{"start_year": 1995, "end_year": 1995, "threshold": 1000}],
    )
    context = SimpleNamespace(topcode={"a": _config(1.5), "b": other})
    df = pl.DataFrame(
        {"survey_year": [1990], "wage_nom_wk": [1.0], "wage_nom_hr": [1.0]}
    )
    with pytest.raises(ValueError, match=r"1990.*\['a'\].*\['a', 'b'\]"):
        wage_rate_topcode(
            df,
            context,  # type: ignore[arg-type]
            topcode_key_groups=[["a", "b"]],
            deflator_column="d",
        )


D1982 = 89.170 / 44.771  # gdp_pce values[1982], base 2008 (D-65): 1.991691


def _low(rows: list[tuple], **params) -> pl.DataFrame:
    """Rows are (wage_nom_wk, usual_hours, deflator), run as step `wage_low`."""
    wk, hours, defl = zip(*rows, strict=True)
    df = pl.DataFrame(
        {"wage_nom_wk": wk, "usual_hours": hours, "gdp_pce_deflator": defl},
        schema={
            "wage_nom_wk": pl.Float64,
            "usual_hours": pl.Float64,
            "gdp_pce_deflator": pl.Float64,
        },
    )
    args = {
        "deflator_key": "gdp_pce",
        "dollar_year": 1982,
        "weekly": 40,
        "hourly": 1.0,
        "suffix": "",
        "deflator_column": "gdp_pce_deflator",
    } | params
    return wage_bottom_code(df, _production_context(), **args)


def test_weekly_flag_above_below_and_at_the_threshold() -> None:
    # threshold 40 x D1982 = 79.6676; real wage = wk x deflator
    # 79.5 x 1 below; 80.0 x 1 above; 40 x D1982 x 1 equal (strict, not flagged);
    # 39.5 x 2 = 79 < 79.67 flagged; 45 x 2 = 90 not
    out = _low(
        [
            (79.5, 40.0, 1.0),
            (80.0, 40.0, 1.0),
            (40 * D1982, 40.0, 1.0),
            (39.5, 40.0, 2.0),
            (45.0, 40.0, 2.0),
        ]
    )
    assert out["wage_low_wk"].to_list() == [True, False, False, True, False]


def test_hourly_flag_uses_wk_over_hours_and_is_strict_at_the_threshold() -> None:
    # threshold 1.0 x D1982 = 1.9917; hourly = wk / hours x deflator
    # 79 / 40 = 1.975 below; 80 / 40 = 2.0 above; wk = D1982, 1 hour: equal, not flagged
    out = _low([(79.0, 40.0, 1.0), (80.0, 40.0, 1.0), (D1982, 1.0, 1.0)])
    assert out["wage_low_hr"].to_list() == [True, False, False]


def test_hourly_flag_is_not_the_capped_hourly_wage() -> None:
    # The flag is built from wage_nom_wk; a capped wage_nom_hr column is ignored.
    df = pl.DataFrame(
        {
            "wage_nom_wk": [79.0],
            "usual_hours": [40.0],
            "gdp_pce_deflator": [1.0],
            "wage_nom_hr": [1000.0],
        }
    )
    out = wage_bottom_code(
        df,
        _production_context(),
        deflator_key="gdp_pce",
        deflator_column="gdp_pce_deflator",
        dollar_year=1982,
        weekly=40,
        hourly=1.0,
    )
    assert out["wage_low_hr"].to_list() == [True]  # 79 / 40 = 1.975 < 1.9917


def test_threshold_uses_53_615_not_the_3_615_typo() -> None:
    # aa_clean's 3.615 typo (for 53.615) would give 1.0 x 109.031 / 3.615 = 30.2
    # per hour in 1976-78; corrected, 100 / 40 = 2.5 > 1.9917 is not low, weekly 100 > 79.67.
    out = _low([(100.0, 40.0, 1.0)])
    assert out["wage_low_wk"].to_list() == [False]
    assert out["wage_low_hr"].to_list() == [False]


def test_null_rate_deflator_or_hours_give_null() -> None:
    out = _low(
        [
            (None, 40.0, 1.0),  # no weekly wage
            (50.0, 40.0, None),  # no deflator
            (50.0, None, 1.0),  # no hours: weekly defined, hourly null
            (50.0, 0.0, 1.0),  # hours 0: hourly null
        ]
    )
    assert out["wage_low_wk"].to_list() == [None, None, True, True]  # 50 < 79.67
    assert out["wage_low_hr"].to_list() == [None, None, None, None]


def test_km_variant_uses_67_and_1_675_and_the_suffix() -> None:
    # km thresholds: 67 x D1982 = 133.44, 1.675 x D1982 = 3.3361
    # wk 120, 40 h: 120 < 133.44 and 3.0 < 3.336 -> flagged; non-km: 120 > 79.67, 3.0 > 1.99
    rows = [(120.0, 40.0, 1.0)]
    km = _low(rows, weekly=67, hourly=1.675, suffix="_km")
    assert km["wage_low_wk_km"].to_list() == [True]
    assert km["wage_low_hr_km"].to_list() == [True]
    assert "wage_low_wk" not in km.columns
    plain = _low(rows)
    assert plain["wage_low_wk"].to_list() == [False]
    assert plain["wage_low_hr"].to_list() == [False]


def _allocation(rows: list[tuple]) -> list[bool | None]:
    """Rows are (YEAR, SRCEARN, QINCWAGE, QINCLONG, QOINCWAGE), run through the
    four wage allocation steps of the production pipeline.yaml.
    """
    context = CleaningContext.from_config(
        config_dir=PRODUCTION,
        source="ipums_cps_asec",
        crosswalks_dir=PRODUCTION.parent / "crosswalks",
    )
    names = [
        "wage_allocation",
        "longest_job_allocation",
        "other_wage_allocation",
        "wage_allocation_from_components",
    ]
    steps = {
        s.name: s
        for s in Pipeline.from_config(PRODUCTION / "pipeline.yaml", STEP_BUILDERS).steps
    }
    columns = ["YEAR", "SRCEARN", "QINCWAGE", "QINCLONG", "QOINCWAGE"]
    df = pl.DataFrame(
        rows, schema=dict.fromkeys(columns, pl.Int64), orient="row"
    ).with_columns(survey_year=pl.col("YEAR"))
    for name in names:
        df, _ = steps[name].apply(df, context)
    return df["_prov_wage_allocation_allocated"].to_list()


@pytest.mark.parametrize(
    ("qinclong", "qoincwage", "expected"),
    [
        (0, 0, False),
        (1, 0, True),
        (2, 0, True),
        (3, 0, True),
        (0, 1, True),
        (None, 1, True),
        (None, 0, None),
        (0, None, None),
    ],
)
def test_wage_earner_allocation_comes_from_either_component(
    qinclong: int | None, qoincwage: int | None, expected: bool | None
) -> None:
    assert _allocation([(1995, 1, None, qinclong, qoincwage)]) == [expected]


@pytest.mark.parametrize("srcearn", [2, None])
def test_non_wage_srcearn_is_not_allocated(srcearn: int | None) -> None:
    assert _allocation([(1995, srcearn, None, 3, 1)]) == [False]


def test_qincwage_stays_before_1988_and_is_ignored_from_1988() -> None:
    rows = [
        (1987, None, 1, None, None),
        (1988, 1, 1, 0, 0),
        (1988, 1, 0, 1, 0),
    ]
    assert _allocation(rows) == [True, False, True]
