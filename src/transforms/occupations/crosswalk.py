"""Code and group tables of the occupation mapping to `occ1990dd` (D-112, D-113)."""

from collections.abc import Collection, Mapping

import polars as pl

# Dorn file by census year -> the survey years that use it (D-112, D-117).
DORN_YEARS = {
    1960: (1968, 1970),
    1970: (1971, 1982),
    1980: (1983, 1991),
    1990: (1992, 2002),
    2000: (2003, 2010),
    2010: (2011, 2019),
}
NO_OCCUPATION_TARGETS = [905, 991, 999]
GROUP_BY_RECODE = {11: 1, 12: 1, 13: 1, 21: 2, 22: 2, 23: 3}
GROUP_BY_RECODE |= {31: 3, 32: 4, 33: 4, 34: 4, 40: 5}
# Animal caretakers except on farms are a service (D-119).
GROUP_EXCEPTIONS = {472: 4}


def clean_dorn_table(raw: pl.DataFrame, valid_codes: Collection[int]) -> pl.DataFrame:
    """Dorn's `occ`, `occ1990dd` as integer `code`, `occ1990dd`.

    905, 991 and 999 become null and 874 becomes 873 (D-122).

    Raises:
        ValueError: a target is not in `valid_codes`, or a code is repeated.
    """
    target = pl.col("occ1990dd").cast(pl.Int64)
    table = raw.select(
        pl.col("occ").cast(pl.Int64).alias("code"),
        pl.when(target.is_in(NO_OCCUPATION_TARGETS))
        .then(None)
        .when(target == 874)
        .then(873)
        .otherwise(target)
        .alias("occ1990dd"),
    )
    unknown = sorted(set(table["occ1990dd"].drop_nulls()) - set(valid_codes))
    if unknown:
        raise ValueError(f"targets that are not occ1990dd codes: {unknown}")
    repeated = table.filter(pl.col("code").is_duplicated())["code"].unique()
    if len(repeated):
        raise ValueError(f"codes listed twice: {sorted(repeated)}")
    return table


def _codes_without_occupation(start_year: int) -> list[int]:
    """NIU, and the military code from 1983 (D-116)."""
    if start_year == 1968:
        return [999]
    if start_year < 1983:
        return [0]
    if start_year < 2003:
        return [0, 905]
    return [0, 9840]


def build_code_table(
    dorn: Mapping[int, pl.DataFrame], valid_codes: Collection[int]
) -> pl.DataFrame:
    """`start_year,end_year,code,occ1990dd,route` from the raw Dorn files by census year.

    A null `occ1990dd` marks a known code without an occupation.

    Raises:
        ValueError: see `clean_dorn_table`; also a real target for NIU or military.
    """
    ranges = []
    for census_year, (start_year, end_year) in DORN_YEARS.items():
        table = clean_dorn_table(dorn[census_year], valid_codes)
        if census_year == 2000:
            table = table.with_columns(pl.col("code") * 10)
        no_occupation = _codes_without_occupation(start_year)
        mapped = table.filter(
            pl.col("code").is_in(no_occupation), pl.col("occ1990dd").is_not_null()
        )
        if mapped.height:
            raise ValueError(
                f"{start_year}-{end_year}: codes without an occupation have a target: "
                f"{mapped.select('code', 'occ1990dd').rows()}"
            )
        added = [code for code in no_occupation if code not in table["code"]]
        rows = pl.DataFrame(
            {"code": added, "occ1990dd": [None] * len(added)}, schema=table.schema
        )
        ranges.append(
            pl.concat([table, rows])
            .sort("code")
            .select(
                pl.lit(start_year).alias("start_year"),
                pl.lit(end_year).alias("end_year"),
                "code",
                "occ1990dd",
                pl.lit("dorn").alias("route"),
            )
        )
    return pl.concat(ranges)


def build_group_table(recode: pl.DataFrame) -> pl.DataFrame:
    """`start_year,end_year,occ1990dd,occ_group` from `occ1990dd-recode.csv` (D-119).

    Raises:
        ValueError: a `Recode` without a group.
    """
    unknown = sorted(set(recode["Recode"]) - set(GROUP_BY_RECODE))
    if unknown:
        raise ValueError(f"Recode values without a group: {unknown}")
    return recode.select(
        pl.lit(1968).alias("start_year"),
        pl.lit(2025).alias("end_year"),
        "occ1990dd",
        pl.col("occ1990dd")
        .replace_strict(
            GROUP_EXCEPTIONS,
            default=pl.col("Recode").replace_strict(GROUP_BY_RECODE),
        )
        .alias("occ_group"),
    )
