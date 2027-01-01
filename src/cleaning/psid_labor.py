"""PSID labor supply of reference persons and spouses, one wave at a time (D-165).

`_prov_annual_hours_missing` is true where the person has a source variable and it gives
no value; false for a person without a source.
"""

from collections.abc import Sequence

import polars as pl

from src.cleaning.psid_demographics import is_head, is_spouse_with_record
from src.config.psid_panel import LaborRules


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

    value = (
        pl.when(head)
        .then(hours("reference_person"))
        .when(spouse)
        .then(hours("spouse"))
        .cast(pl.Int64)
    )
    return people.with_columns(
        annual_hours=value,
        _prov_annual_hours_missing=value.is_null() & (head | spouse),
    )
