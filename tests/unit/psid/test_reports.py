"""Shares of the analysis sample in the demographics and repairs reports (D-134, D-139, D-146)."""

import polars as pl
import pytest

from src.cleaning.psid_reports import count_demographics, count_repairs

SCHEMA = {
    "survey_year": pl.Int16,
    "fu_status": pl.String,
    "sample": pl.String,
    "sex": pl.Int8,
    "age": pl.Int64,
    "educ_group": pl.Int8,
    "weight_long": pl.Float64,
    "weight_cross": pl.Float64,
}
COLUMNS = [
    "survey_year",
    "variable",
    "value",
    "persons",
    "share",
    "share_long",
    "share_cross",
]


def person(**values) -> dict:
    default = {
        "survey_year": 1997,
        "fu_status": "in_fu",
        "sample": "src",
        "sex": 1,
        "age": 40,
        "educ_group": 2,
        "weight_long": 1.0,
        "weight_cross": 1.0,
    }
    return default | values


def report(*people: dict) -> list[tuple]:
    result = count_demographics(pl.DataFrame(list(people), schema=SCHEMA))
    assert result.columns == COLUMNS
    return result.rows()


def lines(rows: list[tuple], variable: str) -> list[tuple]:
    return [(row[2], *row[3:]) for row in rows if row[1] == variable]


def test_shares_of_a_wave_with_both_weights():
    out = {"weight_long": 100.0, "weight_cross": 100.0}
    rows = report(
        person(age=40, weight_long=3.0, weight_cross=2.0),
        person(
            sample="seo",
            sex=2,
            age=10,
            educ_group=1,
            weight_long=0.0,
            weight_cross=2.0,
        ),
        person(
            sample="immigrant_1997",
            sex=None,
            age=None,
            educ_group=3,
            weight_long=None,
            weight_cross=4.0,
        ),
        person(
            sample="immigrant_2017",
            sex=2,
            age=50,
            educ_group=None,
            weight_long=5.0,
            weight_cross=2.0,
        ),
        person(sample="latino", **out),
        person(fu_status="moved_out", **out),
        person(fu_status="institution", **out),
        person(fu_status="died", **out),
    )

    # Weights: long 3 + 0 + 0 + 5 = 8, cross 2 + 2 + 4 + 2 = 10.
    assert lines(rows, "sex") == [
        ("1", 1, 0.25, 0.375, 0.2),  # 1/4, 3/8, 2/10
        ("2", 2, 0.5, 0.625, 0.4),  # 2/4, (0 + 5)/8, (2 + 2)/10
        ("missing", 1, 0.25, 0.0, 0.4),
    ]
    assert lines(rows, "age_band") == [
        ("0-15", 1, 0.25, 0.0, 0.2),
        ("35-44", 1, 0.25, 0.375, 0.2),
        ("45-54", 1, 0.25, 0.625, 0.2),
        ("missing", 1, 0.25, 0.0, 0.4),
    ]
    # Ages 40 and 50 only: long 3 + 5 = 8, cross 2 + 2 = 4.
    assert lines(rows, "educ_group") == [
        ("2", 1, 0.5, 0.375, 0.5),
        ("missing", 1, 0.5, 0.625, 0.5),
    ]


@pytest.mark.parametrize("cross", [None, 0.0])
def test_a_wave_without_a_cross_section_weight_has_no_such_share(cross):
    rows = report(
        person(survey_year=1996, weight_long=3.0, weight_cross=cross),
        person(survey_year=1996, sex=2, weight_long=1.0, weight_cross=cross),
    )

    assert lines(rows, "sex") == [
        ("1", 1, 0.5, 0.75, None),
        ("2", 1, 0.5, 0.25, None),
    ]


@pytest.mark.parametrize(
    ("year", "sample", "persons"),
    [
        (1996, "src", 1),
        (1996, "seo", 1),
        (1996, "immigrant_1997", 0),
        (1996, "immigrant_2017", 0),
        (1996, "latino", 0),
        (1997, "immigrant_1997", 1),
        (1997, "immigrant_2017", 1),
        (1997, "latino", 0),
        (2023, "latino", 0),
    ],
)
def test_the_analysis_sample(year, sample, persons):
    rows = report(person(survey_year=year, sample=sample))

    assert sum(row[3] for row in rows if row[1] == "sex") == persons


def test_edges_of_the_age_bands():
    ages = (15, 16, 24, 25, 34, 35, 44, 45, 54, 55, 64, 65)

    rows = report(*(person(age=age) for age in ages))

    assert [row[:2] for row in lines(rows, "age_band")] == [
        ("0-15", 1),
        ("16-24", 2),
        ("25-34", 2),
        ("35-44", 2),
        ("45-54", 2),
        ("55-64", 2),
        ("65+", 1),
    ]


def test_education_is_of_ages_25_to_64():
    people = [(24, 1), (25, 2), (64, 3), (65, 4), (None, 4)]

    rows = report(*(person(age=age, educ_group=group) for age, group in people))

    assert [row[:2] for row in lines(rows, "educ_group")] == [("2", 1), ("3", 1)]


REPAIR_SCHEMA = {
    "survey_year": pl.Int16,
    "fu_status": pl.String,
    "sample": pl.String,
    "_prov_age": pl.String,
    "_prov_race3": pl.String,
    # Null unless a test sets them, so no person is in the ages of education.
    "age": pl.Int64,
    "_prov_educ_years": pl.String,
}


def status(age: str | None, race3: str | None, **values) -> dict:
    default = {"survey_year": 1997, "fu_status": "in_fu", "sample": "src"}
    return default | {"_prov_age": age, "_prov_race3": race3} | values


def test_shares_of_repaired_values():
    result = count_repairs(
        pl.DataFrame(
            [
                status("reported", "reported"),
                status("filled", "reported"),
                status("corrected", "reported"),
                status(None, None),
                status("filled", "filled", sample="latino"),
                status("filled", "filled", fu_status="moved_out"),
                status("filled", "filled", fu_status="institution"),
                status("filled", "filled", fu_status="died"),
            ],
            schema=REPAIR_SCHEMA,
        )
    )

    assert result.columns == ["survey_year", "variable", "status", "persons", "share"]
    # Four persons of the analysis sample; no line for a status nobody has.
    assert result.rows() == [
        (1997, "age", "corrected", 1, 0.25),
        (1997, "age", "filled", 1, 0.25),
        (1997, "age", "reported", 1, 0.25),
        (1997, "age", "missing", 1, 0.25),
        (1997, "race3", "reported", 3, 0.75),
        (1997, "race3", "missing", 1, 0.25),
    ]


def test_lines_are_sorted_by_variable_and_value():
    rows = report(person(sex=None), person(sex=2), person(sex=1))

    assert [row[:3] for row in rows] == [
        (1997, "sex", "1"),
        (1997, "sex", "2"),
        (1997, "sex", "missing"),
        (1997, "age_band", "35-44"),
        (1997, "educ_group", "2"),
    ]
