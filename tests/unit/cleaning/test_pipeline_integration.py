from pathlib import Path

import polars as pl
import pytest
from occupation_stub import CROSSWALKS as PRODUCTION_CROSSWALKS

from src.cleaning.base import Pipeline
from src.cleaning.context import CleaningContext, DonorFrame
from src.cleaning.steps.deflator_merge import DeflatorMergeStep
from src.cleaning.steps.registry import STEP_BUILDERS
from src.schemas.silver.cps_silver import column_descriptions, validate_cps_silver

FIXTURES = Path(__file__).parent / "fixtures" / "config"
PRODUCTION = Path(__file__).parents[3] / "config" / "cleaning" / "cps"


def test_five_step_pipeline_runs_end_to_end_against_fixture_config() -> None:
    context = CleaningContext.from_config(
        config_dir=FIXTURES / "cps",
        source="ipums_cps_asec",
        crosswalks_dir=FIXTURES / "crosswalks",
    )
    pipeline = Pipeline.from_config(FIXTURES / "cps" / "pipeline.yaml", STEP_BUILDERS)
    # row0: AGE=15 dropped by BandFilter (below min_value)
    # row1: AGE=20, CLASSWLY=29 (unpaid family worker) dropped by wage_or_self_employed_filter
    # row2: AGE=95, CLASSWLY=10 (self-employed) survives both filters, agely derived
    #       from the pre-topcode AGE, then AGE itself topcoded to 90; YEAR=1995
    #       so weeks_worked_bridge keeps weeks_worked=40 and needs no donors
    # row3: AGE=40, CLASSWLY=99 (missing) dropped by wage_or_self_employed_filter
    df = pl.DataFrame(
        {
            "AGE": [15, 20, 95, 40],
            "CLASSWLY": [22, 29, 10, 99],
            "survey_year": [1970, 1970, 1995, 1970],
            "weeks_worked": [None, None, 40.0, None],
            "WKSWORK2": [4, 4, 0, 4],
            "EMPSTAT": [10] * 4,
            "AHRSWORKT": [40] * 4,
            "FULLPART": [1] * 4,
            "sex": [1, 1, 1, 1],
            "race3": [1, 1, 1, 1],
        }
    )

    assert pipeline.validate_compatibility() == []

    result, run_report = pipeline.apply(df, context)

    assert result["AGE"].to_list() == [90]
    assert result["CLASSWLY"].to_list() == [10]
    assert result["agely"].to_list() == [71]
    assert result["weeks_worked"].to_list() == [40.0]

    assert run_report.pipeline_name == "cps_universe_and_topcode"
    assert [step.step_name for step in run_report.steps] == [
        "age_band_filter",
        "wage_or_self_employed_filter",
        "age_last_year",
        "age_topcode",
        "weeks_worked_bridge",
    ]
    assert (run_report.steps[0].n_in, run_report.steps[0].n_out) == (4, 3)
    assert (run_report.steps[1].n_in, run_report.steps[1].n_out) == (3, 1)
    assert (run_report.steps[2].n_in, run_report.steps[2].n_out) == (1, 1)
    assert (run_report.steps[3].n_in, run_report.steps[3].n_out) == (1, 1)
    assert (run_report.steps[4].n_in, run_report.steps[4].n_out) == (1, 1)
    assert run_report.context_hash == context.compute_hash()


def test_production_pipeline_config_builds_and_is_internally_consistent() -> None:
    # Pins config/cleaning/cps/pipeline.yaml itself (not the fixture) so a
    # typo, an unknown `type:`, or a known_input_columns regression there
    # is caught here rather than shipping unnoticed.
    context = CleaningContext.from_config(
        config_dir=PRODUCTION,
        source="ipums_cps_asec",
        crosswalks_dir=PRODUCTION_CROSSWALKS,
    )
    pipeline = Pipeline.from_config(PRODUCTION / "pipeline.yaml", STEP_BUILDERS)

    assert pipeline.validate_compatibility() == []
    assert pipeline.validate_against_context(context) == []


def test_production_pipeline_actually_runs_and_deflates_a_known_row() -> None:
    # Building the production pipeline is not enough: a wrong *value* in a
    # deflator table passes every structural check above. Run one row per
    # decade through it and pin the deflated wage.
    context = CleaningContext.from_config(
        config_dir=PRODUCTION,
        source="ipums_cps_asec",
        crosswalks_dir=PRODUCTION_CROSSWALKS,
    )
    pipeline = Pipeline.from_config(PRODUCTION / "pipeline.yaml", STEP_BUILDERS)
    df = pl.DataFrame(
        {
            "AGE": [40, 40, 40],
            "SEX": [1, 2, 1],
            "POPSTAT": [1, 1, 1],
            "ASECWT": [1.0, 1.0, 1.0],
            "YEAR": [1991, 2001, 2005],
            "INCWAGE": [30000.0, 37500.0, 50000.0],
            "INCLONGJ": [0.0] * 3,
            "OINCWAGE": [0.0] * 3,
            "SRCEARN": [1] * 3,
            "CLASSWLY": [22, 22, 22],
            "EDUC": [73, 73, 73],
            "RACE": [100, 200, 651],
            "UHRSWORKLY": [40, 40, 40],
            "WKSWORK1": [52, 52, 52],
            "WKSWORK2": [6, 6, 6],
            "EMPSTAT": [10] * 3,
            "AHRSWORKT": [40] * 3,
            "FULLPART": [1] * 3,
            "OCC": [1] * 3,
            "OCCLY": [1] * 3,
        }
    )

    result, _ = pipeline.apply(df, context)

    # Income year 1990/2000/2004 against config/cleaning/cps/deflators/cpi.yaml.
    deflators = result["cpi_deflator"].to_list()
    assert deflators == pytest.approx([215.3 / 130.7, 215.3 / 172.2, 215.3 / 188.9])
    # Regression: 2000 was once transcribed as 215.3/215.3 == 1.0, which
    # understated every survey-year-2001 real wage by ~20%.
    assert deflators[1] > 1.2


def test_production_universe_filters_at_every_boundary() -> None:
    # D-30: AGE >= 17, POPSTAT == 1, ASECWT >= 0 non-null; no class-of-worker scope.
    context = CleaningContext.from_config(
        config_dir=PRODUCTION,
        source="ipums_cps_asec",
        crosswalks_dir=PRODUCTION_CROSSWALKS,
    )
    pipeline = Pipeline.from_config(PRODUCTION / "pipeline.yaml", STEP_BUILDERS)
    # row0: AGE=16 -> below_min; row1: AGE=17 kept even with CLASSWLY=29
    # row2: POPSTAT=2 -> not_in_allowed_values; row3: POPSTAT null -> missing
    # row4: ASECWT=-1 -> below_min; row5: ASECWT null -> missing
    # row6: ASECWT=0 kept
    df = pl.DataFrame(
        {
            "AGE": [16, 17, 40, 40, 40, 40, 40],
            "SEX": [1] * 7,
            "CLASSWLY": [22, 29, 22, 22, 22, 22, 22],
            "EDUC": [73] * 7,
            "RACE": [100] * 7,
            "UHRSWORKLY": [40] * 7,
            "WKSWORK1": [52] * 7,
            "WKSWORK2": [6] * 7,
            "EMPSTAT": [10] * 7,
            "AHRSWORKT": [40] * 7,
            "FULLPART": [1] * 7,
            "OCC": [1] * 7,
            "OCCLY": [1] * 7,
            "POPSTAT": [1, 1, 2, None, 1, 1, 1],
            "ASECWT": [1.0, 1.0, 1.0, 1.0, -1.0, None, 0.0],
            "YEAR": [2001] * 7,
            "INCWAGE": [1000.0] * 7,
            "INCLONGJ": [0.0] * 7,
            "OINCWAGE": [0.0] * 7,
            "SRCEARN": [1] * 7,
        }
    )

    result, report = pipeline.apply(df, context)

    assert result["AGE_SRC"].to_list() == [17, 40]
    assert result["CLASSWLY"].to_list() == [29, 22]
    steps = {s.step_name: s for s in report.steps}
    assert "wage_or_self_employed_filter" not in steps
    assert steps["age_band_filter"].dropped_reason_counts == {"below_min": 1}
    assert steps["civilian_filter"].dropped_reason_counts == {
        "not_in_allowed_values": 1,
        "missing": 1,
    }
    assert steps["valid_weight_filter"].dropped_reason_counts == {
        "below_min": 1,
        "missing": 1,
    }
    # D-33: the topcode steps write age / wage_annual_nom and their hit flags.
    assert sorted(c for c in result.columns if c.startswith("_prov_")) == [
        "_prov_age_topcode_hit",
        "_prov_core_demographics_sex_missing",
        "_prov_education_bridge_missing",
        "_prov_hours_allocation_allocated",
        "_prov_hours_bridge_imputed",
        "_prov_longest_job_allocation_allocated",
        "_prov_longest_job_topcode_hit",
        "_prov_longest_job_topcode_missing",
        "_prov_occ1990dd_ly_missing",
        "_prov_occ1990dd_missing",
        "_prov_occ_ambiguous_ly_missing",
        "_prov_occ_ambiguous_missing",
        "_prov_occ_group_coarse_missing",
        "_prov_occ_group_ly_coarse_missing",
        "_prov_occ_group_ly_missing",
        "_prov_occ_group_missing",
        "_prov_other_wage_allocation_allocated",
        "_prov_other_wage_topcode_hit",
        "_prov_other_wage_topcode_missing",
        "_prov_race_bridge_missing",
        "_prov_schooling_years_missing",
        "_prov_usual_hours_missing",
        "_prov_usual_hours_out_of_bounds",
        "_prov_wage_allocation_allocated",
        "_prov_wage_rate_topcode_hr",
        "_prov_wage_rate_topcode_wk",
        "_prov_wage_topcode_hit",
        "_prov_wage_topcode_missing",
        "_prov_weeks_allocation_allocated",
        "_prov_weeks_bridge_imputed",
        "_prov_weeks_worked_missing",
        "_prov_weeks_worked_out_of_bounds",
    ]


def test_production_pipeline_emits_core_columns_and_suffixed_source_codes() -> None:
    # D-31/D-32/D-36: core columns present; AGE/SEX renamed; no case-insensitive pair.
    context = CleaningContext.from_config(
        config_dir=PRODUCTION,
        source="ipums_cps_asec",
        crosswalks_dir=PRODUCTION_CROSSWALKS,
    )
    pipeline = Pipeline.from_config(PRODUCTION / "pipeline.yaml", STEP_BUILDERS)
    df = pl.DataFrame(
        {
            "AGE": [40, 95],
            "SEX": [1, 9],
            "POPSTAT": [1, 1],
            "ASECWT": [1.5, 2.5],
            "YEAR": [1976, 1976],
            "INCWAGE": [1000.0, 2000.0],
            "INCLONGJ": [0.0] * 2,
            "OINCWAGE": [0.0] * 2,
            "SRCEARN": [1] * 2,
            "CLASSWLY": [22, 22],
            "EDUC": [73, 73],
            "RACE": [100, 200],
            "UHRSWORKLY": [40, 40],
            "WKSWORK1": [52, 52],
            "WKSWORK2": [6, 6],
            "EMPSTAT": [10] * 2,
            "AHRSWORKT": [40] * 2,
            "FULLPART": [1] * 2,
            "OCC": [1] * 2,
            "OCCLY": [1] * 2,
        }
    )

    result, _ = pipeline.apply(df, context)

    for col in ["survey_year", "income_year", "sex", "weight", "age"]:
        assert col in result.columns
    assert result["survey_year"].to_list() == [1976, 1976]
    assert result["income_year"].to_list() == [1975, 1975]
    assert result["sex"].to_list() == [1, None]
    assert result["weight"].to_list() == [1.5, 2.5]
    assert result["age"].to_list() == [40, 90]
    assert result["AGE_SRC"].to_list() == [40, 95]
    assert result["SEX_SRC"].to_list() == [1, 9]
    assert "AGE" not in result.columns
    assert "SEX" not in result.columns
    lowered = [c.lower() for c in result.columns]
    assert len(lowered) == len(set(lowered))


def test_production_class_of_worker_flags_run_from_pipeline_yaml() -> None:
    # D-39/D-44: every CLASSWLY code through the production pipeline.yaml;
    # 29 and 0 are False for all three; 20 is null for government only.
    context = CleaningContext.from_config(
        config_dir=PRODUCTION,
        source="ipums_cps_asec",
        crosswalks_dir=PRODUCTION_CROSSWALKS,
    )
    pipeline = Pipeline.from_config(PRODUCTION / "pipeline.yaml", STEP_BUILDERS)
    codes = [0, 10, 13, 14, 20, 22, 24, 25, 27, 28, 29, 99, None]
    n = len(codes)
    df = pl.DataFrame(
        {
            "AGE": [40] * n,
            "SEX": [1] * n,
            "CLASSWLY": codes,
            "EDUC": [73] * n,
            "RACE": [100] * n,
            "UHRSWORKLY": [40] * n,
            "WKSWORK1": [52] * n,
            "WKSWORK2": [6] * n,
            "EMPSTAT": [10] * n,
            "AHRSWORKT": [40] * n,
            "FULLPART": [1] * n,
            "OCC": [1] * n,
            "OCCLY": [1] * n,
            "POPSTAT": [1] * n,
            "ASECWT": [1.0] * n,
            "YEAR": [2001] * n,
            "INCWAGE": [1000.0] * n,
            "INCLONGJ": [0.0] * n,
            "OINCWAGE": [0.0] * n,
            "SRCEARN": [1] * n,
        },
        schema_overrides={"CLASSWLY": pl.Int64},
    )

    result, report = pipeline.apply(df, context)

    flag_reports = {
        s.step_name: s
        for s in report.steps
        if s.step_name in {"wage_worker", "self_employed", "government_worker"}
    }
    assert len(flag_reports) == 3
    for step_report in flag_reports.values():
        assert step_report.branches_taken["unexpected"] == 0
        assert step_report.warnings == []
    assert result["wage_worker"].to_list() == [
        False, False, False, False, True, True, True, True, True, True,
        False, None, None,
    ]  # fmt: skip
    assert result["self_employed"].to_list() == [
        False, True, True, True, False, False, False, False, False, False,
        False, None, None,
    ]  # fmt: skip
    assert result["government_worker"].to_list() == [
        False, False, False, False, None, False, True, True, True, True,
        False, None, None,
    ]  # fmt: skip


def _donor_context() -> CleaningContext:
    # Donor cell (sex 1, race3 1, WKSWORK2 6): mean (50 + 52) / 2 = 51.
    frame = pl.DataFrame(
        {
            "sex": [1, 1],
            "race3": [1, 1],
            "WKSWORK2": [6, 6],
            "weeks_worked": [50.0, 52.0],
            "usual_hours": [40.0, 40.0],
            "AHRSWORKT": [40, 40],
            "full_time_self": [True, True],
            "nilf": [False, False],
            "weight": [1.0, 1.0],
        },
        schema_overrides={"sex": pl.Int8, "race3": pl.Int8},
    )
    return CleaningContext.from_config(
        config_dir=PRODUCTION,
        source="ipums_cps_asec",
        crosswalks_dir=PRODUCTION_CROSSWALKS,
        donors={"cps_1976_78": DonorFrame(frame=frame, sha256={1976: "x"})},
    )


def test_production_ftfy_flags_run_from_pipeline_yaml() -> None:
    # D-49: full_year from WKSWORK2 4-6 in every year; full_time needs usual_hours,
    # null before 1976; full_time_self from FULLPART 1 (D-58).
    context = _donor_context()
    pipeline = Pipeline.from_config(PRODUCTION / "pipeline.yaml", STEP_BUILDERS)
    df = pl.DataFrame(
        {
            "AGE": [40] * 4,
            "SEX": [1] * 4,
            "CLASSWLY": [22] * 4,
            "EDUC": [73] * 4,
            "RACE": [100] * 4,
            "UHRSWORKLY": [40, 34, 35, 40],
            "WKSWORK1": [52] * 4,
            "WKSWORK2": [4, 3, 9, 6],
            "EMPSTAT": [10] * 4,
            "AHRSWORKT": [40] * 4,
            "FULLPART": [1] * 4,
            "OCC": [1] * 4,
            "OCCLY": [1] * 4,
            "POPSTAT": [1] * 4,
            "ASECWT": [1.0] * 4,
            "YEAR": [1975, 2001, 2001, 2001],
            "INCWAGE": [1000.0] * 4,
            "INCLONGJ": [0.0] * 4,
            "OINCWAGE": [0.0] * 4,
            "SRCEARN": [1] * 4,
        }
    )

    result, report = pipeline.apply(df, context)

    assert result["full_year"].to_list() == [True, False, None, True]
    assert result["full_time"].to_list() == [None, False, True, True]
    assert result["full_time_self"].to_list() == [True] * 4
    step = {s.step_name: s for s in report.steps}["full_time_self"]
    assert step.warnings == []


def test_production_pipeline_without_fullpart_raises() -> None:
    # D-58: the hours bridge needs full_time_self, so a missing FULLPART is an error.
    context = _donor_context()
    pipeline = Pipeline.from_config(PRODUCTION / "pipeline.yaml", STEP_BUILDERS)
    df = pl.DataFrame(
        {
            "AGE": [40],
            "SEX": [1],
            "CLASSWLY": [22],
            "EDUC": [73],
            "RACE": [100],
            "UHRSWORKLY": [40],
            "WKSWORK1": [52],
            "WKSWORK2": [6],
            "EMPSTAT": [10],
            "AHRSWORKT": [40],
            "POPSTAT": [1],
            "ASECWT": [1.0],
            "YEAR": [2001],
            "INCWAGE": [1000.0],
            "INCLONGJ": [0.0] * 1,
            "OINCWAGE": [0.0] * 1,
            "SRCEARN": [1] * 1,
        }
    )

    with pytest.raises(ValueError, match=r"'full_time_self'.*\['FULLPART'\]"):
        pipeline.apply(df, context)


def test_production_labor_supply_weights_use_cleaned_columns() -> None:
    # D-52: weights come from weeks_worked / usual_hours, so pre-1976 weeks and hours are
    # the donor bridges' values and 999 hours give null hour weights.
    context = _donor_context()
    pipeline = Pipeline.from_config(PRODUCTION / "pipeline.yaml", STEP_BUILDERS)
    df = pl.DataFrame(
        {
            "AGE": [40] * 3,
            "SEX": [1] * 3,
            "CLASSWLY": [22] * 3,
            "EDUC": [73] * 3,
            "RACE": [100] * 3,
            "UHRSWORKLY": [40, 40, 999],
            "WKSWORK1": [52] * 3,
            "WKSWORK2": [6] * 3,
            "EMPSTAT": [10] * 3,
            "AHRSWORKT": [40] * 3,
            "FULLPART": [1] * 3,
            "OCC": [1] * 3,
            "OCCLY": [1] * 3,
            "POPSTAT": [1] * 3,
            "ASECWT": [2.0] * 3,
            "YEAR": [1975, 2001, 2001],
            "INCWAGE": [1000.0] * 3,
            "INCLONGJ": [0.0] * 3,
            "OINCWAGE": [0.0] * 3,
            "SRCEARN": [1] * 3,
        }
    )

    result, _ = pipeline.apply(df, context)

    assert result["wgt_wks"].to_list() == [
        102.0,
        104.0,
        104.0,
    ]  # 2 * 51 (donor mean), 2 * 52
    # 1975 hours are the donor regression's 40: 2 * 51 * 40; 999 hours give null.
    assert result["wgt_hrs"].to_list() == [pytest.approx(4080.0), 4160.0, None]
    assert result["wgt_hrs_ft"].to_list() == [
        pytest.approx(80.0),
        80.0,
        None,
    ]  # 2 * 40


def test_production_2014_halves_scale_the_labor_supply_weights() -> None:
    # D-71: ASECWT 800 is scaled by 5/8 (HFLAG 0) and 3/8 (HFLAG 1) before the
    # labour supply weights: 500 * 52 = 26000 and 300 * 52 = 15600, times 40 hours.
    context = _donor_context()
    pipeline = Pipeline.from_config(PRODUCTION / "pipeline.yaml", STEP_BUILDERS)
    df = pl.DataFrame(
        {
            "AGE": [40] * 2,
            "SEX": [1] * 2,
            "CLASSWLY": [22] * 2,
            "EDUC": [73] * 2,
            "RACE": [100] * 2,
            "UHRSWORKLY": [40] * 2,
            "WKSWORK1": [52] * 2,
            "WKSWORK2": [6] * 2,
            "EMPSTAT": [10] * 2,
            "AHRSWORKT": [40] * 2,
            "FULLPART": [1] * 2,
            "OCC": [1] * 2,
            "OCCLY": [1] * 2,
            "POPSTAT": [1] * 2,
            "ASECWT": [800.0] * 2,
            "HFLAG": [0, 1],
            "YEAR": [2014] * 2,
            "INCWAGE": [1000.0] * 2,
            "INCLONGJ": [0.0] * 2,
            "OINCWAGE": [0.0] * 2,
            "SRCEARN": [1] * 2,
        }
    )

    result, _ = pipeline.apply(df, context)

    assert result["weight"].to_list() == [500.0, 300.0]
    assert result["wgt_wks"].to_list() == [26000.0, 15600.0]
    assert result["wgt_hrs"].to_list() == [1040000.0, 624000.0]
    assert result["ASECWT"].to_list() == [800.0, 800.0]


def test_katz_murphy_config_keeps_its_limits_and_steps() -> None:
    # D-93, D-98: the general schema no longer proves these. 2014: 800 * 5/8 = 500
    # (HFLAG 0), 800 * 3/8 = 300 (HFLAG 1).
    pipeline = Pipeline.from_config(PRODUCTION / "pipeline.yaml", STEP_BUILDERS)
    df = pl.DataFrame(
        {
            "AGE": [95] * 2,
            "SEX": [1] * 2,
            "CLASSWLY": [22] * 2,
            "EDUC": [73] * 2,
            "RACE": [100] * 2,
            "UHRSWORKLY": [99] * 2,
            "WKSWORK1": [52] * 2,
            "WKSWORK2": [6] * 2,
            "EMPSTAT": [10] * 2,
            "AHRSWORKT": [40] * 2,
            "FULLPART": [1] * 2,
            "OCC": [1] * 2,
            "OCCLY": [1] * 2,
            "POPSTAT": [1] * 2,
            "ASECWT": [800.0] * 2,
            "HFLAG": [0, 1],
            "SERIAL": [1] * 2,
            "PERNUM": [1, 2],
            "YEAR": [2014] * 2,
            "INCWAGE": [1000.0] * 2,
            "INCLONGJ": [1000.0] * 2,
            "OINCWAGE": [0.0] * 2,
            "SRCEARN": [1] * 2,
        }
    )

    result, report = pipeline.apply(df, _donor_context())
    validate_cps_silver(result)

    assert set(column_descriptions()) <= set(result.columns)
    assert result["age"].to_list() == [90, 90]
    assert result["usual_hours"].to_list() == [98.0, 98.0]
    assert result["weight"].to_list() == [500.0, 300.0]
    assert "wage_rate_topcode" in [s.step_name for s in report.steps]


# Placeholder expectation until the user's data arrive: rate topcode thresholds end at
# survey year 2009. Set LAST_TOPCODE_SURVEY_YEAR to 2025 on delivery.
LAST_TOPCODE_SURVEY_YEAR = 2009
FULL_WINDOW = [1962, 1963, 1976, 1987, 1988, 1996, 2009, 2010, 2025]


def test_production_pipeline_full_window_passes_silver_schema() -> None:
    # EP-83: nominal wages every year; D-65: real wages and bottom-code flags too;
    # rate topcode flags only where thresholds exist (placeholder above).
    context = _donor_context()
    pipeline = Pipeline.from_config(PRODUCTION / "pipeline.yaml", STEP_BUILDERS)
    n = len(FULL_WINDOW)
    df = pl.DataFrame(
        {
            "AGE": [40] * n,
            "SEX": [1] * n,
            "CLASSWLY": [22] * n,
            "EDUC": [73] * n,
            "RACE": [100] * n,
            "UHRSWORKLY": [40] * n,
            "WKSWORK1": [52] * n,
            "WKSWORK2": [6] * n,
            "EMPSTAT": [10] * n,
            "AHRSWORKT": [40] * n,
            "FULLPART": [1] * n,
            "OCC": [1] * n,
            "OCCLY": [1] * n,
            "POPSTAT": [1] * n,
            "ASECWT": [1.0] * n,
            "SERIAL": [1] * n,
            "PERNUM": [1] * n,
            "YEAR": FULL_WINDOW,
            "INCWAGE": [30000.0] * n,  # differs from INCLONGJ + OINCWAGE
            "INCLONGJ": [15000.0] * n,
            "OINCWAGE": [5000.0] * n,
            "SRCEARN": [1] * n,
            # As bronze: components null before 1988, QINCWAGE null from 1988.
            "QINCWAGE": [1 if y < 1988 else None for y in FULL_WINDOW],
            "QINCLONG": [None if y < 1988 else 0 for y in FULL_WINDOW],
            "QOINCWAGE": [None if y < 1988 else 0 for y in FULL_WINDOW],
        }
    )

    result, _ = pipeline.apply(df, context)
    validate_cps_silver(result)

    # D-59: INCWAGE up to 1987, INCLONGJ + OINCWAGE from 1988; WKSWORK2 = 6
    # (50-52 weeks) bridges to 51 before 1976, WKSWORK1 = 52 after.
    annual = [30000.0 if y <= 1987 else 20000.0 for y in FULL_WINDOW]
    assert result["wage_annual_nom"].to_list() == annual
    assert result["wage_nom_wk"].to_list() == pytest.approx(
        [a / (51 if y < 1976 else 52) for a, y in zip(annual, FULL_WINDOW, strict=True)]
    )

    assert result["survey_year"].to_list() == FULL_WINDOW
    # D-66: QINCWAGE (1) through 1987, the component flags (0, 0) from 1988.
    assert result["_prov_wage_allocation_allocated"].to_list() == [
        y < 1988 for y in FULL_WINDOW
    ]
    assert result["wage_annual_nom"].null_count() == 0
    assert result["wage_nom_wk"].null_count() == 0
    assert result["wage_nom_hr"].null_count() == 0

    for col in [
        "wage_real_wk",
        "wage_real_hr",
        "wage_low_wk",
        "wage_low_hr",
        "wage_low_wk_km",
        "wage_low_hr_km",
    ]:
        assert result[col].null_count() == 0, col

    covered = [y <= LAST_TOPCODE_SURVEY_YEAR for y in FULL_WINDOW]
    for col in ["_prov_wage_rate_topcode_wk", "_prov_wage_rate_topcode_hr"]:
        assert result[col].is_not_null().to_list() == covered, col


def test_longest_job_loss_passes_silver_and_enters_only_a_wage_code_wage() -> None:
    # D-70, D-59. SRCEARN 2 (self-employed): wage = OINCWAGE = 0, the loss is kept.
    # SRCEARN 1: -9999 + 20000 = 10001 (a 1998 row).
    pipeline = Pipeline.from_config(PRODUCTION / "pipeline.yaml", STEP_BUILDERS)
    df = pl.DataFrame(
        {
            "AGE": [40] * 2,
            "SEX": [1] * 2,
            "CLASSWLY": [13, 22],
            "EDUC": [73] * 2,
            "RACE": [100] * 2,
            "UHRSWORKLY": [40] * 2,
            "WKSWORK1": [52] * 2,
            "WKSWORK2": [6] * 2,
            "EMPSTAT": [10] * 2,
            "AHRSWORKT": [40] * 2,
            "FULLPART": [1] * 2,
            "OCC": [1] * 2,
            "OCCLY": [1] * 2,
            "POPSTAT": [1] * 2,
            "ASECWT": [1.0] * 2,
            "SERIAL": [1] * 2,
            "PERNUM": [1, 2],
            "YEAR": [1998] * 2,
            "INCWAGE": [0.0, 10001.0],
            "INCLONGJ": [-5085.0, -9999.0],
            "OINCWAGE": [0.0, 20000.0],
            "SRCEARN": [2, 1],
            "QINCWAGE": pl.Series([None, None], dtype=pl.Int64),
            "QINCLONG": [0] * 2,
            "QOINCWAGE": [0] * 2,
        }
    )

    result, _ = pipeline.apply(df, _donor_context())
    validate_cps_silver(result)

    assert result["earn_longest_job_nom"].to_list() == [-5085.0, -9999.0]
    assert result["wage_annual_nom"].to_list() == [0.0, 10001.0]


def test_income_year_outside_the_pce_table_raises() -> None:
    # D-65: the table ends at income year 2024, so survey year 2026 is an error.
    step = DeflatorMergeStep("deflators")
    with pytest.raises(ValueError, match=r"'gdp_pce' has no entry.*\[2025\]"):
        step.apply(pl.DataFrame({"YEAR": [2026]}), _donor_context())
