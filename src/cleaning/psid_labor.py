"""PSID labor supply of reference persons and spouses, one wave at a time (D-165).

`_prov_annual_hours_missing` is true where the person has a source variable and it gives
no value; false for a person without a source.
`_prov_annual_hours` is `reported`, `assigned` or `unknown` (D-166), null without hours.
`_prov_weeks_worked_missing` and `_prov_usual_hours_missing` are read as the first one, and
are false in a wave without the variable; 0 usual hours are not missing (D-167).
"""

from collections.abc import Sequence

import polars as pl

from src.cleaning.psid_demographics import is_head, is_spouse_with_record
from src.config.psid_panel import LaborRules, PsidPanelConfig


def add_annual_hours(
    people: pl.DataFrame,
    year: int,
    rules: LaborRules,
    spouse_record: Sequence[int],
    max_hours: int,
) -> pl.DataFrame:
    """`annual_hours` of 0 to `max_hours`; a wild code of the wave is missing."""
    head, spouse = is_head(), is_spouse_with_record(spouse_record)
    wild = rules.wild_codes.get(year, {})

    def hours(role: str) -> pl.Expr:
        code = pl.col(f"{role}_annual_hours")
        # -1: no wild code; it is out of range anyway.
        bad = wild.get(getattr(rules.annual_hours, role)[year], -1)
        return pl.when(code.is_between(0, max_hours) & (code != bad)).then(code)

    assigned = rules.assigned_codes(year)

    def status(role: str) -> pl.Expr:
        # `_accuracy_<i>`: the i-th accuracy variable of the wave, joined by the panel.
        names = getattr(rules.accuracy, role).get(year, ())
        if not names:
            return pl.lit("unknown")
        codes = [pl.col(f"{role}_accuracy_{i}") for i in range(len(names))]
        return (
            pl.when(pl.any_horizontal([c.is_in(assigned) for c in codes]))
            .then(pl.lit("assigned"))
            .when(pl.all_horizontal([c == 0 for c in codes]))
            .then(pl.lit("reported"))
            .otherwise(pl.lit("unknown"))
        )

    value = (
        pl.when(head)
        .then(hours("reference_person"))
        .when(spouse)
        .then(hours("spouse"))
        .cast(pl.Int64)
    )
    how = pl.when(head).then(status("reference_person")).otherwise(status("spouse"))
    return people.with_columns(
        annual_hours=value,
        _prov_annual_hours_missing=value.is_null() & (head | spouse),
        _prov_annual_hours=pl.when(value.is_not_null()).then(how),
    )


def add_weeks_and_usual_hours(
    people: pl.DataFrame,
    year: int,
    rules: LaborRules,
    spouse_record: Sequence[int],
    full_time_hours: int,
) -> pl.DataFrame:
    """Weeks, usual hours and the full-time flags (D-167, D-168); after `annual_hours`."""
    head, spouse = is_head(), is_spouse_with_record(spouse_record)
    # Both roles have the two variables in the same waves.
    asked = year in rules.weeks.reference_person
    source = (head | spouse) & asked

    def code(name: str) -> pl.Expr:
        return (
            pl.when(head)
            .then(pl.col(f"reference_person_{name}"))
            .when(spouse)
            .then(pl.col(f"spouse_{name}"))
            .cast(pl.Float64)
        )

    weeks, hours = code("weeks"), code("weekly_hours")
    weeks_worked = pl.when(weeks.is_between(0, 52)).then(weeks)
    # 0 is no work, and gives no usual hours, as in the CPS.
    usual_hours = pl.when(hours.is_between(1, 112)).then(hours)
    # From 2003 the PSID asks about all jobs, before about the main ones.
    scheme = "psid_all_jobs" if year >= 2003 else "psid_main_jobs"
    rows = people.with_columns(
        weeks_worked=weeks_worked,
        _prov_weeks_worked_missing=source & weeks_worked.is_null(),
        usual_hours=usual_hours,
        _prov_usual_hours_missing=source & usual_hours.is_null() & hours.ne_missing(0),
        hours_scheme=pl.when(source).then(pl.lit(scheme, pl.String)),
    )
    return rows.with_columns(
        full_time_year=pl.col("annual_hours") >= full_time_hours,
        full_year=pl.col("weeks_worked") >= 40,
        full_time=pl.col("usual_hours") >= 35,
    )


def unknown_codes(
    rows: pl.DataFrame,
    family: pl.DataFrame,
    family_number: str,
    holder: pl.Expr,
    variables: Sequence[str],
    allowed: Sequence[int],
) -> list[str]:
    """The `variables` with an empty or not `allowed` code on a `holder`'s record."""
    families = rows.filter(holder)["family_id"]
    records = family.filter(pl.col(family_number).is_in(families.implode()))
    return [
        name
        for name in variables
        if not records[name].is_in(allowed).fill_null(False).all()
    ]


def unknown_labor_codes(
    rows: pl.DataFrame, family: pl.DataFrame, year: int, config: PsidPanelConfig
) -> list[str]:
    """The labor variables of the wave to warn of."""
    record = config.role_band(year).spouse_record
    holders = {"reference_person": is_head(), "spouse": is_spouse_with_record(record)}
    allowed = (0, *config.labor.assigned_codes(year))
    found = []
    for role, by_year in config.labor.accuracy:
        found += unknown_codes(
            rows,
            family,
            config.waves.family_number[year],
            holders[role],
            by_year.get(year, ()),
            allowed,
        )
    return found
