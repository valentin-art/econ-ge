"""Repair of the years of education (psid-demographics.md, Education; D-150, D-157).

Synthetic records only. A reference person answers in 1975, 1985 and 2009, and in the
other waves of 1976-2011 with checkpoint 1; checkpoint 5 is a copy. Code 0 and a wave
of 1969-1971, 1973 or 1974 are rows without a value.
"""

import random
from collections import Counter
from itertools import combinations_with_replacement
from typing import Any

import polars as pl
import pytest

from src.cleaning.psid_reports import count_education_zeros
from src.cleaning.psid_repair import _nearest_series, repair_panel
from src.config.psid_choices import PsidChoices
from tests.unit.psid.default_choices import CHOICES, DEFAULT_CHOICES
from tests.unit.psid.test_educ_answers import record
from tests.unit.psid.test_panel import CONFIG

# Family codes, passed on as keywords of any name.
NEW: dict[str, Any] = {"reference_person_checkpoint": 1}
COPY: dict[str, Any] = {"reference_person_checkpoint": 5}


def row(year, code=12, born=1940, who="head", age=None, **rest):
    age = year - born if age is None else age
    frame = record(year, code, who, **rest)
    return frame.with_columns(
        age_reported=pl.lit(None if age == 999 else age, pl.Int64),
        birth_year_reported=pl.lit(None, pl.Int64),
    )


def chosen(**education) -> PsidChoices:
    """The shipped choices with some education keys changed."""
    changed = {**DEFAULT_CHOICES["education"], **education}
    return PsidChoices.model_validate({**DEFAULT_CHOICES, "education": changed})


def repaired(*rows, choices=CHOICES) -> pl.DataFrame:
    return repair_panel(pl.concat(rows), CONFIG, choices)


def years(*rows, choices=CHOICES) -> list:
    return repaired(*rows, choices=choices)["educ_years"].to_list()


def degree(year) -> dict[str, Any]:
    return {"reference_person_degree": year}


@pytest.mark.parametrize(
    ("answers", "expected"),
    [
        ((12, 12, 10, 12), [12, 12, 12, 12]),
        ((10, 12, 14, 16), [10, 12, 14, 16]),
        # The value given more often.
        ((12, 10, 12), [12, 12, 12]),
        # Equally often given: the later answers stay.
        ((12, 10, 14), [10, 10, 14]),
        ((10, 14, 12, 16), [10, 12, 12, 16]),
        ((12, 14, 12, 16), [12, 12, 12, 16]),
        # Two answers are not corrected.
        ((12, 10), [12, 10]),
    ],
)
def test_the_nearest_series(answers, expected):
    rows = (row(1976 + n, code, who="other") for n, code in enumerate(answers))

    assert years(*rows) == expected


def test_the_series_against_every_series():
    draw = random.Random(1)
    for _ in range(1500):
        answers: list[float] = draw.choices(
            [8, 10, 11, 12, 14, 16], k=draw.randint(3, 6)
        )
        given = Counter(answers)

        def key(series, answers=answers, given=given):
            distances = [abs(z - a) for z, a in zip(series, answers, strict=True)]
            frequency = sum(given[z] for z in series)
            latest = [-z for z in reversed(series)]
            return sum(distances), -frequency, distances[::-1], latest

        every = combinations_with_replacement(sorted(given), len(answers))
        assert _nearest_series(answers) == list(min(every, key=key)), answers


def test_copies_do_not_enter_the_series():
    result = years(
        row(1976, 12, **NEW),
        row(1977, 10, **NEW),
        # With these four copies in, 12 would be the series.
        *(row(year, 12, **COPY) for year in range(1978, 1982)),
        row(1982, 14, **NEW),
    )

    # 12, 10, 14 gives 10, 10, 14.
    assert result == [10] * 6 + [14]


@pytest.mark.parametrize(
    ("born", "date", "expected"),
    [
        (1940, 84, [13, 13, 13, 14, 15, 16, 16]),
        # Without a date, from 13 at age 20.
        (1959, 0, [13, 14, 15, 16, 16, 16, 16]),
        # The date is of the wave of the new answer.
        (1940, 85, [13, 13, 13, 13, 14, 15, 16]),
        # Just after the earlier answer.
        (1940, 80, [13, 16, 16, 16, 16, 16, 16]),
        # Not later than the earlier answer: no date.
        (1940, 79, [13, 13, 13, 13, 13, 13, 16]),
        (1940, 78, [13, 13, 13, 13, 13, 13, 16]),
        (1959, 78, [13, 14, 15, 16, 16, 16, 16]),
    ],
)
def test_a_rise_between_two_answers(born, date, expected):
    result = years(
        row(1979, 13, born, **NEW),
        *(row(year, 13, born, **COPY) for year in range(1980, 1985)),
        row(1985, 16, born, **degree(date)),
    )

    assert result == expected


def test_a_date_of_2009():
    rows = repaired(
        row(1999, 12, 1969, **NEW),
        *(row(year, 12, 1969, **COPY) for year in (2001, 2003, 2005, 2007)),
        row(2009, 16, 1969, **degree(2004)),
    )

    assert rows["educ_years"].to_list() == [12, 13, 15, 16, 16, 16]
    assert rows["educ_school_year"].to_list() == [None] * 5 + [2004]
    assert rows["educ_group"].to_list() == [2, 3, 3, 4, 4, 4]


@pytest.mark.parametrize(
    ("age", "expected"),
    [(19, [12, 13, 14, 14]), (24, [12, 13, 14, 14]), (25, [12, 12, 12, 14])],
)
def test_a_rise_without_a_date_grows_below_25(age, expected):
    born = 1972 - age
    result = years(
        row(1972, 12, born), row(1973, 0, born), row(1974, 0, born), row(1975, 14, born)
    )
    assert result == expected


def test_growth_counts_calendar_years_between_biennial_waves():
    # From 12 at age 20 in 1997: 14 in 1999, then 16 in 2001 and 2003.
    result = years(
        row(1997, 12, 1977, **NEW),
        *(row(year, 12, 1977, **COPY) for year in (1999, 2001, 2003)),
        row(2005, 16, 1977, **NEW),
    )

    assert result == [12, 14, 16, 16, 16]


def test_a_row_outside_the_family_unit_takes_the_answers_around_it():
    rows = repaired(
        row(1975, 12),
        row(1976, 14, sequence=71),
        row(1977, 12, **NEW),
    )

    assert rows["educ_answer"].to_list() == [12, None, 12]
    assert rows["educ_years"].to_list() == [12, 12, 12]


def test_the_repaired_age_counts_not_the_reported_one():
    # Born 1953 by three reports of four, so 19 in 1972; 30 is reported there.
    result = years(
        row(1972, 12, age=30),
        row(1973, 0, 1953),
        row(1974, 0, 1953),
        row(1975, 14, 1953),
    )

    assert result == [12, 13, 14, 14]


def test_without_an_age_the_earlier_answer_holds():
    result = years(
        row(1972, 12, age=999),
        row(1973, 0, age=999),
        row(1975, 14, age=999),
        row(1976, 0, age=999),
    )

    # Nor is the last row, a wave without a value, filled.
    assert result == [12, 12, 14, None]


def test_equal_answers_fill_the_gap():
    result = years(row(1972, 12, 1960), row(1973, 0, 1960), row(1975, 12, 1960))

    assert result == [12, 12, 12]


def test_two_falling_answers_stay():
    result = years(row(1972, 12, 1953), row(1973, 0, 1953), row(1975, 10, 1953))

    assert result == [12, 12, 10]


def test_the_date_of_a_changed_answer_is_not_used():
    # 10, 14, 12 becomes 10, 12, 12; 14 came with a college date of 1983.
    rows = repaired(
        row(1979, 10, **NEW),
        row(1984, 10, **COPY),
        row(1985, 14, reference_person_last_college=83),
        row(1986, 12, **NEW),
    )

    assert rows["educ_years"].to_list() == [10, 10, 12, 12]
    assert rows["educ_school_year"].to_list() == [None, None, 1983, None]


@pytest.mark.parametrize(("age", "filled"), [(24, None), (25, 12)])
def test_before_the_first_answer(age, filled):
    born = 1969 - age
    result = years(row(1969, 0, born), row(1975, 12, born))

    assert result == [filled, 12]


@pytest.mark.parametrize(("age", "filled"), [(24, None), (25, 12)])
def test_a_wave_without_a_value_after_the_last_answer(age, filled):
    born = 1977 - age
    result = years(row(1976, 12, born, **NEW), row(1977, 0, born, **COPY))

    assert result == [12, filled]


def test_a_copy_after_the_last_answer_keeps_it():
    rows = repaired(row(1976, 12, 1960, **NEW), row(1977, 14, 1960, **COPY))

    assert rows["educ_years"].to_list() == [12, 12]
    assert rows["educ_years_reported"].to_list() == [12, 14]
    assert rows["_prov_educ_years"].to_list() == ["reported", "corrected"]


def test_the_statuses():
    rows = repaired(
        row(1969, 0, 1960),
        row(1975, 12, 1960),
        row(1976, 99, 1945, person=2, **NEW),
        row(1976, 12, 1960, **COPY),
    )

    assert rows["_prov_educ_years"].to_list() == [None, "reported", None, "reported"]
    rows = repaired(row(1975, 12), row(1976, 0, **COPY))
    assert rows["_prov_educ_years"].to_list() == ["reported", "filled"]
    assert rows["educ_years_reported"].to_list() == [12, None]


@pytest.mark.parametrize(
    ("code", "status"), [(10, "corrected"), (0, "filled"), (12, "reported")]
)
def test_a_ged(code, status):
    rows = repaired(row(1985, code, reference_person_ged=2))

    assert rows["educ_years"].to_list() == [12]
    assert rows["_prov_educ_years"].to_list() == [status]


def test_a_module_grade():
    rows = repaired(row(1995, 12, module=(14, 0)))

    assert rows["educ_years"].to_list() == [14]
    assert rows["_prov_educ_years"].to_list() == ["corrected"]


@pytest.mark.parametrize(("grade", "expected"), [(16, [12, 16, 16]), (0, [12, 12, 16])])
def test_the_date_of_1995_is_of_the_module(grade, expected):
    result = years(
        row(1993, 12, **NEW),
        row(1994, 12, **COPY),
        row(1995, 16, module=(grade, 0), school=1994, **NEW),
    )

    assert result == expected


def date(year, value, who="head", **codes):
    """`_educ_school_year` of one record."""
    return record(year, value, who, **codes)["_educ_school_year"].item()


@pytest.mark.parametrize(
    ("who", "role"), [("head", "reference_person"), ("wife", "spouse")]
)
@pytest.mark.parametrize("year", [1985, 2009])
@pytest.mark.parametrize(
    ("value", "variable"),
    [
        (11, None),
        (12, "high_school"),
        (13, "last_college"),
        (15, "last_college"),
        (16, "degree"),
        (17, "last_college"),
    ],
)
def test_the_school_date_of_a_value(who, role, year, value, variable):
    code = {"high_school": 70, "last_college": 75, "degree": 80}
    codes: dict[str, Any] = {
        f"{role}_{name}": date + 1900 if year == 2009 else date
        for name, date in code.items()
    }

    expected = None if variable is None else 1900 + code[variable]
    assert date(year, value, who, **codes) == expected


def test_without_a_degree_year_16_takes_the_last_college_year():
    codes: dict[str, Any] = {
        "reference_person_degree": 98,
        "reference_person_last_college": 75,
    }

    assert date(1985, 16, **codes) == 1975


@pytest.mark.parametrize(
    ("year", "code", "expected"),
    [
        (1985, 1, 1901),
        (1985, 85, 1985),
        (1985, 0, None),
        (1985, 86, None),
        (1985, 97, None),
        (1985, 98, None),
        (1985, 99, None),
        (1995, 1950, 1950),
        (1995, 1995, 1995),
        (1995, 1943, None),
        (1995, 9996, None),
        (1995, 9998, None),
        (2009, 1901, 1901),
        (2009, 2009, 2009),
        (2009, 1900, None),
        (2009, 2010, None),
        (2009, 9996, None),
    ],
)
def test_the_codes_of_a_school_date(year, code, expected):
    if year == 1995:
        assert date(year, 12, module=(12, 0), school=code) == expected
    else:
        assert date(year, 12, reference_person_high_school=code) == expected


@pytest.mark.parametrize(("who", "sequence"), [("other", 1), ("head", 71)])
def test_no_school_date_outside_the_roles(who, sequence):
    result = date(1985, 12, who, sequence=sequence, reference_person_high_school=70)

    assert result is None


def test_persons_apart_and_rows_in_any_order():
    rows = [
        row(1975, 14, 1953),
        row(1975, 10, 1953, person=2),
        row(1973, 0, 1953),
        row(1972, 10, 1953, person=2),
        row(1972, 12, 1953),
    ]

    assert years(*rows) == [14, 10, 13, 10, 12]


def test_zero_years_at_any_age_where_given_and_from_25_elsewhere():
    rows = repaired(
        row(1979, 0, 1959, who="other"),  # 20
        row(1983, 0, 1959),  # 24, given as reference person
        row(1985, 99, 1959),  # 26
        row(1990, 99, 1959, sequence=71),  # 31, moved out
    )

    assert rows["educ_years"].to_list() == [None, 0, 0, 0]
    assert rows["educ_group"].to_list() == [None, 1, 1, 1]
    assert rows["_prov_educ_years"].to_list() == [None, "filled", "filled", "filled"]
    assert rows["educ_answer"].to_list() == [None] * 4
    assert rows["educ_years_reported"].to_list() == [None] * 4


@pytest.mark.parametrize(("age", "expected"), [(24, None), (25, 0)])
def test_zero_years_of_another_row_from_25(age, expected):
    born = 1979 - age

    assert years(row(1979, 99, born), row(1983, 0, born)) == [expected, 0]


def test_the_row_of_1968_is_filled_but_gives_no_zero():
    assert years(row(1968, 0), row(1975, 99)) == [None, None]
    assert years(row(1968, 0), row(1975, 0)) == [0, 0]


@pytest.mark.parametrize(
    ("who", "year", "expected"),
    [
        ("wife", 1975, 0),
        ("wife", 1985, 0),
        ("other", 1985, None),
        # A first-year cohabitor has no record of their own in the family file.
        ("partner", 1985, None),
    ],
)
def test_who_can_give_zero_years(who, year, expected):
    assert years(row(year, 0, who=who)) == [expected]


@pytest.mark.parametrize("who", ["head", "other"])
def test_an_answer_in_any_wave_rules_zero_years_out(who):
    rows = repaired(row(1976, 0, **NEW), row(1985, 8, who=who))

    # The row of 1976 takes the answer, from age 25.
    assert rows["educ_years"].to_list() == [8, 8]


def test_zero_years_without_an_age():
    result = years(row(1975, 99, age=999), row(1985, 0, age=999))

    assert result == [None, 0]


def test_zero_years_of_one_person_only():
    result = years(row(1975, 0), row(1975, 99, person=2))

    assert result == [0, None]


@pytest.mark.parametrize(
    ("min_answers", "expected"),
    [(3, [12, 12, 12]), (4, [12, 10, 12]), ("never", [12, 10, 12])],
)
def test_smoothing_from_the_chosen_number_of_answers(min_answers, expected):
    rows = (row(1976 + n, code, who="other") for n, code in enumerate((12, 10, 12)))

    assert years(*rows, choices=chosen(min_answers=min_answers)) == expected


@pytest.mark.parametrize(("min_answers", "expected"), [(3, [12, 10]), (2, [10, 10])])
def test_two_answers_are_smoothed_only_from_2(min_answers, expected):
    rows = (row(1976, 12, who="other"), row(1977, 10, who="other"))

    assert years(*rows, choices=chosen(min_answers=min_answers)) == expected


@pytest.mark.parametrize(
    ("min_answers", "expected"),
    [(3, [12, 13, 14, 14, 14, 14]), ("never", [12, 13, 14, 16, 16, 14])],
)
def test_answers_as_given_still_grow(min_answers, expected):
    rows = (
        row(1977, 12, 1957, **NEW),
        row(1978, 12, 1957, **COPY),
        row(1979, 12, 1957, **COPY),
        row(1980, 16, 1957, **NEW),
        row(1981, 16, 1957, **COPY),
        row(1982, 14, 1957, **NEW),
    )

    assert years(*rows, choices=chosen(min_answers=min_answers)) == expected


@pytest.mark.parametrize(
    ("min_answers", "expected"),
    [(3, [10, 10, 12, 12]), ("never", [10, 14, 14, 12])],
)
def test_answers_as_given_keep_their_school_date(min_answers, expected):
    rows = (
        row(1979, 10, **NEW),
        row(1984, 10, **COPY),
        row(1985, 14, reference_person_last_college=83),
        row(1986, 12, **NEW),
    )

    assert years(*rows, choices=chosen(min_answers=min_answers)) == expected


@pytest.mark.parametrize(
    ("grow_before_age", "date", "expected"),
    [
        (25, 0, [13, 14, 15, 16, 16, 16, 16]),
        (0, 0, [13, 13, 13, 13, 13, 13, 16]),
        # A school date does not depend on the age of growth.
        (0, 84, [13, 13, 13, 14, 15, 16, 16]),
    ],
)
def test_the_chosen_age_of_growth(grow_before_age, date, expected):
    rows = (
        row(1979, 13, 1959, **NEW),
        *(row(year, 13, 1959, **COPY) for year in range(1980, 1985)),
        row(1985, 16, 1959, **degree(date)),
    )

    assert years(*rows, choices=chosen(grow_before_age=grow_before_age)) == expected


@pytest.mark.parametrize(
    ("grow_before_age", "expected"),
    [(30, [12, 13, 14, 14]), (25, [12, 12, 12, 14])],
)
def test_growth_from_an_answer_at_27(grow_before_age, expected):
    rows = (row(year, code, 1945) for year, code in ((1972, 12), (1973, 0)))
    later = (row(year, code, 1945) for year, code in ((1974, 0), (1975, 14)))
    choices = chosen(grow_before_age=grow_before_age, fill_from_age=30)

    assert years(*rows, *later, choices=choices) == expected


@pytest.mark.parametrize(("age", "filled"), [(29, None), (30, 12)])
def test_the_chosen_age_of_filling(age, filled):
    choices = chosen(fill_from_age=30)
    born = 1969 - age
    before = years(row(1969, 0, born), row(1975, 12, born), choices=choices)
    born = 1977 - age
    after = years(
        row(1976, 12, born, **NEW), row(1977, 0, born, **COPY), choices=choices
    )

    assert before == [filled, 12]
    assert after == [12, filled]


def zero_rows():
    return (
        row(1979, 0, 1959, who="other"),  # 20
        row(1983, 0, 1959),  # 24, given as reference person
        row(1985, 99, 1959),  # 26
        row(1990, 99, 1959, sequence=71),  # 31, moved out
    )


@pytest.mark.parametrize(
    ("fill_from_age", "expected"),
    [(25, [None, 0, 0, 0]), (30, [None, 0, None, 0])],
)
def test_zero_years_of_other_rows_from_the_age_of_filling(fill_from_age, expected):
    assert years(*zero_rows(), choices=chosen(fill_from_age=fill_from_age)) == expected


@pytest.mark.parametrize("fill_from_age", [25, 30])
def test_missing_gives_nobody_zero_years(fill_from_age):
    choices = chosen(zero_years="missing", fill_from_age=fill_from_age)
    rows = repaired(*zero_rows(), choices=choices)

    for column in ("educ_years", "educ_group", "_prov_educ_years"):
        assert rows[column].to_list() == [None] * 4
    zeros = count_education_zeros(rows).write_csv()
    assert zeros == "birth_decade,sample,persons\n"


def test_missing_keeps_the_answer_of_another_wave():
    rows = (row(1976, 0, **NEW), row(1985, 8))

    assert years(*rows, choices=chosen(zero_years="missing")) == [8, 8]
