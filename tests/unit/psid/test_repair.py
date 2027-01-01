"""The repair between waves (psid-demographics.md; D-146, D-148, D-151, D-154, D-155)."""

import polars as pl
import pytest

from src.cleaning.psid_repair import repair_age, repair_panel, repair_race
from src.schemas.silver.psid_silver import validate_psid_silver
from tests.unit.psid.default_options import OPTIONS
from tests.unit.psid.test_panel import CONFIG, build


def person(years, ages=None, born=None, person_id=17001) -> pl.DataFrame:
    """One person, one row per wave; None is a missing age or report."""
    return pl.DataFrame(
        {
            "person_id": [person_id] * len(years),
            "survey_year": years,
            "age_reported": ages or [None] * len(years),
            "birth_year_reported": born or [None] * len(years),
        },
        schema={
            "person_id": pl.Int64,
            "survey_year": pl.Int16,
            "age_reported": pl.Int64,
            "birth_year_reported": pl.Int64,
        },
    )


def repair(*frames: pl.DataFrame) -> pl.DataFrame:
    return repair_age(pl.concat(frames), CONFIG.repair, OPTIONS.age)


@pytest.mark.parametrize(
    ("born", "birth_year"),
    [
        ([1950, 1950, 1951], 1950),
        ([1950, 1950, 1951, 1951], 1951),  # a tie: the latest report
        ([1951, 1951, 1950, 1950], 1950),  # the latest report, not the later year
        ([None, 1950, None], 1950),  # a wave without a report takes the person's
    ],
)
def test_the_most_frequent_birth_year(born, birth_year):
    years = list(range(1983, 1983 + len(born)))

    # The rows are not in the order of the waves.
    result = repair(person(years, born=born).reverse())

    assert result["birth_year"].to_list() == [birth_year] * len(born)
    assert result["age"].to_list() == [year - birth_year for year in years[::-1]]


LATEST_AGE = OPTIONS.age.model_copy(update={"birth_year": "latest"})


@pytest.mark.parametrize(
    ("born", "birth_year", "ages"),
    [
        ([1950, 1950, 1951], 1951, [32, 33, 34]),
        ([1950, 1951, None], 1951, [32, 33, 34]),
    ],
)
def test_the_latest_birth_year(born, birth_year, ages):
    # The rows are not in the order of the waves.
    frame = person([1983, 1984, 1985], born=born).reverse()

    result = repair_age(frame, CONFIG.repair, LATEST_AGE)

    assert result["birth_year"].to_list() == [birth_year] * 3
    assert result["age"].to_list() == ages[::-1]


@pytest.mark.parametrize(
    ("options", "ages", "prov"),
    [
        (OPTIONS.age, [33, 34, 35], "reported"),
        # 1953: 30, 31, 32, each 3 years from the reported age.
        (LATEST_AGE, [30, 31, 32], "corrected"),
    ],
)
def test_the_birth_year_option_decides_what_is_corrected(options, ages, prov):
    frame = person([1983, 1984, 1985], ages=[33, 34, 35], born=[1950, 1950, 1953])

    result = repair_age(frame, CONFIG.repair, options)

    assert result["age"].to_list() == ages
    assert result["_prov_age"].to_list() == [prov] * 3


def test_without_a_report_latest_takes_the_median_too():
    # 1940, 1940, 1939 -> 1940; the last wave alone would give 1939.
    frame = person([1970, 1971, 1972], ages=[30, 31, 33])

    result = repair_age(frame, CONFIG.repair, LATEST_AGE)

    assert result["birth_year"].to_list() == [1940] * 3


def test_the_report_wins_over_the_reported_ages():
    result = repair(person([1983, 1984], ages=[20, 21], born=[1950, None]))

    assert result["birth_year"].to_list() == [1950, 1950]


def test_without_a_report_the_median_of_year_minus_age():
    # 1970 - 30, 1971 - 31, 1972 - 33: 1940, 1940, 1939 -> 1940.
    result = repair(person([1970, 1971, 1972], ages=[30, 31, 33]))

    assert result["birth_year"].to_list() == [1940] * 3
    assert result["age"].to_list() == [30, 31, 32]
    assert result["_prov_age"].to_list() == ["reported"] * 3


def test_a_median_between_two_years_is_rounded_down():
    # 1940 and 1939: 1939.5 -> 1939.
    result = repair(person([1970, 1971], ages=[30, 32]))

    assert result["birth_year"].to_list() == [1939, 1939]
    assert result["age"].to_list() == [31, 32]
    assert result["_prov_age"].to_list() == ["reported", "reported"]


@pytest.mark.parametrize(
    ("reported", "prov"),
    [
        (31, "corrected"),
        (32, "reported"),
        (33, "reported"),
        (34, "reported"),
        (35, "corrected"),
        (None, "filled"),
    ],
)
def test_prov_of_an_age(reported, prov):
    # 1983 - 1950 = 33.
    result = repair(person([1983], ages=[reported], born=[1950]))

    assert result["age"].to_list() == [33]
    assert result["_prov_age"].to_list() == [prov]


def test_persons_are_repaired_apart():
    result = repair(
        person([1983, 1984], born=[1950, 1950]),
        person([1983, 1984], ages=[20, 21], person_id=17002),
        person([1983], person_id=17003),
    )

    assert result["birth_year"].to_list() == [1950, 1950, 1963, 1963, None]
    assert result["age"].to_list() == [33, 34, 20, 21, None]
    assert result["_prov_age"].to_list() == ["filled"] * 2 + ["reported"] * 2 + [None]


@pytest.mark.parametrize(
    ("year", "born", "age"),
    [
        (1970, 1985, None),  # not born yet
        (1983, 1857, None),  # 126
        (1983, 1858, 125),
        (1985, 1985, 0),
    ],
)
def test_the_limits_of_an_age(year, born, age):
    # The report of a later wave gives the birth year of this row.
    result = repair(person([year], ages=[30], born=[born]))

    assert result["birth_year"].to_list() == [born]
    assert result["age"].to_list() == [age]
    assert result["_prov_age"].to_list() == [None if age is None else "corrected"]


def test_an_age_code_999_is_filled():
    result = repair_panel(
        build(1983, {"age": 999, "birth_year": 1950}), CONFIG, OPTIONS
    )

    row = result.select("age_reported", "birth_year", "age", "_prov_age").row(0)
    assert row == (None, 1950, 33, "filled")


@pytest.mark.parametrize(
    ("born", "report"),
    [(0, None), (9999, None), (1857, None), (1858, 1858), (1983, 1983), (1984, None)],
)
def test_a_birth_year_report_outside_the_ages_is_ignored(born, report):
    result = build(1983, {"birth_year": born})

    assert result["birth_year_reported"].to_list() == [report]
    assert result.schema["birth_year_reported"] == pl.Int64


def test_a_wave_before_1983_has_no_birth_year_report():
    result = build(1982, {"relation_code": 1})

    assert result["birth_year_reported"].to_list() == [None]
    assert result.schema == build(1983, {}).schema


def test_born_in_the_survey_year_passes_the_schema():
    result = repair_panel(build(1985, {"age": 1, "birth_year": 1985}), CONFIG, OPTIONS)

    assert result["age"].to_list() == [0]
    assert validate_psid_silver(result, "1985").height == 1


def test_children_by_the_repaired_age_of_each_wave():
    head, child = 10, 30
    # 1985: repaired 17, 18 and 15 are two children; by the reported ages one.
    first = build(
        1985,
        {"relation_code": head, "birth_year": 1945},
        {"ER30002": 2, "relation_code": child, "age": 19, "birth_year": 1968},
        {"ER30002": 3, "relation_code": child, "age": 16, "birth_year": 1967},
        {"ER30002": 4, "relation_code": child, "age": 18, "birth_year": 1970},
    )
    # The same interview number in another wave is another family.
    second = build(
        1986,
        {"ER30001": 18, "relation_code": head},
        {"ER30001": 18, "ER30002": 2, "relation_code": child, "age": 3},
        {"ER30001": 18, "ER30002": 3, "relation_code": child, "age": 4},
    )

    result = repair_panel(pl.concat([first, second]), CONFIG, OPTIONS)

    assert result["age"].to_list() == [40, 17, 18, 15, 40, 3, 4]
    assert result["children_in_family"].to_list() == [2] * 7
    persons = [17001, 17002, 17003, 17004, 18001, 18002, 18003]
    assert result["person_id"].to_list() == persons


def records(years, races, latino=(), person_id=17001) -> pl.DataFrame:
    """One person's waves; `latino` holds the years of a Latino answer."""
    return pl.DataFrame(
        {
            "person_id": [person_id] * len(years),
            "survey_year": years,
            "race3_reported": races,
            "_latino_answer": [year in latino for year in years],
        },
        schema={
            "person_id": pl.Int64,
            "survey_year": pl.Int16,
            "race3_reported": pl.Int8,
            "_latino_answer": pl.Boolean,
        },
    )


@pytest.mark.parametrize(
    ("years", "races", "latino", "race"),
    [
        # Latino four times, white twice: only the white ones count.
        ([1997, 1999, 2001, 2003, 2005, 2007], [3] * 4 + [1] * 2, range(1997, 2004), 1),
        ([1997, 1999], [3, 3], (1997, 1999), 3),
        # Two white answers, five black copies.
        ([1970, 1971, 1975, 1976, 1977, 1978, 1979], [1] * 2 + [2] * 5, (), 1),
        ([1975, 1976], [2, 2], (), 2),
        ([1990, 1991], [2, 1], (), 1),  # a tie: the latest
        ([1991, 1990], [2, 1], (), 2),  # the latest record, not the later row
        # A Latino answer (level 2) before copies that are not Latino (level 3).
        ([1972, 1973, 1974], [3, 1, 1], (1972,), 3),
        # A copy without Latino (level 3) before a Latino copy (level 4).
        ([1975, 1976, 1977], [2, 3, 3], (1976, 1977), 2),
        # The first and the last copy year.
        ([1972, 1973], [1, 2], (), 1),
        ([1972, 1984], [1, 2], (), 1),  # 1984 as an answer would win the tie
        ([1973, 1984, 1985], [2, 2, 1], (), 1),
    ],
)
def test_one_race_of_a_person(years, races, latino, race):
    result = repair_race(records(years, races, latino), CONFIG.repair, OPTIONS.race)

    assert result["race3"].to_list() == [race] * len(years)
    assert "_latino_answer" not in result.columns


# own_answer and latino_answer of the four columns of expected races.
RACE_OPTIONS = [
    ("most_frequent", "only_without_another"),
    ("latest", "only_without_another"),
    ("most_frequent", "other"),
    ("latest", "other"),
]


@pytest.mark.parametrize(
    ("years", "races", "latino", "expected"),
    [
        ([1990, 1991, 1992], [1, 1, 2], (), (1, 2, 1, 2)),
        ([1990, 1997], [1, 3], (1997,), (1, 1, 3, 3)),  # a tie with `other`
        (
            [1997, 1999, 2001, 2003, 2005, 2007],
            [3] * 4 + [1] * 2,
            range(1997, 2004),
            (1, 1, 3, 1),
        ),
        ([1972, 1973, 1984], [1, 2, 2], (), (1, 1, 1, 1)),
        ([1972, 1973, 1974], [3, 1, 1], (1972,), (3, 3, 3, 3)),
        ([1975, 1976, 1977], [2, 3, 3], (1976, 1977), (2, 2, 3, 3)),
    ],
)
def test_the_race_under_each_option(years, races, latino, expected):
    # The rows are not in the order of the waves.
    frame = records(years, races, latino).reverse()

    for (own, latino_answer), race in zip(RACE_OPTIONS, expected, strict=True):
        options = OPTIONS.race.model_copy(
            update={"own_answer": own, "latino_answer": latino_answer}
        )
        result = repair_race(frame, CONFIG.repair, options)

        assert result["race3"].to_list() == [race] * len(years), (own, latino_answer)


def test_the_panel_uses_the_options_of_age_and_race():
    # Latest: born 1953, not 1950; Latino in 1999 counts and is the latest.
    first = build(
        1997, {"relation_code": 10, "birth_year": 1950}, reference_person_race3=1
    )
    second = build(
        1999, {"relation_code": 10, "birth_year": 1953}, reference_person_race3=5
    )
    options = OPTIONS.model_copy(
        update={
            "age": LATEST_AGE,
            "race": OPTIONS.race.model_copy(
                update={"own_answer": "latest", "latino_answer": "other"}
            ),
        }
    )

    result = repair_panel(pl.concat([first, second]), CONFIG, options)

    assert result["birth_year"].to_list() == [1953, 1953]
    assert result["race3"].to_list() == [3, 3]


def test_prov_of_a_race_and_persons_apart():
    result = repair_race(
        pl.concat(
            [
                records([1990, 1991, 1992, 1993], [1, 2, 1, None]),
                records([1990, 1991], [2, None], person_id=17002),
                records([1990], [None], person_id=17003),
            ]
        ),
        CONFIG.repair,
        OPTIONS.race,
    )

    assert result["race3"].to_list() == [1] * 4 + [2, 2, None]
    assert result["_prov_race3"].to_list() == [
        "reported",
        "corrected",
        "reported",
        "filled",
        "reported",
        "filled",
        None,
    ]
    assert result.schema["race3"] == pl.Int8


@pytest.mark.parametrize(
    ("year", "code", "latino"),
    [
        (1968, 3, True),
        (1984, 3, True),
        (1984, 5, False),
        (1985, 3, False),
        (1989, 5, False),
        (1990, 5, True),
        (1990, 3, False),
        (2003, 5, True),
        (2005, 5, False),
        (2005, 3, False),
    ],
)
def test_the_latino_code_of_a_wave(year, code, latino):
    head = 1 if year < 1983 else 10

    result = build(year, {"relation_code": head}, reference_person_race3=code)

    assert result["_latino_answer"].to_list() == [latino]


def test_the_latino_code_of_the_spouse():
    result = build(
        1997,
        {"relation_code": 10},
        {"ER30002": 2, "relation_code": 20},
        spouse_race3=5,
    )

    assert result["_latino_answer"].to_list() == [False, True]


@pytest.mark.parametrize(
    ("years", "race"),
    [((1999, 2001, 2009), 1), ((2005, 2007, 2009), 3)],
)
def test_code_5_is_latino_only_to_2003(years, race):
    # Code 5 twice, then white once: Latino in 1999-2001, Pacific Islander from 2005.
    frames = [
        build(year, {"relation_code": 10}, reference_person_race3=code)
        for year, code in zip(years, (5, 5, 1), strict=True)
    ]

    result = repair_panel(pl.concat(frames), CONFIG, OPTIONS)

    assert result["race3"].to_list() == [race] * 3


def test_a_row_outside_the_family_unit_is_repaired_too():
    first = build(1990, {"relation_code": 10}, reference_person_race3=2)
    second = build(1991, {"relation_code": 10, "sequence_number": 71})  # moved out

    result = repair_panel(pl.concat([first, second]), CONFIG, OPTIONS)

    # Age 40 in both: 1950 and 1951, the median rounded down is 1950.
    assert result["fu_status"].to_list() == ["in_fu", "moved_out"]
    assert result["age"].to_list() == [40, 41]
    assert result["race3"].to_list() == [2, 2]
    assert result["_prov_race3"].to_list() == ["reported", "filled"]


def test_a_child_takes_the_race_of_no_one_else():
    # 1990: a child of the family; 1991: a reference person of its own.
    first = build(
        1990,
        {"relation_code": 10},
        {"ER30002": 2, "relation_code": 30},
        {"ER30002": 3, "relation_code": 30},
        reference_person_race3=1,
    )
    second = build(1991, {"ER30002": 2, "relation_code": 10}, reference_person_race3=2)

    result = repair_panel(pl.concat([first, second]), CONFIG, OPTIONS)

    assert result["race3"].to_list() == [1, 2, None, 2]
    assert result["_prov_race3"].to_list() == ["reported", "filled", None, "reported"]
    assert validate_psid_silver(result, "repair").height == 4
