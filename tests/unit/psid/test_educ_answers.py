"""Own education answers (psid-demographics.md, Education; D-156). Synthetic records."""

import traceback

import polars as pl
import pytest

from src.cleaning.psid_repair import repair_panel
from src.parsers.psid.checks import PsidCheckError
from tests.unit.psid.test_panel import CONFIG, build


def record(year, code, who="head", person=1, sequence=1, module=(0, 0), **family):
    """One person's record of one wave; `module` is the 1995 grade and GED."""
    relation = {"head": (1, 10), "wife": (2, 20), "other": (3, 30), "partner": (9, 88)}
    values = {
        "ER30002": person,
        "relation_code": relation[who][year >= 1983],
        "sequence_number": sequence,
        "educ_code": code,
        "_module_grade": module[0],
        "_module_ged": module[1],
    }
    return build(year, values, **family)


def answers(*records) -> list:
    return repair_panel(pl.concat(records), CONFIG)["educ_answer"].to_list()


def test_the_checkpoint_of_a_reference_person():
    result = answers(
        record(1977, 12, reference_person_checkpoint=1),
        record(1978, 12, reference_person_checkpoint=5),
        record(1979, 12, reference_person_checkpoint=1),
    )

    assert result == [12, None, 12]


def test_the_checkpoint_of_a_wife():
    result = answers(
        record(1977, 12, "wife"),
        record(1978, 12, "wife", spouse_checkpoint=5),
        record(1979, 12, "wife", spouse_checkpoint=1),
        # Her own checkpoint counts, not that of the head.
        record(1980, 12, "wife", reference_person_checkpoint=1),
    )

    assert result == [12, None, 12, None]


@pytest.mark.parametrize(
    ("first", "second", "expected"), [(12, 12, [12, None]), (10, 12, [10, 12])]
)
def test_a_reference_person_of_1972_answers_with_a_change(first, second, expected):
    assert answers(record(1968, first), record(1972, second)) == expected


def test_a_first_record_in_1972_is_an_answer():
    assert answers(record(1972, 12)) == [12]


@pytest.mark.parametrize("who", ["head", "wife"])
def test_from_2013_only_a_change_is_an_answer(who):
    result = answers(
        record(2011, 14, who),
        record(2013, 14, who),
        record(2015, 16, who),
        record(2017, 16, who),
    )

    assert result == [14, None, 16, None]


def test_the_previous_record_can_be_a_copy():
    result = answers(record(2007, 12), record(2011, 14), record(2013, 14))

    assert result == [12, None, None]


def test_a_code_without_a_value_is_not_the_previous_record():
    result = answers(record(2011, 14), record(2013, 99), record(2015, 14))

    assert result == [14, None, None]


@pytest.mark.parametrize(
    ("who", "years"),
    [("head", [1968, 1975, 1985, 2009]), ("wife", [1968, 1972, 1975, 1985, 2009])],
)
def test_the_waves_that_asked_everyone(who, years):
    assert answers(*(record(year, 12, who) for year in years)) == [12] * len(years)


@pytest.mark.parametrize(
    ("interview", "checkpoint", "answer"),
    [(12, 5, 10), (1, 5, 10), (17, 5, 10), (0, 5, None), (99, 5, None), (0, 1, 10)],
)
def test_a_wife_of_1976(interview, checkpoint, answer):
    result = answers(
        record(1975, 10, "wife"),
        record(
            1976,
            10,
            "wife",
            wife_interview=interview,
            spouse_checkpoint=checkpoint,
        ),
    )

    assert result == [10, answer]


@pytest.mark.parametrize(
    ("code", "status", "answer"),
    [
        (10, 2, 12),
        (0, 2, 12),
        (11, 2, 12),
        (13, 2, 13),
        (99, 2, None),
        (98, 2, None),
        (10, 3, 10),
        (10, 1, 10),
    ],
)
def test_a_ged_of_1985(code, status, answer):
    rows = record(1985, code, reference_person_ged=status)

    assert answers(rows) == [answer]
    # The delivered value stays.
    assert rows["educ_years"].to_list() == [code if 1 <= code <= 17 else None]


def test_a_ged_of_a_wife_of_1990():
    assert answers(record(1990, 9, "wife", spouse_ged=2)) == [12]


@pytest.mark.parametrize("who", ["other", "partner"])
def test_a_ged_of_the_family_file_is_not_of_others(who):
    result = answers(record(1985, 9, who, reference_person_ged=2, spouse_ged=2))

    assert result == [9]


@pytest.mark.parametrize("who", ["head", "wife"])
@pytest.mark.parametrize(
    ("code", "module", "checkpoint", "answer"),
    [
        (12, (14, 0), 5, 14),
        (12, (10, 1), 5, 12),
        (12, (10, 5), 5, 10),
        (12, (11, 1), 5, 12),
        (12, (14, 1), 5, 14),
        (0, (12, 0), 5, 12),
        (12, (95, 1), 5, None),
        (12, (0, 1), 5, None),
        (12, (95, 0), 1, 12),
    ],
)
def test_the_module_of_1995(who, code, module, checkpoint, answer):
    result = answers(
        record(1994, 12, who),
        record(
            1995,
            code,
            who,
            module=module,
            reference_person_checkpoint=checkpoint,
            spouse_checkpoint=checkpoint,
        ),
    )

    assert result == [12, answer]


def test_another_member_of_1995_keeps_the_individual_file():
    rows = record(1995, 12, "other", module=(14, 0))

    assert answers(rows) == [12]


def test_another_member_answers_every_wave():
    result = answers(
        *(record(year, 12, "other") for year in (1980, 1981, 1982)),
        record(1985, 11),
    )

    assert result == [12, 12, 12, 11]


def test_a_partner_without_a_record_is_another_member():
    result = answers(record(1984, 12, "partner"), record(1986, 12, "partner"))

    assert result == [12, 12]


@pytest.mark.parametrize("year", [1975, 1978, 2013])
def test_outside_the_family_unit_is_no_answer(year):
    result = answers(
        record(1972, 10),
        record(year, 14, sequence=71, reference_person_checkpoint=1),
    )

    assert result == [10, None]


def test_a_first_record_outside_the_family_unit_is_an_answer():
    result = answers(
        record(1978, 12, sequence=71), record(1979, 12, sequence=71), record(1980, 12)
    )

    assert result == [12, None, None]


def test_rows_in_any_order_and_persons_apart():
    rows = [
        record(2015, 16),
        record(2013, 12, person=2),
        record(2011, 14),
        record(2015, 12, person=2),
        record(2013, 14),
    ]

    assert answers(*rows) == [16, 12, 14, None, None]


def test_the_helpers_are_dropped():
    result = repair_panel(record(1977, 12), CONFIG)

    assert not {"_educ_value", "_educ_asked"} & set(result.columns)
    assert result.schema["educ_answer"] == pl.Float64


@pytest.mark.parametrize(
    ("who", "code"), [("head", 1), ("head", 5), ("wife", 0), ("wife", 1), ("wife", 5)]
)
def test_checkpoint_codes_that_pass(who, code):
    role = "reference_person" if who == "head" else "spouse"

    rows = record(1977, 12, who, **{f"{role}_checkpoint": code})

    assert rows.height == 1


@pytest.mark.parametrize(
    ("who", "code", "variable"),
    [
        ("head", 0, "V5578"),
        ("head", 7777, "V5578"),
        ("head", None, "V5578"),
        ("wife", 7777, "V5566"),
    ],
)
def test_checkpoint_code_fails_without_the_value(who, code, variable):
    role = "reference_person" if who == "head" else "spouse"

    with pytest.raises(PsidCheckError) as error:
        record(1977, 12, who, **{f"{role}_checkpoint": code})

    assert str(error.value) == f"1977 checkpoint_code {variable} fail"
    assert "7777" not in "".join(traceback.format_exception(error.value))


@pytest.mark.parametrize(("who", "sequence"), [("other", 1), ("head", 71)])
def test_checkpoint_code_of_no_role_is_not_checked(who, sequence):
    rows = record(1977, 12, who, sequence=sequence, reference_person_checkpoint=7777)

    assert rows.height == 1
