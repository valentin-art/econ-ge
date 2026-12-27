"""O*NET 31.1 measures, carried to `occ1990dd` through the 2018 Census codes (D-126).

Scores and link tables have the long form of `onet`; the SOC is a string like `11-1011`.
"""

from collections.abc import Collection

import polars as pl

# 2.D.1 has one scale or the other; their 12 categories mean the same.
EDUCATION_ELEMENT = "2.D.1"
EDUCATION_SCALES = ["RL", "RQ"]


def _by_soc(scores: pl.DataFrame, element: str) -> pl.DataFrame:
    """Scores by O*NET-SOC to six-digit SOC, detailed codes weighted equally."""
    return (
        scores.group_by(pl.col("O*NET-SOC Code").str.slice(0, 7).alias("code"))
        .agg(pl.col("value").mean())
        .with_columns(pl.lit(element).alias("element"))
    )


def education_scores(raw: pl.DataFrame) -> pl.DataFrame:
    """Required education by SOC: the mean category weighted by its frequency.

    Raises:
        ValueError: an occupation has both scales, or a category is outside 1-12.
    """
    rows = raw.filter(
        (pl.col("Element ID") == EDUCATION_ELEMENT)
        & pl.col("Scale ID").is_in(EDUCATION_SCALES)
    )
    both = rows.filter(pl.col("Scale ID").n_unique().over("O*NET-SOC Code") > 1)
    if both.height:
        raise ValueError(
            f"occupations with both education scales: "
            f"{sorted(set(both['O*NET-SOC Code']))}"
        )
    outside = rows.filter(~pl.col("Category").is_between(1, 12).fill_null(False))
    if outside.height:
        raise ValueError(
            f"education categories outside 1-12: {outside['Category'].to_list()}"
        )
    means = rows.group_by("O*NET-SOC Code").agg(
        (
            (pl.col("Category") * pl.col("Data Value")).sum()
            / pl.col("Data Value").sum()
        ).alias("value")
    )
    return _by_soc(means, "required_education")


def job_zone_scores(raw: pl.DataFrame) -> pl.DataFrame:
    """Job Zone by SOC.

    Raises:
        ValueError: a zone is outside 1-5.
    """
    outside = raw.filter(~pl.col("Job Zone").is_between(1, 5).fill_null(False))
    if outside.height:
        raise ValueError(f"job zones outside 1-5: {outside['Job Zone'].to_list()}")
    return _by_soc(raw.rename({"Job Zone": "value"}), "job_zone")


def knowledge_scores(raw: pl.DataFrame, scale: str) -> pl.DataFrame:
    """One scale of the Knowledge scores by SOC, detailed codes weighted equally."""
    return (
        raw.filter(pl.col("Scale ID") == scale)
        .group_by(
            pl.col("O*NET-SOC Code").str.slice(0, 7).alias("code"),
            pl.col("Element ID").alias("element"),
        )
        .agg(pl.col("Data Value").mean().alias("value"))
    )


def soc_links(socs: Collection[str], census: pl.DataFrame) -> pl.DataFrame:
    """SOC -> 2018 Census code by the longest SOC prefix of `census`, weights equal.

    Raises:
        ValueError: two 2018 codes have the same longest prefix of an SOC.
    """
    # 15-124X and 11-2030 name groups of SOC codes.
    prefixes = census.select(
        pl.col("soc2018").str.strip_chars_end("0X").alias("prefix"),
        pl.col("occ2018").alias("target"),
    ).unique()
    links = (
        pl.DataFrame({"code": sorted(set(socs))}, schema={"code": pl.String})
        .join(prefixes, how="cross")
        .filter(pl.col("code").str.starts_with(pl.col("prefix")))
        .filter(
            pl.col("prefix").str.len_chars()
            == pl.col("prefix").str.len_chars().max().over("code")
        )
    )
    tied = links.filter(pl.col("code").is_duplicated())["code"]
    if len(tied):
        raise ValueError(f"SOC codes with two 2018 Census codes: {sorted(set(tied))}")
    return links.select("code", "target", pl.lit(1.0).alias("weight"))


def employment_by_occ2018(cells: pl.DataFrame) -> pl.DataFrame:
    """Weighted employed by 2018 Census code, from `occupation_cells` of its years."""
    return (
        cells.filter(pl.col("variable") == "OCC")
        .group_by("code")
        .agg(pl.col("weight").sum())
    )


def employment_links(crosswalk: pl.DataFrame, cells: pl.DataFrame) -> pl.DataFrame:
    """2018 Census code -> `occ1990dd`, weighted by employment by source code.

    Args:
        crosswalk: cps_occ1990dd.csv.
        cells: `occupation_cells` of the 2018-code years.
    """
    return (
        crosswalk.filter(pl.col("start_year") == 2020)
        .join(employment_by_occ2018(cells), on="code")
        .select("code", pl.col("occ1990dd").alias("target"), "weight")
        .drop_nulls("target")
    )
