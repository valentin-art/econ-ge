"""Task measures of `occ1990dd` occupations (D-114, D-125)."""

from collections import Counter

import polars as pl

from src.transforms.occupations.report import occupation_cells

SCORES = ["task_abstract", "task_routine", "task_manual"]


def check_scores(scores: pl.DataFrame, valid_codes: set[int]) -> pl.DataFrame:
    """One row per valid code, no null score.

    Raises:
        ValueError: a code is missing, extra or repeated, or a score is null.
    """
    codes = scores["occ1990dd"].to_list()
    problems = {
        "missing": valid_codes - set(codes),
        "extra": set(codes) - valid_codes,
        "repeated": {code for code, n in Counter(codes).items() if n > 1},
        "null score": set(
            scores.filter(pl.any_horizontal(pl.col(SCORES).is_null()))["occ1990dd"]
        ),
    }
    found = {name: values for name, values in problems.items() if values}
    if found:
        raise ValueError(f"task scores by occ1990dd: {found}")
    return scores.select(
        pl.col("occ1990dd").cast(pl.Int16), pl.col(SCORES).cast(pl.Float64)
    ).sort("occ1990dd")


def employment_by_code(silver: pl.LazyFrame) -> pl.DataFrame:
    """Weighted employed of one silver year by `occ1990dd`."""
    return (
        occupation_cells(silver)
        .filter((pl.col("variable") == "OCC") & pl.col("occ1990dd").is_not_null())
        .group_by(pl.col("occ1990dd").cast(pl.Int16))
        .agg(pl.col("weight").sum())
        .collect()
    )


def employment_floor(
    scores: pl.DataFrame, employment: pl.DataFrame, column: str, percentile: float
) -> float:
    """Smallest score at which the cumulative employment share reaches `percentile`."""
    return (
        scores.join(employment, on="occ1990dd")
        .sort(column)
        .filter(pl.col("weight").cum_sum() / pl.col("weight").sum() >= percentile)
        .item(0, column)
    )


def routineness(
    scores: pl.DataFrame, abstract_floor: float, manual_floor: float
) -> pl.DataFrame:
    """RTI = ln R - ln M - ln A, with M and A raised to their floors.

    The `task_*` columns keep the published scores.

    Raises:
        ValueError: a floor or a routine score is not positive.
    """
    lowest_routine = scores.select(pl.col("task_routine").min()).item()
    if min(abstract_floor, manual_floor, lowest_routine) <= 0:
        raise ValueError(
            "no logarithm of a score <= 0: "
            f"abstract floor {abstract_floor}, manual floor {manual_floor}, "
            f"lowest routine score {lowest_routine}"
        )
    return scores.with_columns(
        (pl.col("task_abstract") < abstract_floor).alias("floored_abstract"),
        (pl.col("task_manual") < manual_floor).alias("floored_manual"),
        (
            pl.col("task_routine").log()
            - pl.col("task_manual").clip(lower_bound=manual_floor).log()
            - pl.col("task_abstract").clip(lower_bound=abstract_floor).log()
        ).alias("rti"),
    )
