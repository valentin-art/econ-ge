import polars as pl
import pytest

from src.cleaning.context import CleaningContext, SourceProfile
from src.cleaning.custom_functions import (
    asec_core_columns,
    bridge_weeks_pre_1976,
    potential_experience,
    suffix_colliding_source_codes,
    survey_and_income_year,
)


def _context() -> CleaningContext:
    return CleaningContext(source_profile=SourceProfile(kind="ipums_cps_asec"))


def test_bridges_pre_1976_row_to_its_cell_mean_fit_from_1976_78_rows() -> None:
    df = pl.DataFrame(
        {
            "YEAR": [1962, 1976, 1977],
            "WKSWORK1": [None, 40, 50],
            "WKSWORK2": [4, 4, 4],
            "FEMALE": [0, 0, 0],
            "RACE": [1, 1, 1],
        }
    )

    result, warnings = bridge_weeks_pre_1976(df, _context())

    assert result["weeks_worked"].to_list() == [45.0, 40.0, 50.0]
    assert warnings == []


def test_group_conditioning_gives_different_groups_different_bridged_values() -> None:
    df = pl.DataFrame(
        {
            "YEAR": [1962, 1962, 1976, 1976],
            "WKSWORK1": [None, None, 40, 20],
            "WKSWORK2": [4, 4, 4, 4],
            "FEMALE": [0, 1, 0, 1],
            "RACE": [1, 1, 1, 1],
        }
    )

    result, warnings = bridge_weeks_pre_1976(df, _context())

    bridged = dict(zip(df["FEMALE"].to_list(), result["weeks_worked"].to_list()))
    assert bridged[0] == 40.0
    assert bridged[1] == 20.0
    assert bridged[0] != bridged[1]


def test_year_1976_plus_uses_wkswork1_directly_regardless_of_fit() -> None:
    df = pl.DataFrame(
        {
            "YEAR": [1980],
            "WKSWORK1": [33],
            "WKSWORK2": [4],
            "FEMALE": [0],
            "RACE": [1],
        }
    )

    result, warnings = bridge_weeks_pre_1976(df, _context())

    assert result["weeks_worked"].to_list() == [33.0]


def test_pre_1976_row_with_no_matching_cell_in_fit_population_is_null() -> None:
    df = pl.DataFrame(
        {
            "YEAR": [1962, 1976],
            "WKSWORK1": [None, 40],
            "WKSWORK2": [4, 2],
            "FEMALE": [0, 0],
            "RACE": [1, 1],
        }
    )

    result, warnings = bridge_weeks_pre_1976(df, _context())

    assert result["weeks_worked"].to_list() == [None, 40.0]


def test_no_1976_78_rows_present_leaves_every_pre_1976_row_null() -> None:
    df = pl.DataFrame(
        {
            "YEAR": [1962, 1963],
            "WKSWORK1": [None, None],
            "WKSWORK2": [4, 4],
            "FEMALE": [0, 1],
            "RACE": [1, 1],
        }
    )

    result, warnings = bridge_weeks_pre_1976(df, _context())

    assert result["weeks_worked"].to_list() == [None, None]
    assert len(warnings) == 1
    assert "2" in warnings[0]  # 2 pre-1976 rows get a null weeks_worked


def test_raises_when_input_already_has_the_reserved_scratch_column() -> None:
    df = pl.DataFrame(
        {
            "YEAR": [1976],
            "WKSWORK1": [40],
            "WKSWORK2": [4],
            "FEMALE": [0],
            "RACE": [1],
            "_bracket_mean": [1.0],
        }
    )

    with pytest.raises(ValueError, match="_bracket_mean"):
        bridge_weeks_pre_1976(df, _context())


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
    df = pl.DataFrame(
        {
            "age": [30, 18, 17, 25, 90, 40],
            "educ_years": [16.0, 0.0, 12.0, 11.99, 17.83, None],
        }
    )

    result = potential_experience(df, _context())

    assert result["pexp"].dtype == pl.Float64
    assert result["pexp"].to_list()[:5] == pytest.approx([7, 1, 0, 6.01, 65.17])
    assert result["pexp"][5] is None
