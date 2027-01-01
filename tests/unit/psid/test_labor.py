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


def limit(max_hours: int) -> PsidOptions:
    options = DEFAULT_OPTIONS | {"labor": {"max_annual_hours": max_hours}}
    return PsidOptions.model_validate(options)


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
    got = couple(1975, code, code, options=limit(max_hours))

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
