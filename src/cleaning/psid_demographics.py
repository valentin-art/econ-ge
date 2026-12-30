"""Demographics of one PSID wave, from the source codes under their silver names.

`_prov_<name>_missing` is true where the wave has a source variable and its code gives
no value; false where the wave has no variable.
"""

import polars as pl


def add_age(people: pl.DataFrame, in_wave: bool) -> pl.DataFrame:
    """The reported age, 1-125; the birth-year age (D-148) comes in the repair phase."""
    age = pl.col("age")
    value = pl.when(age.is_between(1, 125)).then(age).cast(pl.Int64)
    return people.with_columns(
        age=value, _prov_age_missing=value.is_null() & pl.lit(in_wave)
    )


def add_sex(people: pl.DataFrame, in_wave: bool) -> pl.DataFrame:
    """Sex, codes 1 and 2."""
    sex = pl.col("sex")
    value = pl.when(sex.is_in([1, 2])).then(sex).cast(pl.Int8)
    return people.with_columns(
        sex=value, _prov_sex_missing=value.is_null() & pl.lit(in_wave)
    )
