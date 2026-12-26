from pathlib import Path

import polars as pl
import pytest

from src.cleaning.base import Pipeline
from src.cleaning.context import CleaningContext, SourceProfile
from src.cleaning.custom_functions import (
    as_float,
    asec_core_columns,
    potential_experience,
    suffix_colliding_source_codes,
    survey_and_income_year,
)
from src.cleaning.steps.registry import STEP_BUILDERS

PIPELINE = Path(__file__).parents[3] / "config" / "cleaning" / "cps" / "pipeline.yaml"


def _context() -> CleaningContext:
    return CleaningContext(source_profile=SourceProfile(kind="ipums_cps_asec"))


def test_survey_and_income_year_applies_lag() -> None:
    df = pl.DataFrame({"YEAR": [1976, 2001]})

    result = survey_and_income_year(df, _context(), income_year_lag=1)

    assert result["survey_year"].to_list() == [1976, 2001]
    assert result["income_year"].to_list() == [1975, 2000]
    assert result["survey_year"].dtype == pl.Int16
    assert result["income_year"].dtype == pl.Int16


def test_survey_and_income_year_lag_zero_gives_equal_years() -> None:
    result = survey_and_income_year(
        pl.DataFrame({"YEAR": [1990]}), _context(), income_year_lag=0
    )

    assert result["income_year"].to_list() == result["survey_year"].to_list()


def test_survey_and_income_year_raises_on_null_year() -> None:
    with pytest.raises(ValueError, match="YEAR"):
        survey_and_income_year(
            pl.DataFrame({"YEAR": [1990, None]}), _context(), income_year_lag=1
        )


def test_asec_core_columns_sex_codes_and_flag() -> None:
    df = pl.DataFrame({"SEX": [1, 2, 9, None], "ASECWT": [1.0, 2.0, 3.0, 4.0]})

    result = asec_core_columns(df, _context())

    assert result["sex"].to_list() == [1, 2, None, None]
    assert result["sex"].dtype == pl.Int8
    assert result["_prov_core_demographics_sex_missing"].to_list() == [
        False,
        False,
        True,
        True,
    ]


def test_asec_core_columns_weight_is_unnormalized_asecwt() -> None:
    df = pl.DataFrame({"SEX": [1, 2], "ASECWT": [1500.5, 2499.5]})

    result = asec_core_columns(df, _context())

    assert result["weight"].dtype == pl.Float64
    assert result["weight"].sum() == pytest.approx(4000.0)


def _split(df: pl.DataFrame) -> pl.DataFrame:
    """The production step, so the year and shares of pipeline.yaml are pinned."""
    pipeline = Pipeline.from_config(PIPELINE, STEP_BUILDERS)
    step = next(s for s in pipeline.steps if s.name == "split_sample_weight")
    return step.apply(df, _context())[0]


def _halves(year: int, hflag: list[int | None]) -> pl.DataFrame:
    return pl.DataFrame(
        {
            "survey_year": [year] * len(hflag),
            "HFLAG": hflag,
            "ASECWT": [800.0] * len(hflag),
            "weight": [800.0] * len(hflag),
        },
        schema_overrides={"HFLAG": pl.Int64, "survey_year": pl.Int16},
    )


def test_2014_halves_weigh_five_and_three_eighths() -> None:
    df = _halves(2014, [0, 1])

    result = _split(df)

    # D-71: 800 * 5/8 = 500, 800 * 3/8 = 300
    assert result["weight"].to_list() == [500.0, 300.0]
    assert result.drop("weight").equals(df.drop("weight"))


@pytest.mark.parametrize("year", [2013, 2015])
def test_other_years_keep_the_weight(year: int) -> None:
    result = _split(_halves(year, [None, None]))

    assert result["weight"].to_list() == [800.0, 800.0]


def test_only_2014_rows_of_a_mixed_frame_are_scaled() -> None:
    df = pl.concat([_halves(2013, [None]), _halves(2014, [1])])

    assert _split(df)["weight"].to_list() == [800.0, 300.0]


def test_hflag_column_may_be_absent_outside_2014() -> None:
    result = _split(_halves(2013, [None]).drop("HFLAG"))

    assert result["weight"].to_list() == [800.0]


@pytest.mark.parametrize(
    "df",
    [
        _halves(2014, [0, 1]).drop("HFLAG"),
        _halves(2014, [0, None]),
        _halves(2014, [0, 2]),
    ],
    ids=["no_column", "null", "other_value"],
)
def test_2014_without_a_known_half_raises(df: pl.DataFrame) -> None:
    with pytest.raises(ValueError, match="HFLAG"):
        _split(df)


def test_split_sample_weight_comes_before_every_reader_of_weight() -> None:
    steps = Pipeline.from_config(PIPELINE, STEP_BUILDERS).steps
    names = [s.name for s in steps]
    readers = [s.name for s in steps if "weight" in s.required_columns]

    assert "labor_supply_weights" in readers
    assert names.index("core_demographics") + 1 == names.index("split_sample_weight")
    assert readers[0] == "split_sample_weight"


def test_suffix_colliding_source_codes_renames_with_values_intact() -> None:
    df = pl.DataFrame({"AGE": [30, 40], "SEX": [1, 2], "YEAR": [2000, 2000]})

    result = suffix_colliding_source_codes(df, _context(), columns=["AGE", "SEX"])

    assert result.columns == ["AGE_SRC", "SEX_SRC", "YEAR"]
    assert result["AGE_SRC"].to_list() == [30, 40]
    assert result["SEX_SRC"].to_list() == [1, 2]


def test_suffix_colliding_source_codes_raises_when_target_exists() -> None:
    df = pl.DataFrame({"AGE": [30], "AGE_SRC": [1]})

    with pytest.raises(ValueError, match="AGE_SRC"):
        suffix_colliding_source_codes(df, _context(), columns=["AGE"])


def test_potential_experience_follows_the_d51_rule() -> None:
    # max(min(age - educ_years - 7, age - 17), 0); null educ_years gives null.
    # (30,16): min(7, 13)=7; (18,0): min(11, 1)=1; (17,12): min(-2, 0)=0 floored;
    # (25,11.99): min(6.01, 8)=6.01; (90,17.83): min(65.17, 73)=65.17.
    # A null age gives null too.
    df = pl.DataFrame(
        {
            "age": [30, 18, 17, 25, 90, 40, None],
            "educ_years": [16.0, 0.0, 12.0, 11.99, 17.83, None, 12.0],
        }
    )

    result = df.select(
        pexp=potential_experience(
            pl.col("age"),
            pl.col("educ_years"),
            school_offset=7,
            earliest_work_age=17,
        )
    )

    assert result["pexp"].dtype == pl.Float64
    assert result["pexp"].to_list()[:5] == pytest.approx([7, 1, 0, 6.01, 65.17])
    assert result["pexp"].to_list()[5:] == [None, None]


def test_cps_pipeline_writes_pexp_from_age_and_educ_years() -> None:
    steps = Pipeline.from_config(PIPELINE, STEP_BUILDERS).steps
    step = next(s for s in steps if s.name == "potential_experience")

    result, _ = step.apply(
        pl.DataFrame({"age": [30], "educ_years": [16.0]}), _context()
    )

    assert step.required_columns == {"age", "educ_years"}
    assert step.produced_columns == {"pexp"}
    assert result["pexp"].to_list() == [7.0]


def test_as_float_casts_to_float64() -> None:
    result = pl.DataFrame({"X": [1, None]}).select(as_float(pl.col("X")))

    assert result["X"].dtype == pl.Float64
    assert result["X"].to_list() == [1.0, None]
