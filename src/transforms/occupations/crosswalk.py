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
# Ranges whose missing codes are filled through `OCC90LY` (D-117).
FILLED_STARTS = (2003, 2011)
# No Dorn file: 2018 codes go through `OCC10LY` (D-112).
LINKED_YEARS = (2020, 2025)
NIU_OCC90LY = [0, 999]
NIU_OCC10LY = [0, 9999]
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


def _niu_codes(start_year: int) -> list[int]:
    """NIU of `OCC` and `OCCLY`: 999 through survey year 1975, 0 from 1976."""
    if start_year == 1968:
        return [999]
    if start_year == 1971:
        return [0, 999]
    return [0]


def _codes_without_occupation(start_year: int) -> list[int]:
    """NIU, and the military code from 1983 (D-116)."""
    if start_year < 1983:
        return _niu_codes(start_year)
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


def _seen_with(
    data: pl.DataFrame, start: int, end: int, column: str, niu: list[int]
) -> dict[int, int]:
    """The one `column` value of each `OCCLY` code of the survey years `start`-`end`.

    Raises:
        ValueError: a code has two values.
    """
    pairs = (
        data.filter(
            pl.col("YEAR").is_between(start, end),
            ~pl.col("OCCLY").is_in(_niu_codes(start)),
            pl.col(column).is_not_null(),
            ~pl.col(column).is_in(niu),
        )
        .select("OCCLY", column)
        .unique()
    )
    twice = pairs.filter(pl.col("OCCLY").is_duplicated()).sort("OCCLY", column)
    if twice.height:
        raise ValueError(f"{start}-{end}: codes with two {column}: {twice.rows()}")
    return dict(pairs.iter_rows())


def _observed(data: pl.DataFrame, start: int, end: int) -> set[int]:
    part = data.filter(pl.col("YEAR").is_between(start, end))
    return set(part["OCC"].drop_nulls()) | set(part["OCCLY"].drop_nulls())


def extend_code_table(
    codes: pl.DataFrame, occ1990: pl.DataFrame, data: pl.DataFrame
) -> tuple[pl.DataFrame, dict[tuple[int, int], list[int]]]:
    """Add the rows that rest on bronze pairs, and `ambiguous_routes` (D-117, D-118).

    Args:
        codes: the result of `build_code_table`.
        occ1990: the cleaned Dorn table of 1990 codes, the `OCC90LY` route.
        data: `YEAR`, `OCC`, `OCCLY`, `OCC90LY`, `OCC10LY` of the survey.

    Returns:
        The table, and the codes of the data left without a row, by year range.

    Raises:
        ValueError: a code has two `OCC90LY`, or a 2018 code two `OCC10LY`.
    """
    via_occ90ly = dict(occ1990.select("code", "occ1990dd").iter_rows())
    ranges = {}  # (start, end) -> {code: (occ1990dd, route, rests on a filled row)}
    left_out = {}
    for start, end in DORN_YEARS.values():
        part = codes.filter(pl.col("start_year") == start)
        rows = {
            code: (target, route, False)
            for code, target, route in part.select(
                "code", "occ1990dd", "route"
            ).iter_rows()
        }
        missing = _observed(data, start, end) - rows.keys()
        if start in FILLED_STARTS:
            occ90ly = _seen_with(data, start, end, "OCC90LY", NIU_OCC90LY)
            for code in missing:
                target = via_occ90ly.get(occ90ly.get(code))
                if target is not None:
                    rows[code] = (target, "occ90ly_fill", True)
        ranges[start, end] = rows
        left_out[start, end] = sorted(missing - rows.keys())

    start, end = LINKED_YEARS
    base = ranges[DORN_YEARS[2010]]
    occ10ly = _seen_with(data, start, end, "OCC10LY", NIU_OCC10LY)
    rows = {code: (None, "occ10ly", False) for code in _codes_without_occupation(start)}
    missing = _observed(data, start, end) - rows.keys()
    for code in missing:
        target, _, filled = base.get(occ10ly.get(code), (None, None, False))
        if target is not None:
            rows[code] = (target, "occ10ly", filled)
    ranges[LINKED_YEARS] = rows
    left_out[LINKED_YEARS] = sorted(missing - rows.keys())

    records = []
    for (start, end), rows in ranges.items():
        occ90ly = _seen_with(data, start, end, "OCC90LY", NIU_OCC90LY)
        for code, (target, route, filled) in sorted(rows.items()):
            ambiguous = None
            if target is not None and not filled and code in occ90ly:
                other = via_occ90ly.get(occ90ly[code])
                ambiguous = other is not None and other != target
            records.append((start, end, code, target, route, ambiguous))
    schema = codes.schema | {"ambiguous_routes": pl.Boolean}
    return pl.DataFrame(records, schema=schema, orient="row"), left_out


def add_ambiguity_criteria(
    codes: pl.DataFrame,
    pairs: pl.DataFrame,
    tp59: pl.DataFrame,
    tp59_min_share: float,
) -> pl.DataFrame:
    """Add `census2018`, `tp59`, `any` and `tp59_other_share` (D-118, D-123).

    Args:
        codes: the result of `extend_code_table`.
        pairs: `occ2010`, `occ2018`, one row per pair.
        tp59: Table 1 of Technical Paper 59 as `extract_tp59` writes it.
        tp59_min_share: from this share of other targets a 1970 code is split.
    """
    year = codes.schema["start_year"]

    # 2020-25: a 2018 code whose 2010 origins have different targets. An origin
    # without a target drops out of the join.
    base = codes.filter(
        pl.col("start_year") == DORN_YEARS[2010][0], pl.col("occ1990dd").is_not_null()
    ).select(pl.col("code").alias("occ2010"), "occ1990dd")
    census2018 = (
        pairs.join(base, on="occ2010")
        .group_by(pl.col("occ2018").alias("code"))
        .agg((pl.col("occ1990dd").n_unique() > 1).alias("ambiguous_census2018"))
        .with_columns(pl.lit(LINKED_YEARS[0], dtype=year).alias("start_year"))
    )

    # 1971-82: the share of a 1970 category whose 1980 code leads elsewhere, a
    # 1980 code without a target included.
    main = codes.filter(
        pl.col("start_year") == DORN_YEARS[1970][0], pl.col("occ1990dd").is_not_null()
    ).select("start_year", "code", "occ1990dd")
    via_1980 = codes.filter(pl.col("start_year") == DORN_YEARS[1980][0]).select(
        pl.col("code").alias("occ1980"), pl.col("occ1990dd").alias("via_1980")
    )
    other = pl.col("via_1980").ne_missing(pl.col("occ1990dd"))
    shares = (
        # Rows without `occ1980` are the printed totals.
        tp59.filter(pl.col("sex") == "total", pl.col("occ1980").is_not_null())
        .join(main, left_on="occ1970", right_on="code")
        .join(via_1980, on="occ1980", how="left")
        .group_by("start_year", pl.col("occ1970").alias("code"))
        .agg(
            (pl.col("count").filter(other).sum() / pl.col("count").sum()).alias(
                "tp59_other_share"
            )
        )
    )

    criteria = ["ambiguous_routes", "ambiguous_census2018", "ambiguous_tp59"]
    keys = ["start_year", "code"]
    return (
        codes.join(census2018, on=keys, how="left", maintain_order="left")
        .join(shares, on=keys, how="left", maintain_order="left")
        .with_columns(
            (pl.col("tp59_other_share") >= tp59_min_share).alias("ambiguous_tp59")
        )
        .with_columns(
            pl.when(pl.all_horizontal(pl.col(c).is_null() for c in criteria))
            .then(None)
            .otherwise(pl.any_horizontal(pl.col(c).fill_null(False) for c in criteria))
            .alias("ambiguous_any")
        )
        .select(
            *codes.columns,
            "ambiguous_census2018",
            "ambiguous_tp59",
            "ambiguous_any",
            "tp59_other_share",
        )
    )


def weighted_coverage(
    table: pl.DataFrame, data: pl.DataFrame
) -> dict[tuple[int, int], float]:
    """Share of `worker_weight` whose `OCCLY` has an `occ1990dd`, by year range."""
    shares = {}
    ranges = table.select("start_year", "end_year").unique(maintain_order=True)
    for start, end in ranges.iter_rows():
        mapped = table.filter(
            pl.col("start_year") == start, pl.col("occ1990dd").is_not_null()
        )["code"].to_list()
        part = data.filter(pl.col("YEAR").is_between(start, end))
        total = float(part["worker_weight"].sum())
        if total:
            covered = float(
                part.filter(pl.col("OCCLY").is_in(mapped))["worker_weight"].sum()
            )
            shares[start, end] = covered / total
    return shares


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
