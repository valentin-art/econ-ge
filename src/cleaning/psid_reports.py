"""Reports on the PSID silver panel; no value of them is printed (D-134)."""

import polars as pl

# Right-closed: each edge is the last age of its band.
_AGE_EDGES = (15, 24, 34, 44, 54, 64)
_AGE_BANDS = ("0-15", "16-24", "25-34", "35-44", "45-54", "55-64", "65+")


def count_demographics(rows: pl.DataFrame) -> pl.DataFrame:
    """Persons and shares by sex, age band and education group, of one wave."""
    persons = _analysed(rows)
    age_band = pl.col("age").cut(_AGE_EDGES, labels=_AGE_BANDS)
    adults = persons.filter(pl.col("age").is_between(25, 64))
    return pl.concat(
        [
            _shares(persons, "sex", pl.col("sex")),
            _shares(persons, "age_band", age_band),
            _shares(adults, "educ_group", pl.col("educ_group")),
        ]
    )


def count_repairs(rows: pl.DataFrame) -> pl.DataFrame:
    """Persons and unweighted shares by repair status of age and race, of one wave."""
    persons = _analysed(rows)
    return pl.concat([_statuses(persons, "age"), _statuses(persons, "race3")])


def _analysed(rows: pl.DataFrame) -> pl.DataFrame:
    """Persons in the family unit, in the sample for analysis of their wave."""
    sample = pl.col("sample")
    immigrant = sample.is_in(["immigrant_1997", "immigrant_2017"])
    # The sample the published weights are made for (D-139).
    analysed = sample.is_in(["src", "seo"]) | (
        immigrant & (pl.col("survey_year") >= 1997)
    )
    return rows.filter((pl.col("fu_status") == "in_fu") & analysed)


def _statuses(persons: pl.DataFrame, variable: str) -> pl.DataFrame:
    """One line per status, `missing` (a null one) last; the shares sum to 1."""
    counts = (
        persons.group_by("survey_year", status=pl.col(f"_prov_{variable}"))
        .agg(persons=pl.len())
        .sort("status", nulls_last=True)
    )
    return counts.select(
        "survey_year",
        variable=pl.lit(variable),
        status=pl.col("status").fill_null("missing"),
        persons="persons",
        share=pl.col("persons") / pl.col("persons").sum(),
    )


def _shares(persons: pl.DataFrame, variable: str, value: pl.Expr) -> pl.DataFrame:
    """One line per value, `missing` last; the shares sum to 1."""
    counts = (
        persons.group_by("survey_year", value=value.cast(pl.String))
        .agg(
            persons=pl.len(),
            long=pl.col("weight_long").sum(),
            cross=pl.col("weight_cross").sum(),
        )
        .sort("value", nulls_last=True)
    )

    def share(name: str) -> pl.Expr:
        total = pl.col(name).sum()
        # A weight the wave lacks sums to 0 too; its share stays empty.
        return pl.when(total > 0).then(pl.col(name) / total)

    return counts.select(
        "survey_year",
        variable=pl.lit(variable),
        value=pl.col("value").fill_null("missing"),
        persons="persons",
        share=share("persons"),
        share_long=share("long"),
        share_cross=share("cross"),
    )
