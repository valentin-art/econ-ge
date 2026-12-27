"""Successors of the `occ1990dd` codes that the 2018 Census codes merged away (D-127)."""

import polars as pl

from src.transforms.occupations.crosswalk import NIU_OCC10LY
from src.transforms.occupations.report import VARIABLES

SUCCESSOR_YEARS = (1968, 2019)
SILVER_COLUMNS = ["weight", "WKSWORK2", "OCC10LY", "occ1990dd_ly"]


def successor_cells(silver: pl.LazyFrame) -> pl.LazyFrame:
    """Weighted workers of last year by `occ1990dd` (`code`) and `OCC10LY`."""
    workers = VARIABLES["OCCLY"][0]
    occ2010 = pl.col("OCC10LY").cast(pl.Int64)
    return (
        silver.filter(
            workers
            & occ2010.is_not_null()
            & ~occ2010.is_in(NIU_OCC10LY)
            & pl.col("occ1990dd_ly").is_not_null()
        )
        .group_by(
            pl.col("occ1990dd_ly").cast(pl.Int64).alias("code"),
            occ2010.alias("occ2010"),
        )
        .agg(pl.col("weight").sum())
    )


def successors(cells: pl.DataFrame) -> pl.DataFrame:
    """The `OCC10LY` of most workers of each `code` and its `share` of them.

    A tie goes to the smaller `OCC10LY`.
    """
    return (
        cells.group_by("code", "occ2010")
        .agg(pl.col("weight").sum())
        .with_columns(share=pl.col("weight") / pl.col("weight").sum().over("code"))
        .sort(["weight", "occ2010"], descending=[True, False])
        .unique("code", keep="first", maintain_order=True)
        .select("code", pl.col("occ2010").alias("successor"), "share")
    )


def successor_links(
    chosen: pl.DataFrame,
    pairs: pl.DataFrame,
    employment: pl.DataFrame,
    min_share: float,
) -> pl.DataFrame:
    """2018 Census code -> the `occ1990dd` it stands in for, weighted by employment.

    Args:
        chosen: `successors`.
        pairs: `occ2010`, `occ2018`, one row per pair.
        employment: `code` (2018), `weight`.
        min_share: a successor with a smaller share gives no links.
    """
    return (
        chosen.filter(pl.col("share") >= min_share)
        .join(pairs, left_on="successor", right_on="occ2010")
        .join(employment, left_on="occ2018", right_on="code")
        .select(
            pl.col("occ2018").alias("code"), pl.col("code").alias("target"), "weight"
        )
    )


def fill_vectors(own: pl.DataFrame, borrowed: pl.DataFrame, size: int) -> pl.DataFrame:
    """`fill_missing` by whole vector: only codes with all `size` features are kept."""
    complete = pl.len().over("code") == size
    own = own.filter(complete)
    added = borrowed.filter(complete).join(own, on="code", how="anti")
    return pl.concat(
        [
            own.with_columns(filled=pl.lit(False)),
            added.with_columns(filled=pl.lit(True)),
        ]
    )


def fill_missing(own: pl.DataFrame, borrowed: pl.DataFrame) -> pl.DataFrame:
    """`own` plus the `borrowed` values of each (`code`, `element`) that it lacks.

    Both are long features without nulls; `filled` marks the added rows.
    """
    added = borrowed.join(own, on=["code", "element"], how="anti")
    return pl.concat(
        [
            own.with_columns(filled=pl.lit(False)),
            added.with_columns(filled=pl.lit(True)),
        ]
    )
