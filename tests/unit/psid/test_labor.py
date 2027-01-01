"""Annual hours (D-165): synthetic records, variables from the real panel.yaml."""

import polars as pl
import pytest

from src.cleaning.psid_panel import build_wave
from src.config.psid_options import PsidOptions
from src.config.psid_panel import SURVEY_YEARS
from src.parsers.psid.checks import PsidCheckError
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
