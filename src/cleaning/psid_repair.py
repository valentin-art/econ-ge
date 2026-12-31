"""Values repaired from the same person's other waves; no row is added (D-146)."""

import polars as pl

from src.cleaning.psid_demographics import add_children
from src.config.psid_panel import PsidPanelConfig, RepairRules


def repair_panel(panel: pl.DataFrame, config: PsidPanelConfig) -> pl.DataFrame:
    """All waves together, with the repaired columns and what follows from them."""
    panel = repair_race(repair_age(panel, config.repair), config.repair)
    panel = mark_educ_answers(panel)
    # Children are counted by the repaired age (D-154).
    return add_children(panel)


def repair_age(panel: pl.DataFrame, rules: RepairRules) -> pl.DataFrame:
    """`birth_year`, `age` and `_prov_age`, from one birth year per person (D-148)."""
    # The most frequent report; a tie goes to the latest report.
    most_frequent = (
        panel.filter(pl.col("birth_year_reported").is_not_null())
        .group_by("person_id", "birth_year_reported")
        .agg(reports=pl.len(), latest=pl.col("survey_year").max())
        .sort("reports", "latest")
        .group_by("person_id", maintain_order=True)
        .agg(birth_year=pl.col("birth_year_reported").last())
    )
    # Rounded down: before a birthday survey year minus age is one too high (D-154).
    median = (pl.col("survey_year") - pl.col("age_reported")).median().floor()
    age = pl.col("survey_year") - pl.col("birth_year")
    age = pl.when(age.is_between(0, rules.max_age)).then(age)
    difference = (pl.col("age") - pl.col("age_reported")).abs()
    prov = (
        pl.when(pl.col("age").is_null())
        .then(None)
        .when(pl.col("age_reported").is_null())
        .then(pl.lit("filled"))
        .when(difference >= rules.corrected_from)
        .then(pl.lit("corrected"))
        .otherwise(pl.lit("reported"))
    )
    return (
        panel.join(most_frequent, on="person_id", how="left", maintain_order="left")
        .with_columns(
            birth_year=pl.coalesce("birth_year", median.over("person_id")).cast(
                pl.Int64
            )
        )
        .with_columns(age=age)
        .with_columns(_prov_age=prov)
    )


def mark_educ_answers(panel: pl.DataFrame) -> pl.DataFrame:
    """`educ_answer`: the value of a record that is the person's own answer (D-156).

    The first valid record always is one. Drops `_educ_value` and `_educ_asked`.
    """
    value = pl.col("_educ_value")
    previous = value.forward_fill().shift(1).over("person_id", order_by="survey_year")
    asked = pl.col("_educ_asked").fill_null(value != previous)
    answer = pl.when(previous.is_null() | asked).then(value)
    return panel.with_columns(educ_answer=answer).drop("_educ_value", "_educ_asked")


def repair_race(panel: pl.DataFrame, rules: RepairRules) -> pl.DataFrame:
    """`race3` and `_prov_race3`, one race per person from their own records (D-151).

    Drops `_latino_answer`.
    """
    copy = pl.col("survey_year").is_between(*rules.race_copy_years)
    # Lowest first: an answer before a copy, then not Latino before Latino (D-155).
    level = 2 * copy.cast(pl.Int8) + pl.col("_latino_answer").cast(pl.Int8)
    # The most frequent record of the best level; a tie goes to the latest record.
    one_race = (
        panel.filter(pl.col("race3_reported").is_not_null())
        .with_columns(level=level)
        .filter(pl.col("level") == pl.col("level").min().over("person_id"))
        .group_by("person_id", "race3_reported")
        .agg(records=pl.len(), latest=pl.col("survey_year").max())
        .sort("records", "latest")
        .group_by("person_id", maintain_order=True)
        .agg(race3=pl.col("race3_reported").last())
    )
    prov = (
        pl.when(pl.col("race3").is_null())
        .then(None)
        .when(pl.col("race3_reported").is_null())
        .then(pl.lit("filled"))
        .when(pl.col("race3") != pl.col("race3_reported"))
        .then(pl.lit("corrected"))
        .otherwise(pl.lit("reported"))
    )
    return (
        panel.join(one_race, on="person_id", how="left", maintain_order="left")
        .with_columns(_prov_race3=prov)
        .drop("_latino_answer")
    )
