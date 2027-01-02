"""Reports on the PSID silver panel; no value of them is printed (D-134)."""

import polars as pl

# Right-closed: each edge is the last age of its band.
_AGE_EDGES = (15, 24, 34, 44, 54, 64)
_AGE_BANDS = ("0-15", "16-24", "25-34", "35-44", "45-54", "55-64", "65+")
# The reports cover education at these ages only; silver has it at every age.
_EDUC_AGES = (25, 64)
_LABOR_AGES = (25, 64)


def count_demographics(rows: pl.DataFrame) -> pl.DataFrame:
    """Persons and shares by sex, age band and education group, of one wave."""
    persons = _analysed(rows)
    age_band = pl.col("age").cut(_AGE_EDGES, labels=_AGE_BANDS)
    adults = persons.filter(pl.col("age").is_between(*_EDUC_AGES))
    return pl.concat(
        [
            _shares(persons, "sex", pl.col("sex")),
            _shares(persons, "age_band", age_band),
            _shares(adults, "educ_group", pl.col("educ_group")),
        ]
    )


def count_repairs(rows: pl.DataFrame) -> pl.DataFrame:
    """Persons and unweighted shares by repair status of age, race and education, of
    one wave; education at the ages of `demographics.csv`."""
    persons = _analysed(rows)
    adults = persons.filter(pl.col("age").is_between(*_EDUC_AGES))
    return pl.concat(
        [
            _statuses(persons, "age"),
            _statuses(persons, "race3"),
            _statuses(adults, "educ_years"),
        ]
    )


def count_education_zeros(rows: pl.DataFrame) -> pl.DataFrame:
    """Persons with zero years by birth decade and sample, each once; all waves."""
    decade = (pl.col("birth_year") // 10 * 10).cast(pl.String).fill_null("missing")
    return (
        _analysed(rows)
        # Only the rule for the code 0 gives 0 years.
        .filter(pl.col("educ_years") == 0)
        .unique("person_id")
        .group_by(birth_decade=decade, sample="sample")
        .agg(persons=pl.len())
        .sort("birth_decade", "sample")
    )


def count_labor(rows: pl.DataFrame) -> pl.DataFrame:
    """Hours and employment by sex, of one wave; `_long` is weighted by `weight_long`."""
    hours = pl.col("annual_hours")
    measures = {
        "mean_hours": hours,
        "mean_hours_workers": pl.when(hours > 0).then(hours),
        "share_worked": hours > 0,
        "share_employed": pl.col("employment_status") == 1,
    }
    plain = {name: value.mean() for name, value in measures.items()}
    long = {f"{name}_long": _mean_long(value) for name, value in measures.items()}
    return (
        _labor_persons(rows)
        .group_by("survey_year", "income_year", "sex")
        .agg(
            persons=pl.len(),
            # The persons of `share_employed`: spouses of some waves have no status.
            persons_with_status=pl.col("employment_status").count(),
            **plain,
            share_hours_missing=pl.col("_prov_annual_hours_missing").mean(),
            **long,
        )
        .sort("sex", nulls_last=True)
    )


def count_labor_provenance(rows: pl.DataFrame) -> pl.DataFrame:
    """Status of `annual_hours` for the persons of `count_labor`, of one wave."""
    return _statuses(_labor_persons(rows), "annual_hours")


def _labor_persons(rows: pl.DataFrame) -> pl.DataFrame:
    """Reference persons and spouses of the labor reports."""
    paired = pl.col("role").is_in(["reference_person", "spouse"])
    return _analysed(rows).filter(paired & pl.col("age").is_between(*_LABOR_AGES))


def _mean_long(value: pl.Expr) -> pl.Expr:
    """Null without a person who has both the value and a positive weight."""
    weight = pl.col("weight_long")
    held = value.is_not_null() & (weight > 0)
    total = (value.cast(pl.Float64) * weight).filter(held).sum()
    return pl.when(held.any()).then(total / weight.filter(held).sum())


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
