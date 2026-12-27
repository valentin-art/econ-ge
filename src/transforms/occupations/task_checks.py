"""Each occupation measure in silver against the same measure from another source."""

import polars as pl

COMPOSITES = ["r_cog", "r_man", "nr_cog_anal", "nr_cog_pers", "nr_man_phys"]
# (silver column, check column); the distance is compared over pairs of codes.
CODE_CHECKS = [
    ("rti", "rti_onet"),
    ("task_routine", "r_cog"),
    ("task_routine", "r_man"),
    ("task_abstract", "nr_cog_anal"),
    ("task_abstract", "nr_cog_pers"),
    ("task_manual", "nr_man_phys"),
]
PAIR_CHECKS = [
    ("task_distance", "dot_distance"),
    ("task_distance", "onet31_distance"),
]


def complete_units(features: pl.DataFrame) -> pl.DataFrame:
    """Long features of the codes that have every element."""
    size = features["element"].n_unique()
    return features.filter(pl.len().over("code") == size)


def _z(values: pl.Expr) -> pl.Expr:
    return (values - values.mean()) / values.std(ddof=0)


def rti_onet(composites: pl.DataFrame) -> pl.DataFrame:
    """Add RTI from the Acemoglu-Autor composites (D-125), z without weights over rows."""
    return composites.with_columns(
        rti_onet=_z(pl.col("r_cog") + pl.col("r_man"))
        - _z(pl.col("nr_cog_anal") + pl.col("nr_cog_pers"))
        - _z(pl.col("nr_man_phys"))
    )


def correlations(codes: pl.DataFrame, pairs: pl.DataFrame) -> pl.DataFrame:
    """Pearson correlation of each check over the rows that have both values.

    Args:
        codes: one row per `occ1990dd`, the columns of `CODE_CHECKS`.
        pairs: all ordered pairs of `occ1990dd`, the columns of `PAIR_CHECKS`.
    """
    once = pairs.filter(pl.col("occ1990dd_from") < pl.col("occ1990dd_to"))
    rows = []
    for frame, checks in [(codes, CODE_CHECKS), (once, PAIR_CHECKS)]:
        for left, right in checks:
            both = frame.select(left, right).drop_nulls()
            rows.append(
                {
                    "measure": left,
                    "left": left,
                    "right": right,
                    "n": both.height,
                    "correlation": both.select(pl.corr(left, right)).item(),
                }
            )
    return pl.DataFrame(
        rows,
        schema={
            "measure": pl.String,
            "left": pl.String,
            "right": pl.String,
            "n": pl.Int64,
            "correlation": pl.Float64,
        },
    )
