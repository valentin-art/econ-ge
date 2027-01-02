"""Annual hours (D-165, D-166): synthetic records, variables from the real panel.yaml."""

import polars as pl
import pytest

from src.cleaning.psid_labor import (
    hours_without_spouse,
    unknown_labor_codes,
    unmatched_hours_totals,
)
from src.cleaning.psid_panel import build_wave
from src.config.psid_options import PsidOptions
from src.config.psid_panel import SURVEY_YEARS
from src.parsers.psid.checks import PsidCheckError
from src.schemas.silver.psid_silver import validate_psid_silver
from tests.unit.psid.default_options import DEFAULT_OPTIONS
from tests.unit.psid.test_panel import CONFIG, OPTIONS, bronze, build, families

HOURS = "reference_person_annual_hours"
SPOUSE_HOURS = "spouse_annual_hours"


def labor_options(**values) -> PsidOptions:
    labor = DEFAULT_OPTIONS["labor"] | values
    return PsidOptions.model_validate(DEFAULT_OPTIONS | {"labor": labor})


def couple(year: int, head: int, spouse: int, **kwargs) -> list[tuple]:
    """(annual_hours, missing flag) of the reference person and the spouse."""
    first, second = (1, 2) if year < 1983 else (10, 20)
    rows = build(
        year,
        {"relation_code": first},
        {"relation_code": second, "ER30002": 2, "sequence_number": 2},
        **{HOURS: head, SPOUSE_HOURS: spouse},
        **kwargs,
    )
    return rows.select("annual_hours", "_prov_annual_hours_missing").rows()


@pytest.mark.parametrize(
    ("code", "max_hours", "hours"),
    [
        (0, 8760, 0),
        (1, 8760, 1),
        (5840, 8760, 5840),
        (5841, 8760, 5841),
        (8760, 8760, 8760),
        (8761, 8760, None),
        (9999, 8760, None),
        (0, 5840, 0),
        (5840, 5840, 5840),
        (5841, 5840, None),
        (8760, 5840, None),
        (9999, 5840, None),
    ],
)
def test_a_total_above_the_limit_is_missing(code, max_hours, hours):
    got = couple(1975, code, code, options=labor_options(max_annual_hours=max_hours))

    assert got == [(hours, hours is None)] * 2


@pytest.mark.parametrize(
    ("year", "head", "spouse", "kept"),
    [
        (1994, 6730, 6730, (6730, None)),
        (1994, 7800, 7800, (7800, 7800)),
        (1995, 6730, 6730, (6730, 6730)),
        (1995, 7800, 7800, (7800, 7800)),
        (1996, 7800, 7800, (None, 7800)),
        (1996, 6730, 6730, (6730, 6730)),
    ],
)
def test_a_wild_code_is_missing_for_its_wave_and_role_only(year, head, spouse, kept):
    got = couple(year, head, spouse)

    assert got == [(value, value is None) for value in kept]


@pytest.mark.parametrize("year", SURVEY_YEARS)
def test_each_role_reads_its_own_variable(year):
    assert couple(year, 2000, 1000) == [(2000, False), (1000, False)]


@pytest.mark.parametrize(
    ("year", "code", "hours"),
    [
        (1975, 2, 1000),
        (1975, 9, None),
        (2017, 20, 1000),
        (2017, 22, 1000),
        (2017, 88, None),
        (2017, 90, None),
        (2017, 92, None),
    ],
)
def test_only_a_spouse_with_a_record_has_hours(year, code, hours):
    row = build(year, {"relation_code": code}, options=OPTIONS, **{SPOUSE_HOURS: 1000})

    # Without a record there is no source, so the flag stays false.
    assert row["annual_hours"].to_list() == [hours]
    assert row["_prov_annual_hours_missing"].to_list() == [False]


def test_others_and_people_outside_the_family_unit_have_none():
    rows = build(
        2017,
        {"relation_code": 30},
        {"relation_code": 10, "ER30002": 2, "sequence_number": 71},
        options=OPTIONS,
        **{HOURS: 2000},
    )

    assert rows["role"].to_list() == ["other", None]
    assert rows["annual_hours"].to_list() == [None, None]
    assert rows["_prov_annual_hours_missing"].to_list() == [False, False]
    assert rows.schema["annual_hours"] == pl.Int64


def hours_failure(year: int, change) -> tuple[str, str | None]:
    family = change(families(year), CONFIG.labor.annual_hours.spouse[year])
    people = bronze(year, {"relation_code": 10})
    with pytest.raises(PsidCheckError) as error:
        build_wave(year, people, family, CONFIG, OPTIONS)
    return error.value.check, error.value.variable


@pytest.mark.parametrize(
    ("change", "check"),
    [
        (lambda frame, name: frame.drop(name), "bronze_columns"),
        (lambda frame, name: frame.cast({name: pl.Float64}), "column_type"),
    ],
)
def test_a_missing_or_decimal_hours_variable_fails(change, check):
    assert hours_failure(2017, change) == (check, "ER71254")


def accuracy(year: int, role: str, *codes: int | None) -> dict:
    """The codes of the accuracy variables of the role, in the order of panel.yaml."""
    assert len(codes) == len(getattr(CONFIG.labor.accuracy, role).get(year, ()))
    return {f"{role}_accuracy_{i}": code for i, code in enumerate(codes)}


# D-166; the codes are those of the codebooks.
@pytest.mark.parametrize(
    ("year", "codes", "status"),
    [
        (1968, (0,), "reported"),
        (1968, (1,), "assigned"),
        (1968, (2,), "assigned"),
        (1968, (5,), "assigned"),
        (1968, (3,), "unknown"),
        (1969, (1,), "assigned"),
        (1969, (2,), "assigned"),
        (1969, (5,), "unknown"),
        (1969, (None,), "unknown"),
        (1984, (2,), "assigned"),
        (1985, (0, 0, 0), "reported"),
        (1985, (2, 0, 0), "assigned"),
        (1985, (0, 1, 0), "assigned"),
        (1985, (0, 0, 2), "assigned"),
        (1985, (0, 0, 5), "unknown"),
        (1985, (0, 0, None), "unknown"),
        (1985, (1, None, 9), "assigned"),
        (1992, (0, 0, 1), "assigned"),
        (1993, (), "unknown"),
        (2007, (), "unknown"),
        (2009, (0, 0, 0), "reported"),
        (2009, (1, 0, 0), "assigned"),
        (2009, (0, 2, 0), "assigned"),
        (2009, (0, 0, 3), "assigned"),
        (2009, (4, 0, 0), "assigned"),
        (2009, (0, 5, 0), "assigned"),
        (2009, (0, 6, 0), "unknown"),
    ],
)
def test_the_accuracy_codes_give_the_status(year, codes, status):
    for role, row in (("reference_person", 0), ("spouse", 1)):
        family = families(year, **accuracy(year, role, *codes))
        first, second = (1, 2) if year < 1983 else (10, 20)
        people = bronze(
            year,
            {"relation_code": first},
            {"relation_code": second, "ER30002": 2, "sequence_number": 2},
        )

        rows = build_wave(year, people, family, CONFIG, OPTIONS)

        # The codes of one role do not touch the other.
        other = "unknown" if 1993 <= year <= 2007 else "reported"
        expected = [status, other] if row == 0 else [other, status]
        assert rows["_prov_annual_hours"].to_list() == expected, role


def test_zero_hours_have_a_status_and_missing_hours_none():
    codes = accuracy(1975, "reference_person", 0) | accuracy(1975, "spouse", 1)
    rows = build(
        1975,
        {"relation_code": 1},
        {"relation_code": 2, "ER30002": 2, "sequence_number": 2},
        {"relation_code": 3, "ER30002": 3, "sequence_number": 3},
        **{HOURS: 0, SPOUSE_HOURS: 9999},
        **codes,
    )

    assert rows["annual_hours"].to_list() == [0, None, None]
    assert rows["_prov_annual_hours"].to_list() == ["reported", None, None]
    assert rows.schema["_prov_annual_hours"] == pl.String


def warned(year: int, relation: int, **codes) -> list[str]:
    first = 1 if year < 1983 else 10
    family = families(year, **codes)
    people = bronze(
        year,
        {"relation_code": first},
        {"relation_code": relation, "ER30002": 2, "sequence_number": 2},
    )
    rows = build_wave(year, people, family, CONFIG, OPTIONS)
    return unknown_labor_codes(rows, family, year, CONFIG)


@pytest.mark.parametrize(
    ("year", "relation", "codes", "variables"),
    [
        (1968, 2, {"reference_person_accuracy_0": 5}, []),
        (1969, 2, {"reference_person_accuracy_0": 5}, ["V466"]),
        (1969, 2, {"spouse_accuracy_0": None}, ["V476"]),
        (1985, 20, {"spouse_accuracy_1": 3}, ["V11255"]),
        (2009, 20, {"reference_person_accuracy_2": 6}, ["ER46766"]),
        (2009, 20, {"reference_person_accuracy_2": 5}, []),
        # No spouse with a record: the spouse's codes of the family are not read.
        (2009, 88, {"spouse_accuracy_0": 6}, []),
    ],
)
def test_an_undocumented_or_empty_accuracy_code_is_named(
    year, relation, codes, variables
):
    assert warned(year, relation, **codes) == variables


@pytest.mark.parametrize(
    ("hours", "status"),
    [(None, "reported"), (10, None), (10, "imputed")],
)
def test_the_schema_ties_the_status_to_the_hours(hours, status):
    row = build(1975, {"relation_code": 1}).with_columns(
        annual_hours=pl.lit(hours, pl.Int64),
        _prov_annual_hours=pl.lit(status, pl.String),
    )

    with pytest.raises(PsidCheckError) as error:
        validate_psid_silver(row, "1975")

    assert error.value.variable == "_prov_annual_hours"


# D-167, D-168; the missing codes 99.9 and 999 are those of the codebooks.
def labor_row(year: int, role: str = "reference_person", options=OPTIONS, **codes):
    """The row of one person of the role; `codes` are by name, without the role."""
    if role == "reference_person":
        relation = 1 if year < 1983 else 10
    else:
        relation = 2 if year < 1983 else 20
    named = {f"{role}_{name}": code for name, code in codes.items()}
    rows = build(year, {"relation_code": relation}, options=options, **named)
    return rows.to_dicts()[0]


ROLES = ("reference_person", "spouse")


@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize(
    ("code", "weeks", "missing", "full_year"),
    [
        (0, 0.0, False, False),
        (0.1, 0.1, False, False),
        (39.9, 39.9, False, False),
        (40, 40.0, False, True),
        (52, 52.0, False, True),
        (52.1, None, True, None),
        (99.9, None, True, None),
        (None, None, True, None),
    ],
)
def test_weeks_worked(role, code, weeks, missing, full_year):
    row = labor_row(1995, role, weeks=code)

    assert row["weeks_worked"] == weeks
    assert row["_prov_weeks_worked_missing"] is missing
    assert row["full_year"] is full_year


@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize(
    ("code", "hours", "missing", "full_time"),
    [
        (0, None, False, None),
        (1, 1.0, False, False),
        (34, 34.0, False, False),
        (35, 35.0, False, True),
        (112, 112.0, False, True),
        (113, None, True, None),
        (999, None, True, None),
        (None, None, True, None),
    ],
)
def test_usual_hours(role, code, hours, missing, full_time):
    row = labor_row(1995, role, weekly_hours=code)

    assert row["usual_hours"] == hours
    assert row["_prov_usual_hours_missing"] is missing
    assert row["full_time"] is full_time


@pytest.mark.parametrize("role", ROLES)
def test_the_whole_weeks_of_2019(role):
    row = labor_row(2019, role, weeks=40)

    assert (row["weeks_worked"], row["full_year"]) == (40.0, True)


@pytest.mark.parametrize("year", [y for y in SURVEY_YEARS if y >= 1994])
def test_each_role_reads_its_own_weeks_and_hours(year):
    first, second = 10, 20
    rows = build(
        year,
        {"relation_code": first},
        {"relation_code": second, "ER30002": 2, "sequence_number": 2},
        options=OPTIONS,
    )

    assert rows.select("weeks_worked", "usual_hours").rows() == [
        (52.0, 40.0),
        (30.0, 20.0),
    ]


@pytest.mark.parametrize(
    ("year", "scheme"),
    [
        (1968, None),
        (1993, None),
        (1994, "psid_main_jobs"),
        (2001, "psid_main_jobs"),
        (2003, "psid_all_jobs"),
        (2023, "psid_all_jobs"),
    ],
)
def test_the_scheme_of_the_wave(year, scheme):
    row = labor_row(year)

    assert row["hours_scheme"] == scheme
    assert (row["weeks_worked"] is None) == (scheme is None)
    assert (row["usual_hours"] is None) == (scheme is None)
    assert row["_prov_weeks_worked_missing"] is False
    assert row["_prov_usual_hours_missing"] is False


@pytest.mark.parametrize("relation", [30, 88])
def test_a_person_without_a_source_has_no_weeks_or_hours(relation):
    row = build(2017, {"relation_code": relation}, options=OPTIONS).to_dicts()[0]

    for name in ("weeks_worked", "usual_hours", "hours_scheme"):
        assert row[name] is None, name
    for name in ("full_time_year", "full_year", "full_time"):
        assert row[name] is None, name
    assert row["_prov_weeks_worked_missing"] is False
    assert row["_prov_usual_hours_missing"] is False


@pytest.mark.parametrize(
    ("year", "hours", "full"),
    [
        (1975, 1819, False),
        (1975, 1820, True),
        (1995, 1819, False),
        (2019, 1820, True),
        (1975, 9999, None),
    ],
)
def test_full_time_year(year, hours, full):
    assert labor_row(year, annual_hours=hours)["full_time_year"] is full


def test_the_option_moves_the_full_time_year_only():
    strict = labor_options(full_time_hours=2001)
    default, changed = (
        build(2017, {"relation_code": 10}, options=options)  # 2000 hours
        for options in (OPTIONS, strict)
    )

    assert changed.schema == default.schema
    assert default["full_time_year"].to_list() == [True]
    assert changed["full_time_year"].to_list() == [False]
    assert changed.drop("full_time_year").equals(default.drop("full_time_year"))


@pytest.mark.parametrize("name", ["weeks", "weekly_hours"])
def test_a_missing_variable_of_weeks_or_hours_fails(name):
    variable = getattr(CONFIG.labor, name).spouse[2017]
    family = families(2017).drop(variable)

    with pytest.raises(PsidCheckError) as error:
        build_wave(2017, bronze(2017, {"relation_code": 10}), family, CONFIG, OPTIONS)

    assert (error.value.check, error.value.variable) == ("bronze_columns", variable)


@pytest.mark.parametrize(
    ("name", "dtype"), [("weeks", pl.String), ("weekly_hours", pl.Float64)]
)
def test_only_weeks_may_be_decimal(name, dtype):
    variable = getattr(CONFIG.labor, name).spouse[2017]
    family = families(2017).cast({variable: dtype})

    with pytest.raises(PsidCheckError) as error:
        build_wave(2017, bronze(2017, {"relation_code": 10}), family, CONFIG, OPTIONS)

    assert (error.value.check, error.value.variable) == ("column_type", variable)


# D-169: the lists and codes are those of the codebooks.
def status(row: dict) -> tuple:
    names = ("employment_status", "_prov_employment_status_missing", "nilf")
    return tuple(row[name] for name in names)


@pytest.mark.parametrize(
    ("year", "code", "expected"),
    [
        (1975, 1, (1, False, False)),
        (1975, 2, (2, False, False)),
        (1975, 3, (3, False, True)),
        (1975, 4, (4, False, True)),
        (1975, 5, (5, False, True)),
        (1975, 6, (6, False, True)),
        (1975, 7, (None, True, None)),
        (1975, 0, (None, False, None)),
        (1975, 9, (None, True, None)),
        (1975, None, (None, True, None)),
        (1976, 1, (1, False, False)),
        (1976, 2, (1, False, False)),
        (1976, 3, (2, False, False)),
        (1976, 4, (3, False, True)),
        (1976, 5, (3, False, True)),
        (1976, 6, (4, False, True)),
        (1976, 7, (5, False, True)),
        (1976, 8, (6, False, True)),
        (1976, 0, (None, False, None)),
        (1976, 9, (None, True, None)),
        (1976, 10, (None, True, None)),
    ],
)
def test_the_status_of_each_list(year, code, expected):
    row = labor_row(year, employment_code=code)

    assert row["employment_code"] == code
    assert status(row) == expected


@pytest.mark.parametrize(
    ("year", "code"),
    [(1979, 7), (1980, 3)],  # the family file says 7, the individual one 3
)
def test_the_source_of_the_status_changes_in_1980(year, code):
    head = {"relation_code": 1, "employment_code": 3}
    family = {"reference_person_employment_code": 7} if year < 1980 else {}
    row = build(year, head, options=OPTIONS, **family).to_dicts()[0]

    assert row["employment_code"] == code


@pytest.mark.parametrize(
    ("year", "expected"),
    [
        (1975, (None, None, False)),
        (1976, (3, 2, False)),
        (1977, (None, None, False)),
        (1978, (None, None, False)),
        (1979, (3, 2, False)),
    ],
)
def test_spouses_have_a_family_status_in_1976_and_1979(year, expected):
    row = labor_row(year, "spouse", employment_code=3)

    assert (
        row["employment_code"],
        row["employment_status"],
        row["_prov_employment_status_missing"],
    ) == expected


def test_everyone_in_the_family_unit_has_a_status_from_1980():
    rows = build(
        2017,
        {"relation_code": 30, "employment_code": 0},
        {"relation_code": 30, "employment_code": 7, "ER30002": 2},
        {"relation_code": 88, "employment_code": 1, "ER30002": 3},
        {
            "relation_code": 10,
            "employment_code": 1,
            "ER30002": 4,
            "sequence_number": 71,
        },
        options=OPTIONS,
    )

    assert rows["employment_code"].to_list() == [0, 7, 1, None]
    assert rows["employment_status"].to_list() == [None, 5, 1, None]
    assert rows["nilf"].to_list() == [None, True, False, None]
    assert rows["_prov_employment_status_missing"].to_list() == [False] * 4
    # A spouse without a record, a child and a mover-out have no class of worker.
    assert rows["self_employment"].to_list() == [None] * 4
    assert rows["_prov_self_employment_missing"].to_list() == [False] * 4
    assert rows.schema["employment_code"] == pl.Int64
    assert rows.schema["employment_status"] == pl.Int8
    assert rows.schema["self_employment"] == pl.Int8


@pytest.mark.parametrize("relation", [3, 2])
def test_others_and_spouses_in_1975_have_no_family_status(relation):
    row = build(1975, {"relation_code": relation}).to_dicts()[0]

    assert status(row) == (None, False, None)
    assert row["employment_code"] is None


def class_of_worker(row: dict) -> tuple:
    return row["self_employment"], row["_prov_self_employment_missing"]


# D-170. Code 4 in 1997 is the wild code of ER10086.
@pytest.mark.parametrize(
    ("year", "code", "expected"),
    [
        (1975, 1, (1, False)),
        (1975, 2, (2, False)),
        (1975, 3, (3, False)),
        (1975, 0, (None, False)),
        (1975, 8, (None, True)),
        (1975, 9, (None, True)),
        (1975, None, (None, True)),
        (2001, 8, (None, True)),
        (1997, 4, (None, True)),
    ],
)
def test_self_employment_codes(year, code, expected):
    assert class_of_worker(labor_row(year, self_employment=code)) == expected


@pytest.mark.parametrize(
    ("year", "expected"),
    [
        (1975, (None, False)),
        (1976, (3, False)),
        (1977, (None, False)),
        (1978, (None, False)),
        (1979, (3, False)),
        (1980, (3, False)),
    ],
)
def test_spouses_have_a_class_of_worker_in_1976_and_from_1979(year, expected):
    assert class_of_worker(labor_row(year, "spouse", self_employment=3)) == expected


@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize(
    ("year", "job", "code", "expected"),
    [
        (2001, 2, 1, (1, False)),  # no indicator yet
        (2003, 1, 1, (1, False)),
        (2003, 0, 1, (None, False)),
        (2003, 2, 1, (None, False)),
        (2003, 3, 1, (None, False)),
        (2003, 2, 8, (None, False)),
        (2003, 1, 8, (None, True)),
        (2003, 1, 0, (None, False)),
        (2003, 4, 1, (None, True)),
        (2003, None, 1, (None, True)),
    ],
)
def test_from_2003_only_a_current_main_job_counts(role, year, job, code, expected):
    # The panel reads no indicator before 2003.
    codes = {"current_main_job": job} if year >= 2003 else {}
    row = labor_row(year, role, self_employment=code, **codes)

    assert class_of_worker(row) == expected


@pytest.mark.parametrize(
    ("year", "relation", "codes", "variables"),
    [
        (1975, 2, {"reference_person_employment_code": 7}, ["V3967"]),
        (1975, 2, {"reference_person_employment_code": 0}, []),
        (1975, 2, {"reference_person_employment_code": 9}, []),
        (1975, 2, {"reference_person_employment_code": None}, ["V3967"]),
        (1975, 2, {"spouse_employment_code": 7}, []),
        (1976, 2, {"reference_person_employment_code": 8}, []),
        (1976, 2, {"spouse_employment_code": 10}, ["V4841"]),
        (1975, 2, {"reference_person_self_employment": 4}, ["V3970"]),
        (1975, 2, {"reference_person_self_employment": 8}, []),
        (1997, 20, {"reference_person_self_employment": 4}, []),
        (1997, 20, {"spouse_self_employment": 4}, ["ER10568"]),
        (1996, 20, {"reference_person_self_employment": 4}, ["ER7169"]),
        (2003, 20, {"reference_person_current_main_job": 4}, ["ER21128"]),
        (2003, 20, {"spouse_current_main_job": None}, ["ER21378"]),
        (2003, 88, {"spouse_current_main_job": 4}, []),
    ],
)
def test_an_undocumented_or_empty_interview_code_is_named(
    year, relation, codes, variables
):
    assert warned(year, relation, **codes) == variables


@pytest.mark.parametrize(
    ("person", "variables"),
    [
        ({"employment_code": 10}, ["ER30323"]),
        ({"employment_code": None}, ["ER30323"]),
        ({"employment_code": 0}, []),
        ({"employment_code": 9}, []),
        ({"employment_code": 99, "sequence_number": 71}, []),
    ],
)
def test_an_undocumented_status_of_the_individual_file_is_named(person, variables):
    child = {"relation_code": 3, "ER30002": 2, "sequence_number": 2} | person
    family = families(1980)
    people = bronze(1980, {"relation_code": 1}, child)

    rows = build_wave(1980, people, family, CONFIG, OPTIONS)

    assert unknown_labor_codes(rows, family, 1980, CONFIG) == variables


# Total, weeks, weekly hours, overtime, extra jobs: 40 x 40 + 150 + 50 = 1800.
MATCHED = (1800, 40, 40, 150, 50)
PARTS = ("annual_hours", "weeks", "weekly_hours", "overtime", "extra_hours")


def unmatched(
    year, head, spouse=None, relation=20, config=CONFIG, share=0.95
) -> list[str]:
    """One couple per family; `head` and `spouse` hold a tuple of `PARTS` for each."""
    spouse = spouse or [MATCHED] * len(head)
    numbers = range(1, len(head) + 1)
    people = [
        {"family_id": number, "ER30002": 2 * number + i, "relation_code": code}
        | {"sequence_number": i + 1}
        for number in numbers
        for i, code in enumerate((10, relation))
    ]
    codes = {
        f"{role}_{name}": [values[i] for values in by_family]
        for role, by_family in (("reference_person", head), ("spouse", spouse))
        for i, name in enumerate(PARTS)
    }
    family = families(year, *numbers, **codes)
    rows = build_wave(year, bronze(year, *people), family, CONFIG, OPTIONS)
    return unmatched_hours_totals(rows, family, year, config, share)


def totals(year, *roles) -> list[str]:
    hours = CONFIG.labor.annual_hours
    return [getattr(hours, role)[year] for role in roles]


BOTH = ("reference_person", "spouse")


@pytest.mark.parametrize(
    ("year", "person", "warned"),
    [
        (1994, MATCHED, False),
        (2001, MATCHED, False),
        # Without overtime 1650, without the extra jobs 1750.
        (1999, (1800, 40, 40, 0, 50), True),
        (1999, (1800, 40, 40, 150, 0), True),
        # From 2003 no extra jobs: 1600 + 150 = 1750.
        (2003, (1750, 40, 40, 150, 50), False),
        (2003, (1800, 40, 40, 150, 50), True),
        (2023, (1750, 40, 40, 150, 50), False),
    ],
)
def test_the_parts_of_the_total_by_wave(year, person, warned):
    # The spouse matches to 2001; from 2003 by the same tuple as the head.
    spouse = [MATCHED if year <= 2001 else (1750, 40, 40, 150, 50)]
    expected = totals(year, "reference_person") if warned else []

    assert unmatched(year, [person], spouse) == expected


def test_no_wave_before_1994_is_checked():
    bad = [(1800, 1, 1, 0, 0)]

    assert unmatched(1993, bad, bad) == []


# 0.5 x 40 + 0.05 x 40 + 1 = 23 around 40 x 40 = 1600.
@pytest.mark.parametrize(
    ("total", "warned"), [(1623, False), (1577, False), (1624, True), (1576, True)]
)
def test_the_tolerance(total, warned):
    person = [(total, 40, 40, 0, 0)]

    assert unmatched(1999, person, person) == (totals(1999, *BOTH) if warned else [])


# Whole weeks in 2019: 0.5 x 40 + 0.5 x 40 + 1 = 41; with a decimal, in 2017, 23.
@pytest.mark.parametrize(
    ("year", "total", "warned"),
    [
        (2019, 1641, False),
        (2019, 1559, False),
        (2019, 1642, True),
        (2019, 1558, True),
        (2017, 1641, True),
        (2017, 1559, True),
    ],
)
def test_the_tolerance_of_whole_weeks(year, total, warned):
    person = [(total, 40, 40, 0, 0)]

    assert unmatched(year, person, person) == (totals(year, *BOTH) if warned else [])


@pytest.mark.parametrize(("bad", "warned"), [(5, False), (6, True)])
def test_95_percent_of_a_role_must_match(bad, warned):
    head = [(1000, 40, 40, 0, 0)] * bad + [MATCHED] * (100 - bad)

    expected = totals(1999, "reference_person") if warned else []

    assert unmatched(1999, head) == expected


# 93 of 100 match.
@pytest.mark.parametrize(
    ("share", "warned"), [(0.92, False), (0.93, False), (0.94, True), (1, True)]
)
def test_the_option_moves_the_border(share, warned):
    head = [(1000, 40, 40, 0, 0)] * 7 + [MATCHED] * 93
    expected = totals(1999, "reference_person") if warned else []

    assert unmatched(1999, head, share=share) == expected


def test_a_share_of_0_never_warns():
    bad = [(1000, 40, 40, 0, 0)]

    assert unmatched(1999, bad, bad, share=0) == []


def test_a_swapped_variable_warns():
    overtime = CONFIG.labor.overtime
    swapped = overtime.model_copy(
        update={
            "reference_person": overtime.spouse,
            "spouse": overtime.reference_person,
        }
    )
    labor = CONFIG.labor.model_copy(update={"overtime": swapped})
    config = CONFIG.model_copy(update={"labor": labor})
    # 30 x 20 + 200 = 800.
    head, spouse = [MATCHED], [(800, 30, 20, 200, 0)]

    assert unmatched(1999, head, spouse) == []
    assert unmatched(1999, head, spouse, config=config) == totals(1999, *BOTH)


@pytest.mark.parametrize(
    ("year", "person"),
    [
        (1994, (1800, 99.9, 40, 0, 0)),
        (1994, (1800, 40, 999, 0, 0)),
        (1994, (1800, 40, 40, 9999, 0)),
        (1995, (1800, 40, 40, 0, 9999)),
        (1999, (1800, 40, None, 0, 0)),
        # Totals outside 1 to 5,839; a wave without other persons passes.
        (1999, (0, 40, 40, 0, 0)),
        (1999, (5840, 40, 40, 0, 0)),
    ],
)
def test_a_person_with_a_missing_part_is_left_out(year, person):
    assert unmatched(year, [person], [person]) == []


@pytest.mark.parametrize("total", [1, 5839])
def test_the_ends_of_the_checked_totals(total):
    # 1 x 100 = 100, far from both.
    head = [(total, 1, 100, 0, 0)]

    assert unmatched(1999, head) == totals(1999, "reference_person")


# The codebooks' wild codes of the parts; each would not match if counted.
@pytest.mark.parametrize(
    ("year", "role", "overtime", "extra"),
    [
        (1994, "reference_person", 0, 3120),
        (1994, "spouse", 5200, 0),
        (1996, "reference_person", 0, 3744),
        (1999, "reference_person", 0, 3380),
        (2001, "reference_person", 0, 3880),
        (2007, "reference_person", 1339, 0),
        (2007, "reference_person", 1428, 0),
        (2009, "reference_person", 1560, 0),
    ],
)
def test_a_person_with_a_wild_part_is_left_out(year, role, overtime, extra):
    wild = [(1600, 40, 40, overtime, extra)]
    good = [(1600, 40, 40, 0, 0)]
    head, spouse = (wild, good) if role == "reference_person" else (good, wild)

    assert unmatched(year, head, spouse) == []


def test_a_spouse_without_a_record_of_their_own_is_not_checked():
    bad = [(1000, 40, 40, 0, 0)]

    assert unmatched(1999, [MATCHED], bad, relation=88) == []
    assert unmatched(1999, [MATCHED], bad) == totals(1999, "spouse")


def unowned(year: int, code: int, *people: dict, max_hours: int = 8760) -> list[str]:
    """The warning of a family whose spouse variable holds `code`."""
    head = {"relation_code": 1 if year < 1983 else 10}
    family = families(year, **{SPOUSE_HOURS: code})
    rows = build_wave(year, bronze(year, head, *people), family, CONFIG, OPTIONS)
    return hours_without_spouse(rows, family, year, CONFIG, max_hours)


@pytest.mark.parametrize(
    ("year", "code", "max_hours", "warned"),
    [
        (1975, 0, 8760, False),
        (1975, 1, 8760, True),
        (1975, 8760, 8760, True),
        (1975, 8761, 8760, False),
        (1975, 9999, 8760, False),
        (1975, 5840, 5840, True),
        (1975, 5841, 5840, False),
        (1994, 6730, 8760, False),  # wild for spouses in 1994
        (1995, 6730, 8760, True),
        (1996, 7800, 8760, True),  # wild for reference persons only
    ],
)
def test_the_borders_of_hours_without_a_spouse(year, code, max_hours, warned):
    variable = CONFIG.labor.annual_hours.spouse[year]

    assert unowned(year, code, max_hours=max_hours) == [variable] * warned


@pytest.mark.parametrize(
    ("year", "relation", "sequence", "warned"),
    [
        (1975, 2, 2, False),
        (1975, 9, 2, True),  # a spouse without a record
        (2017, 20, 2, False),
        (2017, 22, 2, False),
        (2017, 88, 2, True),
        (2017, 92, 2, True),
        (2017, 20, 71, True),  # moved out of the family unit
    ],
)
def test_only_a_spouse_with_a_record_owns_the_hours(year, relation, sequence, warned):
    spouse = {"relation_code": relation, "ER30002": 2, "sequence_number": sequence}
    variable = CONFIG.labor.annual_hours.spouse[year]

    assert unowned(year, 1000, spouse) == [variable] * warned


def test_a_spouse_of_another_family_does_not_own_the_hours():
    family = families(1999, 500, 600, **{SPOUSE_HOURS: [0, 1000]})
    people = bronze(
        1999,
        {"relation_code": 10},
        {"relation_code": 20, "ER30002": 2, "sequence_number": 2},
        {"relation_code": 10, "ER30002": 3, "family_id": 600},
    )
    rows = build_wave(1999, people, family, CONFIG, OPTIONS)

    warned = hours_without_spouse(rows, family, 1999, CONFIG, 8760)

    assert warned == [CONFIG.labor.annual_hours.spouse[1999]]


# D-175: checkpoint G49 of 1994-1996, 1 = wife in the family unit, 5 = all others.
def checked(year: int, checkpoint: int, relation: int = 20, **codes) -> dict:
    """The row of a spouse or, with `relation` 10, the reference person."""
    role = "reference_person" if relation == 10 else "spouse"
    named = {f"{role}_{name}": code for name, code in codes.items()}
    named["spouse_in_fu_checkpoint"] = checkpoint
    person = {"relation_code": relation}
    return build(year, person, options=OPTIONS, **named).to_dicts()[0]


NO_WORK = {"annual_hours": 0, "weeks": 0, "weekly_hours": 0}


@pytest.mark.parametrize("year", [1994, 1995, 1996])
def test_a_spouse_not_marked_in_the_family_unit_has_no_zeros(year):
    row = checked(year, 5, **NO_WORK)

    for name in ("annual_hours", "weeks_worked", "usual_hours"):
        assert row[name] is None, name
        assert row[f"_prov_{name}_missing"] is True, name
    assert row["_prov_annual_hours"] is None
    assert row["full_time_year"] is None
    assert row["full_year"] is None


@pytest.mark.parametrize(
    ("year", "checkpoint"),
    # 0 is the wild code of ER8593.
    [(1994, 1), (1995, 1), (1996, 1), (1996, 0)],
)
def test_another_checkpoint_code_keeps_the_zeros(year, checkpoint):
    row = checked(year, checkpoint, **NO_WORK)

    assert (row["annual_hours"], row["weeks_worked"]) == (0, 0)
    assert row["_prov_annual_hours"] is not None
    assert row["full_time_year"] is False
    assert row["full_year"] is False
    for name in ("annual_hours", "weeks_worked", "usual_hours"):
        assert row[f"_prov_{name}_missing"] is False, name


@pytest.mark.parametrize("checkpoint", [1, 5])
def test_values_above_zero_do_not_depend_on_the_checkpoint(checkpoint):
    row = checked(1995, checkpoint, annual_hours=1, weeks=1, weekly_hours=1)

    assert (row["annual_hours"], row["weeks_worked"], row["usual_hours"]) == (1, 1, 1)
    assert row["_prov_annual_hours"] is not None
    for name in ("annual_hours", "weeks_worked", "usual_hours"):
        assert row[f"_prov_{name}_missing"] is False, name


def test_the_reference_person_keeps_the_zeros():
    row = checked(1995, 5, relation=10, **NO_WORK)

    assert (row["annual_hours"], row["weeks_worked"]) == (0, 0)
    assert row["_prov_usual_hours_missing"] is False


def test_a_cohabitor_of_the_first_year_has_no_source_at_checkpoint_5():
    row = checked(1995, 5, relation=88, **NO_WORK)

    assert (row["annual_hours"], row["weeks_worked"]) == (None, None)
    for name in ("annual_hours", "weeks_worked", "usual_hours"):
        assert row[f"_prov_{name}_missing"] is False, name


def test_the_checkpoint_of_1997_is_not_read():
    # The wave lists none, so a code given for it does not reach the rows.
    row = checked(1997, 5, **NO_WORK)

    assert (row["annual_hours"], row["weeks_worked"]) == (0, 0)


def test_the_checkpoint_is_joined_from_bronze_and_does_not_reach_silver():
    rows = build(
        1996,
        {"relation_code": 10},
        {"relation_code": 20, "ER30002": 2, "sequence_number": 2},
        options=OPTIONS,
        **{HOURS: 0, SPOUSE_HOURS: 0, "spouse_in_fu_checkpoint": 5},
    )

    assert rows["annual_hours"].to_list() == [0, None]
    assert "spouse_in_fu_checkpoint" not in rows.columns
    assert "ER8593" not in rows.columns
