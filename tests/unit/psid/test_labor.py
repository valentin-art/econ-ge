"""Annual hours (D-165, D-166): synthetic records, variables from the real panel.yaml."""

import polars as pl
import pytest

from src.cleaning.psid_labor import unknown_labor_codes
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
