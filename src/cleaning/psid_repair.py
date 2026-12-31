"""Values repaired from the same person's other waves; no row is added (D-146)."""

import polars as pl

from src.cleaning.psid_demographics import add_children
from src.config.psid_panel import PsidPanelConfig, RepairRules


def repair_panel(panel: pl.DataFrame, config: PsidPanelConfig) -> pl.DataFrame:
    """All waves together, with the repaired columns and what follows from them."""
    # Children are counted by the repaired age (D-154).
    return add_children(repair_age(panel, config.repair))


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
    age = pl.when(age.is_between(0, rules.max_age)).then(age).cast(pl.Int64)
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
