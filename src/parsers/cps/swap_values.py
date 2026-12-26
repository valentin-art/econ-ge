"""Census rank-proximity swap values of topcoded ASEC earnings (D-107)."""

from typing import IO, cast

import pandas as pd

_KEY = ["h_seq", "pppos", "source"]


def read_swap_sas(buffer: IO[bytes]) -> pd.DataFrame:
    """Read one `exswap{year}.sas7bdat`; without an encoding strings come as bytes."""
    table = pd.read_sas(buffer, format="sas7bdat", encoding="latin-1")
    return cast("pd.DataFrame", table)


def _whole_numbers(column: pd.Series) -> pd.Series:
    """Float or string column as Int64, nulls kept.

    Raises:
        ValueError: A value is not a whole number.
    """
    numbers = pd.Series(pd.to_numeric(column, errors="coerce"))
    invalid = column.notna() & (numbers % 1 != 0)
    if invalid.any():
        examples = column.loc[invalid].unique()[:5].tolist()
        raise ValueError(f"{column.name}: not whole numbers: {examples}")
    return numbers.astype("Int64")


def tidy_swap_values(raw: pd.DataFrame, survey_year: int) -> pd.DataFrame:
    """Type and check the swap table of one survey year; every row and source stays.

    Args:
        raw (pd.DataFrame): The table as read from the SAS file.
        survey_year (int): Year of the file name.

    Returns:
        pd.DataFrame: survey_year, h_seq, pppos, source, value.

    Raises:
        ValueError: h_seq, pppos or asecyr is not a whole number, asecyr is not
            `survey_year`, a key is null, or (h_seq, pppos, source) repeats.
    """
    asecyr = _whole_numbers(pd.Series(raw["asecyr"]))
    if not asecyr.eq(survey_year).fillna(False).all():
        raise ValueError(f"exswap{survey_year}: asecyr differs from the file name")

    source = raw["incsrc"].astype("string").str.strip().str.lower()
    tidy = pd.DataFrame(
        {
            "survey_year": asecyr,
            "h_seq": _whole_numbers(pd.Series(raw["h_seq"])),
            "pppos": _whole_numbers(pd.Series(raw["pppos"])),
            "source": source.replace("", pd.NA),
            "value": raw["incval"].astype("Float64"),
        }
    )
    if tidy[_KEY].isna().to_numpy().any():
        raise ValueError(f"exswap{survey_year}: null in {_KEY}")
    if tidy.duplicated(_KEY).any():
        raise ValueError(f"exswap{survey_year}: {_KEY} repeats")
    return tidy
