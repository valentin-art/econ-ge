"""int_cps_wage_sample against D-67, D-68, D-69 and D-88.

(True, True) below reads as (in_weekly_sample, in_hourly_sample).
"""

import re

import duckdb
import pytest
from conftest import DBT_DIR, STG_COLUMNS, project_vars

MODEL = "int_cps_wage_sample"
IN = (True, True)
OUT = (False, False)
NOT_WEEKLY = (False, True)
NOT_HOURLY = (True, False)


@pytest.fixture
def samples(build_models):
    """The two sample flags of one row."""

    def flags(row, **overrides):
        con = build_models([row], MODEL, **overrides)
        return con.execute(
            f"select in_weekly_sample, in_hourly_sample from {MODEL}"
        ).fetchone()

    return flags


def test_defaults_are_d68():
    assert project_vars() == {
        "cps_weekly_sample": "ftfy",
        "cps_hourly_sample": "all_workers",
        "cps_full_time_flag": "self",
        "cps_worker_class": "private_and_government",
        "cps_age_min": 17,
        "cps_age_max": 65,
        "cps_allocated": "drop_earnings",
        "cps_weights": "akk",
        "cps_labor_sample": "wage_and_self_employed",
        "cps_experience_rounding": "nearest",
    }


def test_fixture_columns_exist_in_staging():
    staging = (DBT_DIR / "models" / "staging" / "stg_cps_asec.sql").read_text()
    staged = set(re.findall(r"^\s+(\w+),$", staging, flags=re.MULTILINE))

    assert set(STG_COLUMNS) <= staged


@pytest.mark.parametrize(
    ("pexp", "expected"),
    [
        (0, 0),
        (9.7, 0),
        (10, 10),
        (20, 20),
        (30, 30),
        (39.9, 30),
        (40, None),
        (None, None),
    ],
)
def test_pexp_bin(build_models, pexp, expected):
    con = build_models([{"pexp": pexp}], MODEL, cps_experience_rounding="floor")

    assert con.execute(f"select pexp_bin from {MODEL}").fetchone() == (expected,)


def test_no_row_is_dropped(build_models):
    con = build_models([{}, {"sex": None}, {"pexp": 45.0}, {"weight": 0.0}], MODEL)

    assert con.execute(f"select count(*) from {MODEL}").fetchone() == (4,)


@pytest.mark.parametrize(
    ("row", "expected"),
    [
        ({}, IN),
        ({"sex": None}, OUT),
        ({"educ_group": None}, OUT),
        ({"pexp": 40.0}, IN),
        ({"pexp": 49.0}, OUT),
        ({"pexp": None}, OUT),
        ({"weight": 0.0}, OUT),
        ({"weight": None}, OUT),
        ({"age": 16}, OUT),
        ({"age": 17}, IN),
        ({"age": 65}, IN),
        ({"age": 66}, OUT),
        ({"age": None}, OUT),
        ({"wage_worker": False}, OUT),
        ({"wage_worker": None}, OUT),
        ({"government_worker": True}, IN),
        ({"government_worker": None}, IN),
        ({"_prov_wage_allocation_allocated": True}, OUT),
        ({"_prov_wage_allocation_allocated": None}, IN),
        ({"_prov_weeks_allocation_allocated": True}, IN),
        ({"_prov_hours_allocation_allocated": True}, IN),
        ({"wage_real_wk": None}, NOT_WEEKLY),
        ({"wage_low_wk_km": True}, NOT_WEEKLY),
        ({"wage_low_wk_km": None}, NOT_WEEKLY),
        ({"wage_real_hr": None}, NOT_HOURLY),
        ({"wage_low_hr_km": True}, NOT_HOURLY),
        ({"wage_low_hr_km": None}, NOT_HOURLY),
        # weekly is FTFY by default, hourly is all workers
        ({"full_year": False}, NOT_WEEKLY),
        ({"full_year": None}, NOT_WEEKLY),
        ({"full_time_self": False}, NOT_WEEKLY),
        ({"full_time_self": None}, NOT_WEEKLY),
        ({"full_time": False}, IN),
        ({"nilf": True}, IN),
    ],
)
def test_default_samples(samples, row, expected):
    assert samples(row) == expected


@pytest.mark.parametrize(
    ("setting", "row", "expected"),
    [
        ({"cps_weekly_sample": "all_workers"}, {"full_year": False}, IN),
        ({"cps_weekly_sample": "all_workers"}, {"full_time_self": None}, IN),
        ({"cps_hourly_sample": "ftfy"}, {"full_year": False}, OUT),
        ({"cps_hourly_sample": "ftfy"}, {"full_time_self": False}, OUT),
        ({"cps_worker_class": "private"}, {}, IN),
        ({"cps_worker_class": "private"}, {"government_worker": True}, OUT),
        ({"cps_worker_class": "private"}, {"government_worker": None}, OUT),
        ({"cps_age_min": 25}, {"age": 24}, OUT),
        ({"cps_age_max": 60}, {"age": 61}, OUT),
    ],
)
def test_setting_changes_sample(samples, setting, row, expected):
    assert samples(row, **setting) == expected


@pytest.mark.parametrize(
    "flag",
    [
        "_prov_wage_allocation_allocated",
        "_prov_weeks_allocation_allocated",
        "_prov_hours_allocation_allocated",
    ],
)
@pytest.mark.parametrize(
    ("allocated", "value", "expected"),
    [
        ("drop_earnings_weeks_hours", True, OUT),
        ("drop_earnings_weeks_hours", None, IN),
        ("keep", True, IN),
    ],
)
def test_allocation_settings(samples, flag, allocated, value, expected):
    assert samples({flag: value}, cps_allocated=allocated) == expected


# Full time by hours and by self-report disagree, so the flag read is visible.
HOURS_ONLY = {"full_time": True, "full_time_self": False}
SELF_ONLY = {"full_time": False, "full_time_self": True}


@pytest.mark.parametrize(
    ("flag", "survey_year", "row", "expected"),
    [
        ("self", 1990, HOURS_ONLY, False),
        ("self", 1990, SELF_ONLY, True),
        ("hours_from_1976", 1975, HOURS_ONLY, False),
        ("hours_from_1976", 1975, SELF_ONLY, True),
        ("hours_from_1976", 1976, HOURS_ONLY, True),
        ("hours_from_1976", 1976, SELF_ONLY, False),
        ("hours", 1975, HOURS_ONLY, True),
        ("hours", 1975, {"full_time": None, "full_time_self": True}, False),
    ],
)
def test_full_time_flag(samples, flag, survey_year, row, expected):
    result = samples(
        row | {"survey_year": survey_year},
        cps_full_time_flag=flag,
        cps_hourly_sample="ftfy",
    )

    assert result == (expected, expected)


@pytest.mark.parametrize(
    ("weights", "expected"),
    [("akk", (5000.0, 200000.0)), ("person", (100.0, 100.0))],
)
def test_weights(build_models, weights, expected):
    con = build_models([{}], MODEL, cps_weights=weights)

    query = f"select weekly_weight, hourly_weight from {MODEL}"
    assert con.execute(query).fetchone() == expected


# No sample is FTFY here, so the full-time flag is checked even while unused.
@pytest.mark.parametrize("rows", [[], [{"sex": None}]], ids=["empty", "row_out"])
@pytest.mark.parametrize(
    ("setting", "column"),
    [
        ("cps_weekly_sample", "in_weekly_sample"),
        ("cps_hourly_sample", "in_hourly_sample"),
        ("cps_full_time_flag", "in_weekly_sample"),
        ("cps_full_time_flag", "in_hourly_sample"),
        ("cps_worker_class", "in_weekly_sample"),
        ("cps_worker_class", "in_hourly_sample"),
        ("cps_allocated", "in_weekly_sample"),
        ("cps_allocated", "in_hourly_sample"),
        ("cps_weights", "weekly_weight"),
        ("cps_weights", "hourly_weight"),
        ("cps_labor_sample", "in_labor_sample"),
        ("cps_experience_rounding", "pexp_year"),
        ("cps_experience_rounding", "pexp_bin"),
    ],
)
def test_unknown_value_raises_on_read(build_models, setting, column, rows):
    overrides = {"cps_weekly_sample": "all_workers"} | {setting: "bogus"}

    with pytest.raises(duckdb.ConversionException, match="bogus"):
        con = build_models(rows, MODEL, **overrides)
        con.execute(f"select {column} from {MODEL}").fetchall()


@pytest.mark.parametrize(
    ("pexp", "expected"),
    [(0, 0), (9.7, 9), (10, 10), (39.9, 39), (40, 40), (48.9, 48), (49, None)]
    + [(None, None)],
)
def test_pexp_year(build_models, pexp, expected):
    con = build_models([{"pexp": pexp}], MODEL, cps_experience_rounding="floor")

    assert con.execute(f"select pexp_year from {MODEL}").fetchone() == (expected,)


# D-88: halves go up; the year is bounded and binned after rounding
@pytest.mark.parametrize(
    ("rounding", "pexp", "expected"),
    [
        ("nearest", 9.4, (9, 0)),
        ("nearest", 9.5, (10, 10)),
        ("nearest", 39.4, (39, 30)),
        ("nearest", 39.5, (40, None)),
        ("nearest", 48.4, (48, None)),
        ("nearest", 48.5, (None, None)),
        ("nearest", None, (None, None)),
        ("floor", 9.4, (9, 0)),
        ("floor", 9.5, (9, 0)),
        ("floor", 39.4, (39, 30)),
        ("floor", 39.5, (39, 30)),
        ("floor", 48.4, (48, None)),
        ("floor", 48.5, (48, None)),
        ("floor", None, (None, None)),
    ],
)
def test_experience_rounding(build_models, rounding, pexp, expected):
    con = build_models([{"pexp": pexp}], MODEL, cps_experience_rounding=rounding)

    result = con.execute(f"select pexp_year, pexp_bin from {MODEL}").fetchone()

    assert result == expected


SELF_EMPLOYED = {"wage_worker": False, "self_employed": True, "classwly": 13}
UNPAID_FAMILY = {"wage_worker": False, "classwly": 29}
NON_WORKER = {"wage_worker": False, "classwly": 0}
UNKNOWN_CLASS = {"wage_worker": None, "self_employed": None, "classwly": 99}


@pytest.mark.parametrize(
    ("row", "expected"),
    [
        ({}, True),
        (SELF_EMPLOYED, True),
        (UNPAID_FAMILY, False),
        (NON_WORKER, False),
        (UNKNOWN_CLASS, False),
        ({"sex": None}, False),
        ({"educ_group": None}, False),
        ({"pexp": 40.0}, True),
        ({"pexp": 49.0}, False),
        ({"pexp": None}, False),
        ({"wgt_hrs": 0.0}, False),
        ({"wgt_hrs": None}, False),
        ({"age": 16}, False),
        ({"age": 17}, True),
        ({"age": 65}, True),
        ({"age": 66}, False),
        ({"age": None}, False),
        # the wage sample conditions do not apply to hours
        ({"weight": 0.0}, True),
        ({"wage_real_wk": None, "wage_real_hr": None}, True),
        ({"wage_low_wk_km": True, "wage_low_hr_km": True}, True),
        ({"_prov_wage_allocation_allocated": True}, True),
        ({"full_year": False, "full_time_self": False}, True),
        ({"government_worker": True}, True),
    ],
)
def test_default_labor_sample(build_models, row, expected):
    con = build_models([row], MODEL)

    query = f"select in_labor_sample from {MODEL}"
    assert con.execute(query).fetchone() == (expected,)


# D-73: hours start at 1963, the wage samples do not
@pytest.mark.parametrize(
    ("income_year", "settings", "labor"),
    [
        (1961, {}, False),
        (1961, {"cps_labor_sample": "all_workers"}, False),
        (1962, {}, False),
        (1963, {}, True),
    ],
)
def test_labor_sample_starts_in_1963(build_models, income_year, settings, labor):
    row = {"income_year": income_year, "survey_year": income_year + 1}
    con = build_models([row], MODEL, **settings)

    query = f"select in_labor_sample, in_weekly_sample, in_hourly_sample from {MODEL}"
    assert con.execute(query).fetchone() == (labor, True, True)


@pytest.mark.parametrize(
    ("setting", "row", "expected"),
    [
        ({"cps_labor_sample": "all_workers"}, {}, True),
        ({"cps_labor_sample": "all_workers"}, SELF_EMPLOYED, True),
        ({"cps_labor_sample": "all_workers"}, UNPAID_FAMILY, True),
        ({"cps_labor_sample": "all_workers"}, NON_WORKER, False),
        ({"cps_labor_sample": "all_workers"}, UNKNOWN_CLASS, False),
        ({"cps_worker_class": "private"}, {"government_worker": True}, True),
        ({"cps_allocated": "drop_earnings_weeks_hours"}, {}, True),
        (
            {"cps_allocated": "drop_earnings_weeks_hours"},
            {"_prov_hours_allocation_allocated": True},
            True,
        ),
        ({"cps_age_min": 25}, {"age": 24}, False),
        ({"cps_age_max": 60}, {"age": 61}, False),
    ],
)
def test_setting_and_labor_sample(build_models, setting, row, expected):
    con = build_models([row], MODEL, **setting)

    query = f"select in_labor_sample from {MODEL}"
    assert con.execute(query).fetchone() == (expected,)
