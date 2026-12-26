"""Thresholds, hit rule and records of the `inequality` top values (D-109)."""

from pathlib import Path

import polars as pl
import pytest

from src.cleaning.base import Pipeline
from src.cleaning.context import CleaningContext
from src.cleaning.steps.registry import STEP_BUILDERS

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
