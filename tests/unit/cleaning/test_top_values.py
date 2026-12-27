"""Top values of `inequality`: thresholds, hit records, Pareto tail, cap (D-108..D-110)."""

import math
from pathlib import Path
from typing import Any

import polars as pl
import pytest

from src.cleaning.base import Pipeline, StepReport
from src.cleaning.context import CleaningContext
from src.cleaning.functions.top_values import hourly_wage_cap, pareto_top_values
from src.cleaning.steps.function_step import FunctionResult
from src.cleaning.steps.registry import STEP_BUILDERS
from src.cleaning.wages import wage_rate_topcode

ROOT = Path(__file__).parents[3] / "config" / "cleaning"
CONTEXT = CleaningContext.from_config(
    config_dir=ROOT / "inequality",
    source="ipums_cps_asec",
    crosswalks_dir=ROOT / "crosswalks",
)
PIPELINE = Pipeline.from_config(ROOT / "inequality" / "pipeline.yaml", STEP_BUILDERS)
STEPS = {step.name: step for step in PIPELINE.steps}

# adjuster step: (input column, output column)
ADJUSTERS = {
    "wage_topcode": ("INCWAGE", "wage_annual_nom"),
    "longest_job_topcode": ("INCLONGJ", "earn_longest_job_nom"),
    "other_wage_topcode": ("OINCWAGE", "wage_other_nom"),
}

# (first year, last year, threshold), as the ticket states them
THRESHOLDS = {
    "wage_topcode": [
        (1962, 1967, 99999),
        (1968, 1981, 50000),
        (1982, 1984, 75000),
        (1985, 1987, 99999),
    ],
    "longest_job_topcode": [
        (1988, 1995, 99999),
        (1996, 2002, 150000),
        (2003, 2010, 200000),
        (2011, 2014, 250000),
        (2015, 2015, 280000),
        (2016, 2018, 300000),
        (2019, 2019, 310000),
        (2020, 2020, 360000),
        (2021, 2021, 350000),
        (2022, 2023, 400000),
        (2024, 2024, 415000),
        (2025, 2025, 458000),
    ],
    "other_wage_topcode": [
        (1988, 1995, 99999),
        (1996, 2002, 25000),
        (2003, 2010, 35000),
        (2011, 2011, 47000),
        (2012, 2013, 50000),
        (2014, 2014, 46000),
        (2015, 2015, 56000),
        (2016, 2017, 55000),
        (2018, 2018, 56000),
        (2019, 2019, 60000),
        (2020, 2020, 70000),
        (2021, 2021, 65000),
        (2022, 2022, 75000),
        (2023, 2023, 83991),
        (2024, 2024, 85000),
        (2025, 2025, 90000),
    ],
}


def _run(step: str, years: list[int], values: list[int | None]) -> pl.DataFrame:
    column = ADJUSTERS[step][0]
    df = pl.DataFrame(
        {"YEAR": years, column: values}, schema={"YEAR": pl.Int64, column: pl.Int64}
    )
    for name in (step, f"{step}_mark"):
        df, _ = STEPS[name].apply(df, CONTEXT)
    return df


@pytest.mark.parametrize("step", ADJUSTERS)
def test_every_year_has_its_threshold(step: str) -> None:
    expected = {
        year: float(t)
        for start, end, t in THRESHOLDS[step]
        for year in range(start, end + 1)
    }
    years = list(expected)

    df = _run(step, years, [1] * len(years))

    assert df[f"_prov_{step}_threshold"].to_list() == list(expected.values())


@pytest.mark.parametrize(
    ("key", "first_year", "last_year"),
    [
        ("wage", 1962, 1987),
        ("wage_longest_job", 1988, 2025),
        ("wage_other", 1988, 2025),
    ],
)
def test_the_config_covers_its_years(key: str, first_year: int, last_year: int) -> None:
    config = CONTEXT.topcode[key]
    covered = [
        year
        for band in config.thresholds
        for year in range(band.start_year, band.end_year + 1)
    ]

    assert sorted(covered) == list(range(first_year, last_year + 1))
    assert (config.multiplier, config.uncovered_years) == (1.0, "error")


@pytest.mark.parametrize(
    ("step", "year", "threshold", "hit_at_threshold"),
    [
        ("longest_job_topcode", 1995, 99999, True),
        ("longest_job_topcode", 1996, 150000, False),
        ("longest_job_topcode", 2010, 200000, False),
        ("longest_job_topcode", 2011, 250000, True),
        ("other_wage_topcode", 1995, 99999, True),
        ("other_wage_topcode", 1996, 25000, False),
        ("other_wage_topcode", 2010, 35000, False),
        ("other_wage_topcode", 2011, 47000, True),
    ],
)
def test_a_value_equal_to_the_threshold(
    step: str, year: int, threshold: int, hit_at_threshold: bool
) -> None:
    df = _run(step, [year] * 3, [threshold - 1, threshold, threshold + 1])

    assert df[f"_prov_{step}_hit"].to_list() == [False, hit_at_threshold, True]
    assert df[f"_prov_{step}_method"].to_list() == [
        None,
        "delivered" if hit_at_threshold else None,
        "delivered",
    ]
    assert df[f"_prov_{step}_threshold"].to_list() == [threshold] * 3
    # multiplier 1.0: every value is kept (D-64)
    assert df[ADJUSTERS[step][1]].to_list() == [
        threshold - 1,
        threshold,
        threshold + 1,
    ]


def test_wage_hits_before_1988() -> None:
    df = _run(
        "wage_topcode",
        [1965, 1965, 1967, 1968, 1975],
        [99900, 99999, 50000, 50000, 50000],
    )

    assert df["_prov_wage_topcode_hit"].to_list() == [False, True, False, True, True]


@pytest.mark.parametrize(
    ("step", "covered_year", "outside_year"),
    [
        ("wage_topcode", 1980, 1988),
        ("longest_job_topcode", 2000, 1987),
        ("other_wage_topcode", 2000, 1987),
    ],
)
def test_no_record_where_the_hit_flag_is_null(
    step: str, covered_year: int, outside_year: int
) -> None:
    df = _run(
        step,
        [covered_year, covered_year, covered_year, outside_year],
        [None, 99999998, 99999999, 500000],
    )

    for suffix in ("hit", "threshold", "method"):
        assert df[f"_prov_{step}_{suffix}"].to_list() == [None] * 4
    assert df.schema[f"_prov_{step}_threshold"] == pl.Float64
    assert df.schema[f"_prov_{step}_method"] == pl.String


def test_a_gt_hit_is_counted_with_gte_match() -> None:
    df = pl.DataFrame({"YEAR": [2000, 2000], "INCLONGJ": [150000, 150001]})

    _, report = STEPS["longest_job_topcode"].apply(df, CONTEXT)

    assert report.branches_taken["gte_match"] == 1
    assert report.branches_taken["in_band_not_hit"] == 1


@pytest.mark.parametrize("step", ADJUSTERS)
def test_each_mark_step_follows_its_adjuster(step: str) -> None:
    names = [s.name for s in PIPELINE.steps]

    assert names[names.index(step) + 1] == f"{step}_mark"


def test_no_rate_cap() -> None:
    assert "wage_rate_topcode" not in STEPS


KEY_GROUPS = [["wage"], ["wage_longest_job", "wage_other"]]


def _rates(years: list[int], hourly: list[float | None]) -> pl.DataFrame:
    return pl.DataFrame(
        {
            "survey_year": years,
            "wage_nom_wk": [1e6] * len(years),
            "wage_nom_hr": hourly,
            "gdp_pce_deflator": [2.0] * len(years),
            "wage_real_hr": [None if h is None else h * 2.0 for h in hourly],
        },
        schema={
            "survey_year": pl.Int16,
            "wage_nom_wk": pl.Float64,
            "wage_nom_hr": pl.Float64,
            "gdp_pce_deflator": pl.Float64,
            "wage_real_hr": pl.Float64,
        },
    )


def _cap(df: pl.DataFrame, cap: str = "topcode") -> pl.DataFrame:
    return hourly_wage_cap(
        df,
        CONTEXT,
        cap=cap,
        multiplier=1.5,
        last_year=2009,
        topcode_key_groups=KEY_GROUPS,
        deflator_column="gdp_pce_deflator",
    )


def test_the_configured_cap_is_off() -> None:
    df = _rates([1965, 2009, 2009], [1e6, 1e6, None])

    out, _ = STEPS["hourly_cap"].apply(df, CONTEXT)

    assert out.drop("_prov_hourly_cap").equals(df)
    assert out["_prov_hourly_cap"].to_list() == [False, False, None]


def test_the_cap_follows_wage_rates() -> None:
    names = [s.name for s in PIPELINE.steps]

    assert names[names.index("wage_rates") + 1] == "hourly_cap"


def test_an_unknown_cap_raises() -> None:
    with pytest.raises(ValueError, match="'rate'"):
        _cap(_rates([2000], [10.0]), cap="rate")


def test_topcode_cap_through_last_year_only() -> None:
    # 2009: (200000 + 35000) x 1.5 / 1400 = 251.785714...
    limit = 235000 * 1.5 / 1400

    out = _cap(
        _rates([2009, 2009, 2009, 2010, 2009], [limit + 1, limit, 100.0, 1e6, None])
    )

    assert out["_prov_hourly_cap"].to_list() == [True, False, False, False, None]
    assert out["wage_nom_hr"].to_list() == [limit, limit, 100.0, 1e6, None]
    assert out["wage_real_hr"].to_list() == [2 * limit, 2 * limit, 200.0, 2e6, None]
    assert out["wage_nom_wk"].to_list() == [1e6] * 5


def test_a_year_after_last_year_alone_is_not_capped() -> None:
    out = _cap(_rates([2010], [1e6]))

    assert out["wage_nom_hr"].to_list() == [1e6]
    assert out["_prov_hourly_cap"].to_list() == [False]


def test_the_cap_sums_both_component_thresholds_from_1988() -> None:
    # 1987: 99999 x 1.5 / 1400; 1988: (99999 + 99999) x 1.5 / 1400
    out = _cap(_rates([1987, 1988], [1000.0, 1000.0]))

    assert out["wage_nom_hr"].to_list() == pytest.approx(
        [99999 * 1.5 / 1400, 199998 * 1.5 / 1400]
    )


def test_the_cap_equals_the_rate_topcode_on_equal_thresholds() -> None:
    context = CONTEXT.model_copy(
        update={
            "topcode_": {
                key: config.model_copy(update={"multiplier": 1.5})
                for key, config in CONTEXT.topcode.items()
            }
        }
    )
    years = [year for year in range(1962, 2010) for _ in range(2)]
    df = _rates(years, [10.0, 1e6] * 48)

    expected = wage_rate_topcode(
        df,
        context,
        topcode_key_groups=KEY_GROUPS,
        deflator_column="gdp_pce_deflator",
    )
    out = _cap(df)

    assert out["wage_nom_hr"].to_list() == expected["wage_nom_hr"].to_list()
    assert out["wage_real_hr"].to_list() == expected["wage_real_hr"].to_list()
    assert out["_prov_hourly_cap"].to_list() == [False, True] * 48


# D-108. Positive values of wage earners, weights in brackets: 10 (6), 20 (2), 40 (1),
# 80 = T, hit (1). Shares 0.6, 0.8, so at quantile 0.7 lo = 20.
# alpha = (2 + 1) / (2 ln1 + 1 ln2 + 1 ln4) = 3 / (3 ln2) = 1 / ln2.
SMALL = [(10, 6.0, False), (20, 2.0, False), (40, 1.0, False), (80, 1.0, True)]
ALPHA = 1 / math.log(2)


def _wages(
    rows: list[tuple],
    *,
    year: int = 1980,
    worker: bool | None = True,
    threshold: float = 80.0,
    first_serial: int = 1,
) -> pl.DataFrame:
    """Rows of (value, weight, hit) as the mark step leaves them."""
    values, weights, hits = zip(*rows, strict=True)
    n = len(rows)
    return pl.DataFrame(
        {
            "survey_year": [year] * n,
            "SERIAL": list(range(first_serial, first_serial + n)),
            "PERNUM": [1] * n,
            "weight": list(weights),
            "wage_worker": [worker] * n,
            "wage_annual_nom": [float(v) for v in values],
            "_prov_wage_topcode_hit": list(hits),
            "_prov_wage_topcode_threshold": [threshold] * n,
            "_prov_wage_topcode_method": ["delivered" if h else None for h in hits],
        },
        schema={
            "survey_year": pl.Int16,
            "SERIAL": pl.Int64,
            "PERNUM": pl.Int64,
            "weight": pl.Float64,
            "wage_worker": pl.Boolean,
            "wage_annual_nom": pl.Float64,
            "_prov_wage_topcode_hit": pl.Boolean,
            "_prov_wage_topcode_threshold": pl.Float64,
            "_prov_wage_topcode_method": pl.String,
        },
    )


def _tail(df: pl.DataFrame, **changed: Any) -> FunctionResult:
    params: dict[str, Any] = {"value": "draw", "quantile": 0.7, "seed": 1, **changed}
    tail = {
        "name": "wage_topcode",
        "topcode_step": "wage_topcode",
        "column": "wage_annual_nom",
        "fit_flag": "wage_worker",
        "start_year": 1962,
        "end_year": 1987,
    }
    return pareto_top_values(df, CONTEXT, tails=[tail], **params)


def _fits(result: FunctionResult | StepReport) -> Any:
    return result.fits["tails"]


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        # T alpha / (alpha - 1) = 80 / (1 - ln2); T e^(1/alpha) = 80 x 2
        ("mean", 80 / (1 - math.log(2))),
        ("mean_log", 160.0),
    ],
)
def test_the_tail_mean_and_mean_log(value: str, expected: float) -> None:
    out = _tail(_wages(SMALL), value=value)

    assert out.df["wage_annual_nom"].to_list() == pytest.approx([10, 20, 40, expected])
    assert out.df["_prov_wage_topcode_method"].to_list() == [None] * 3 + ["pareto"]
    fit = _fits(out)[0]
    assert fit["alpha"] == pytest.approx(ALPHA)
    assert {k: v for k, v in fit.items() if k != "alpha"} == {
        "name": "wage_topcode",
        "topcode_step": "wage_topcode",
        "year": 1980,
        "lo": 20.0,
        "T": 80.0,
        "n": 3,
        "replaced": 1,
    }


def test_a_hit_counts_as_the_threshold_and_the_fit_skips_other_rows() -> None:
    # The hit is delivered above T; the others are outside the fit: not a wage
    # earner, flag unknown, not positive, no weight.
    df = pl.concat(
        [
            _wages([*SMALL[:3], (95, 1.0, True)]),
            _wages([(70, 50.0, False)], worker=False, first_serial=10),
            _wages([(70, 50.0, False)], worker=None, first_serial=11),
            _wages([(0, 50.0, False), (-5, 50.0, False)], first_serial=12),
            _wages([(70, 1.0, False)], first_serial=14).with_columns(
                pl.lit(None, dtype=pl.Float64).alias("weight")
            ),
        ]
    )

    out = _tail(df, value="mean_log")

    assert _fits(out)[0]["alpha"] == pytest.approx(ALPHA)
    assert out.df["wage_annual_nom"].to_list() == pytest.approx(
        [10, 20, 40, 160, 70, 70, 0, -5, 70]
    )


def test_alpha_of_censored_pareto_data() -> None:
    # Quantiles of Pareto(alpha=2, min=1000), the top 2% censored. No sampling
    # noise, only the discreteness of 20,000 points, hence 1%.
    n = 20_000
    threshold = 1000 * 0.02**-0.5
    values = [1000 * (1 - (i + 0.5) / n) ** -0.5 for i in range(n)]
    rows = [(min(v, threshold), 1.0, v >= threshold) for v in values]

    out = _tail(_wages(rows, threshold=threshold), quantile=0.9)

    assert _fits(out)[0]["alpha"] == pytest.approx(2, rel=0.01)


def test_draws_follow_the_tail() -> None:
    # 4,000 hits outside the fit: replaced all the same. ln(draw / T) is
    # exponential with mean and sd 1/alpha, so 5% is three standard errors.
    others = _wages([(80, 1.0, True)] * 4000, worker=False, first_serial=10)

    out = _tail(pl.concat([_wages(SMALL), others]))

    draws = out.df["wage_annual_nom"].tail(4000)
    assert (draws >= 80).all()
    assert draws.n_unique() == 4000
    assert (draws / 80).log().mean() == pytest.approx(1 / ALPHA, rel=0.05)


def test_a_draw_depends_on_the_person_and_the_seed_only() -> None:
    two = [*SMALL, (80, 0.1, True)]
    df = _wages(two)
    # Another year, and a hit outside the fit population.
    extra = pl.concat(
        [
            _wages(SMALL, year=1979),
            _wages([(80, 1.0, True)], worker=False, first_serial=20),
            df.reverse(),
        ]
    )

    alone = _tail(df).df["wage_annual_nom"].to_list()[3:]
    among = (
        _tail(extra)
        .df.filter((pl.col("survey_year") == 1980) & pl.col("SERIAL").is_in([4, 5]))
        .sort("SERIAL")
    )

    assert among["wage_annual_nom"].to_list() == alone
    assert alone[0] != alone[1]
    assert _tail(df, seed=2).df["wage_annual_nom"].to_list()[3:] != alone


@pytest.mark.parametrize(
    "change",
    [
        {"survey_year": 1981},
        {"SERIAL": 5},
        {"PERNUM": 2},
    ],
)
def test_each_key_of_a_person_moves_the_draw(change: dict[str, int]) -> None:
    df = _wages(SMALL)
    moved = df.with_columns(pl.lit(v).alias(k) for k, v in change.items())

    assert _tail(moved).df["wage_annual_nom"][3] != _tail(df).df["wage_annual_nom"][3]


def test_each_year_has_its_own_fit() -> None:
    # 1981: T = 160 with weight 0.5: alpha = 3 / (ln2 + 0.5 ln8) = 3 / (2.5 ln2).
    other = _wages(
        [*SMALL[:3], (160, 0.5, True)], year=1981, threshold=160.0, first_serial=10
    )

    out = _tail(pl.concat([_wages(SMALL), other]), quantile=0.7)

    assert [f["year"] for f in _fits(out)] == [1980, 1981]
    assert [f["alpha"] for f in _fits(out)] == pytest.approx(
        [ALPHA, 3 / (2.5 * math.log(2))]
    )


@pytest.mark.parametrize("year", [1965, 1988])
def test_nothing_to_replace_means_no_fit_and_no_error(year: int) -> None:
    # 1965: no hit; 1988: a hit outside the tail's years. Neither could be fitted.
    rows = [(10, 1.0, year == 1988)]
    df = _wages(rows, year=year)

    out = _tail(df)

    assert out.df.equals(df)
    assert out.fits == {}


def test_a_hit_of_another_method_stays() -> None:
    df = _wages(SMALL).with_columns(
        pl.col("_prov_wage_topcode_method").replace("delivered", "other")
    )

    assert _tail(df).df.equals(df)


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        # half the weight is at T, so lo = T
        ([(10, 1.0, False), (80, 1.0, True), (80, 1.0, True)], "lo=80.0"),
        # lo = 1: alpha = 3 / ln80 < 1
        ([(1, 3.0, False), (80, 1.0, True)], "alpha=0.6"),
        # nothing above lo and no censored weight
        ([(10, 1.0, False)], "alpha=nan"),
        ([(0, 1.0, False)], "no weighted positive value"),
        ([(10, 0.0, False)], "no weighted positive value"),
    ],
)
def test_a_tail_that_cannot_be_fitted_raises(rows: list[tuple], message: str) -> None:
    # The hit to replace is outside the fit population.
    df = pl.concat(
        [_wages(rows), _wages([(80, 1.0, True)], worker=False, first_serial=10)]
    )

    with pytest.raises(
        ValueError, match=f"wage_topcode, survey year 1980: .*{message}"
    ):
        _tail(df)


@pytest.mark.parametrize(
    ("column", "bad"),
    [
        ("survey_year", None),
        ("SERIAL", None),
        ("PERNUM", None),
        ("wage_annual_nom", None),
        ("wage_annual_nom", -80.0),
    ],
)
def test_a_hit_with_a_null_key_or_a_bad_value_raises(column: str, bad: object) -> None:
    df = _wages(SMALL)
    df = df.with_columns(
        pl.when(pl.col("_prov_wage_topcode_hit"))
        .then(pl.lit(bad, dtype=df.schema[column]))
        .otherwise(pl.col(column))
        .alias(column)
    )

    with pytest.raises(ValueError, match="1 hit"):
        _tail(df)


@pytest.mark.parametrize(
    ("params", "message"),
    [
        ({"value": "median"}, "'median'"),
        ({"quantile": 0.0}, "quantile=0.0"),
        ({"quantile": 1.0}, "quantile=1.0"),
    ],
)
def test_an_unknown_setting_raises(params: dict, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        _tail(_wages(SMALL), **params)


_TOPCODE_STEPS = [
    f"{step}{suffix}"
    for step in ("wage_topcode", "longest_job_topcode", "other_wage_topcode")
    for suffix in ("", "_mark")
]


def test_the_configured_tail_replaces_an_adjusted_hit() -> None:
    df = pl.DataFrame(
        {
            "YEAR": [1980] * 20,
            "survey_year": [1980] * 20,
            "SERIAL": list(range(20)),
            "PERNUM": [1] * 20,
            "weight": [1.0] * 20,
            "wage_worker": [True] * 20,
            "INCWAGE": [*range(1000, 20000, 1000), 50000],
            # The component columns are in every year's frame, empty before 1988.
            "SRCEARN": [None] * 20,
            "INCLONGJ": [None] * 20,
            "OINCWAGE": [None] * 20,
        },
        schema_overrides={c: pl.Int64 for c in ("SRCEARN", "INCLONGJ", "OINCWAGE")},
    )
    for name in _TOPCODE_STEPS:
        df, _ = STEPS[name].apply(df, CONTEXT)

    out, report = STEPS["pareto_tail"].apply(df, CONTEXT)

    # 18 of 20 rows reach the 90th percentile at 18000: alpha from 18000, 19000, T.
    alpha = 2 / (math.log(19 / 18) + math.log(50 / 18))
    fit = _fits(report)[0]
    assert fit["alpha"] == pytest.approx(alpha)
    assert out["wage_annual_nom"][19] > 50000
    assert out["INCWAGE"].to_list() == df["INCWAGE"].to_list()


def test_the_tail_precedes_the_annual_wage() -> None:
    names = [s.name for s in PIPELINE.steps]

    assert names.index("pareto_tail") == names.index("wage_annual_from_components") - 1


# Component tails of 1988-93, T = 80 and 200, quantile 0.7, lo = 40 in both groups.
# Wage earners 10, 40, 40, hit: two exact at lo, one censored: alpha = 2 / ln2.
# Others -500, 0, 10, 20, 40, hit: positives only, one exact at lo, one censored:
# alpha = 1 / ln2.
WAGE_ALPHA = 2 / math.log(2)
SELF_ALPHA = 1 / math.log(2)
JOB = "longest_job_topcode"
OTHER = "other_wage_topcode"
COMPONENT_TAILS = [
    {
        "name": "job_wage",
        "topcode_step": JOB,
        "column": "earn_longest_job_nom",
        "srcearn": "wage",
        "fit_flag": "wage_worker",
        "start_year": 1988,
        "end_year": 1993,
    },
    {
        "name": "job_not_wage",
        "topcode_step": JOB,
        "column": "earn_longest_job_nom",
        "srcearn": "not_wage",
        "start_year": 1988,
        "end_year": 1993,
    },
    {
        "name": "other",
        "topcode_step": OTHER,
        "column": "wage_other_nom",
        "alpha_from": "job_wage",
        "start_year": 1988,
        "end_year": 1993,
    },
]


def _components(year: int, *, job_hits: bool = True) -> pl.DataFrame:
    """Rows of (SRCEARN, wage_worker, longest job, other wage), thresholds 80, 200."""
    top = 90.0 if job_hits else 40.0
    rows = [
        (1, True, 10.0, 0.0),
        (1, True, 40.0, 0.0),
        (1, True, 40.0, 0.0),
        (1, True, top, 250.0),
        # Outside the wage fit: a wage code without the flag.
        (1, False, 70.0, 0.0),
        (2, False, -500.0, 0.0),
        (2, False, 0.0, 0.0),
        (3, False, 10.0, 0.0),
        (None, None, 20.0, 0.0),
        (4, False, 40.0, 0.0),
        (None, False, top, 300.0),
    ]
    codes, workers, job, other = zip(*rows, strict=True)
    n = len(rows)
    df = pl.DataFrame(
        {
            "survey_year": [year] * n,
            "SERIAL": list(range(n)),
            "PERNUM": [1] * n,
            "weight": [1.0] * n,
            "SRCEARN": codes,
            "wage_worker": workers,
            "earn_longest_job_nom": job,
            "wage_other_nom": other,
        },
        schema_overrides={"survey_year": pl.Int16, "SRCEARN": pl.Int64},
    )
    for step, column, threshold in (
        (JOB, "earn_longest_job_nom", 80.0),
        (OTHER, "wage_other_nom", 200.0),
    ):
        hit = pl.col(column) >= threshold
        df = df.with_columns(
            hit.alias(f"_prov_{step}_hit"),
            pl.lit(threshold).alias(f"_prov_{step}_threshold"),
            pl.when(hit).then(pl.lit("delivered")).alias(f"_prov_{step}_method"),
        )
    return df


def _component_tails(
    df: pl.DataFrame, tails: list[dict] = COMPONENT_TAILS
) -> FunctionResult:
    return pareto_top_values(
        df,
        CONTEXT,
        tails=tails,
        seed=1,
        value="mean_log",
        quantile=0.7,
        wage_srcearn_codes=[1],
    )


@pytest.mark.parametrize("year", [1988, 1993])
def test_each_component_group_takes_its_tail(year: int) -> None:
    out = _component_tails(_components(year))

    # mean_log is T e^(1/alpha): 80 sqrt2, 80 x 2, and 200 sqrt2 from the wage alpha.
    job = out.df["earn_longest_job_nom"].to_list()
    assert job == pytest.approx(
        [10, 40, 40, 80 * math.sqrt(2), 70, -500, 0, 10, 20, 40, 160]
    )
    assert out.df["wage_other_nom"].to_list() == pytest.approx(
        [0, 0, 0, 200 * math.sqrt(2), 0, 0, 0, 0, 0, 0, 200 * math.sqrt(2)]
    )
    assert out.df[f"_prov_{JOB}_method"].drop_nulls().to_list() == ["pareto"] * 2
    assert out.df[f"_prov_{OTHER}_method"].drop_nulls().to_list() == ["pareto"] * 2
    fits = _fits(out)
    assert [(f["name"], f["year"], f["replaced"]) for f in fits] == [
        ("job_wage", year, 1),
        ("job_not_wage", year, 1),
        ("other", year, 2),
    ]
    assert [f["alpha"] for f in fits] == pytest.approx(
        [WAGE_ALPHA, SELF_ALPHA, WAGE_ALPHA]
    )
    assert [(f["lo"], f["T"], f["n"]) for f in fits] == [
        (40.0, 80.0, 3),
        (40.0, 80.0, 2),
        (None, 200.0, None),
    ]


def test_a_borrowed_alpha_needs_no_hit_of_the_donor() -> None:
    # No longest-job hit: wage earners 10, 40, 40, 40 have nothing above lo, so add
    # 50: from lo = 40 up 40, 40, 40, 50, alpha = 4 / ln1.25.
    df = _components(1990, job_hits=False)
    extra = df.head(1).with_columns(
        pl.lit(100, dtype=pl.Int64).alias("SERIAL"),
        pl.lit(50.0).alias("earn_longest_job_nom"),
    )

    out = _component_tails(pl.concat([df, extra]))

    assert out.df["wage_other_nom"][3] == pytest.approx(200 * 1.25**0.25)
    donor, borrower = _fits(out)
    assert (donor["name"], donor["T"], donor["replaced"]) == ("job_wage", 80.0, 0)
    assert (borrower["name"], borrower["replaced"]) == ("other", 2)


def test_the_components_of_1994_stay() -> None:
    df = _components(1994)

    out = _component_tails(df)

    assert out.df.equals(df)
    assert out.fits == {}


@pytest.mark.parametrize(
    ("donor", "message"),
    [
        ("nobody", "alpha_from='nobody' names no fitted tail"),
        ("other", "alpha_from='other' names no fitted tail"),
    ],
)
def test_an_alpha_from_without_a_fitted_tail_raises(donor: str, message: str) -> None:
    tails = [*COMPONENT_TAILS[:2], {**COMPONENT_TAILS[2], "alpha_from": donor}]

    with pytest.raises(ValueError, match=message):
        _component_tails(_components(1994), tails)


def test_a_donor_that_does_not_cover_the_year_raises() -> None:
    tails = [{**COMPONENT_TAILS[0], "end_year": 1989}, *COMPONENT_TAILS[1:]]
    df = _components(1990, job_hits=False)

    with pytest.raises(ValueError, match="does not cover 1990"):
        _component_tails(df, tails)


@pytest.mark.parametrize(
    ("tails", "message"),
    [
        (COMPONENT_TAILS[:1], "job_wage: 1 hit.*no tail's group"),
        (
            [{**COMPONENT_TAILS[0], "srcearn": "salary"}],
            "srcearn='salary'",
        ),
        ([COMPONENT_TAILS[0]] * 2, "same name"),
    ],
)
def test_a_misconfigured_split_raises(tails: list[dict], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        _component_tails(_components(1990), tails)


def test_a_srcearn_tail_without_codes_raises() -> None:
    with pytest.raises(ValueError, match="with wage_srcearn_codes"):
        pareto_top_values(_components(1990), CONTEXT, tails=COMPONENT_TAILS, seed=1)


def test_the_configured_component_tails_replace_adjusted_hits() -> None:
    # Survey year 1990, T = 99999 for both components; wage earners and others.
    low = [*range(1000, 20000, 1000)]
    n = 40
    df = pl.DataFrame(
        {
            "YEAR": [1990] * n,
            "survey_year": [1990] * n,
            "SERIAL": list(range(n)),
            "PERNUM": [1] * n,
            "weight": [1.0] * n,
            "wage_worker": [True] * 20 + [False] * 20,
            "SRCEARN": [1] * 20 + [2] * 20,
            "INCWAGE": [0] * n,
            "INCLONGJ": [*low, 99999, *low, 99999],
            "OINCWAGE": [99999] + [0] * (n - 1),
        }
    )
    for name in _TOPCODE_STEPS:
        df, _ = STEPS[name].apply(df, CONTEXT)

    out, report = STEPS["pareto_tail"].apply(df, CONTEXT)

    fits = _fits(report)
    assert [(f["name"], f["replaced"]) for f in fits] == [
        ("longest_job_wage", 1),
        ("longest_job_not_wage", 1),
        ("other_wage", 1),
    ]
    assert out["earn_longest_job_nom"][19] > 99999
    assert out["earn_longest_job_nom"][39] > 99999
    assert out["wage_other_nom"][0] > 99999
