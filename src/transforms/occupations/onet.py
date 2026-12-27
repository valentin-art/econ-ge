"""O*NET features of the Acemoglu-Autor archive, carried to `occ1990dd` (D-124).

Features are long: one row per `code`, `element`, `value`. A link table is `code`,
`target`, `weight`.
"""

import polars as pl


def archive_scores(raw: pl.DataFrame, scale: str) -> pl.DataFrame:
    """One scale of the text files by six-digit SOC, detailed codes weighted equally."""
    return (
        raw.filter(pl.col("Scale ID") == scale)
        .group_by(
            # 11-1011.03 -> 111011
            pl.col("O*NET-SOC Code")
            .str.slice(0, 7)
            .str.replace("-", "")
            .cast(pl.Int64)
            .alias("code"),
            pl.col("Element ID").alias("element"),
        )
        .agg(pl.col("Data Value").mean().alias("value"))
    )


def weighted_feature_mean(values: pl.DataFrame, links: pl.DataFrame) -> pl.DataFrame:
    """Features by `target`, each a weighted mean over the units that have it."""
    return (
        values.drop_nulls("value")
        .join(links, on="code")
        # A feature whose units all weigh zero is missing, not 0/0.
        .filter(pl.col("weight") > 0)
        .group_by(pl.col("target").alias("code"), "element")
        .agg(
            ((pl.col("value") * pl.col("weight")).sum() / pl.col("weight").sum()).alias(
                "value"
            )
        )
    )


def occ2000_links(weights: pl.DataFrame, dorn: pl.DataFrame) -> pl.DataFrame:
    """2000 Census code -> `occ1990dd` by the cleaned Dorn table, weighted by `lswt`.

    Raises:
        ValueError: `weights` repeats a code.
    """
    repeated = weights.filter(pl.col("occ2000").is_duplicated())["occ2000"].unique()
    if len(repeated):
        raise ValueError(f"occ2000 codes weighted twice: {sorted(repeated)}")
    return (
        weights.join(dorn, left_on="occ2000", right_on="code")
        .select(
            pl.col("occ2000").alias("code"),
            pl.col("occ1990dd").alias("target"),
            pl.col("lswt").alias("weight"),
        )
        .drop_nulls("target")
    )
