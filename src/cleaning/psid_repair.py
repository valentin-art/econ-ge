"""Values repaired from the same person's other waves; no row is added (D-146)."""

from collections import Counter
from typing import Literal

import polars as pl

from src.cleaning.psid_demographics import (
    add_children,
    group_of_years,
    is_head,
    is_spouse_with_record,
)
from src.config.psid_options import (
    AgeOptions,
    EducationOptions,
    PsidOptions,
    RaceOptions,
)
from src.config.psid_panel import PsidPanelConfig, RepairRules


def repair_panel(
    panel: pl.DataFrame, config: PsidPanelConfig, options: PsidOptions
) -> pl.DataFrame:
    """All waves together, with the repaired columns and what follows from them."""
    panel = repair_age(panel, config.repair, options.age)
    panel = repair_race(panel, config.repair, options.race)
    education = options.education
    panel = repair_educ(mark_educ_answers(panel), education)
    if education.zero_years == "own_answer":
        panel = set_zero_years(panel, config, education.fill_from_age)
    # Children are counted by the repaired age (D-154).
    return add_children(panel, options.family.children_under_age)


def repair_age(
    panel: pl.DataFrame, rules: RepairRules, options: AgeOptions
) -> pl.DataFrame:
    """`birth_year`, `age` and `_prov_age`, from one birth year per person (D-148)."""
    # `most_frequent`: a tie goes to the latest report.
    latest_only = options.birth_year == "latest"
    order = ["latest"] if latest_only else ["reports", "latest"]
    one_report = (
        panel.filter(pl.col("birth_year_reported").is_not_null())
        .group_by("person_id", "birth_year_reported")
        .agg(reports=pl.len(), latest=pl.col("survey_year").max())
        .sort(order)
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
        .when(difference >= options.corrected_from)
        .then(pl.lit("corrected"))
        .otherwise(pl.lit("reported"))
    )
    return (
        panel.join(one_report, on="person_id", how="left", maintain_order="left")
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

    The first valid record always is one. `educ_school_year` is the school date of the
    answer. Drops `_educ_asked` and `_educ_school_year`.
    """
    value = pl.col("_educ_value")
    previous = value.forward_fill().shift(1).over("person_id", order_by="survey_year")
    asked = pl.col("_educ_asked").fill_null(value != previous)
    answer = pl.when(previous.is_null() | asked).then(value)
    panel = panel.with_columns(educ_answer=answer)
    date = pl.when(pl.col("educ_answer").is_not_null()).then("_educ_school_year")
    return panel.with_columns(educ_school_year=date).drop(
        "_educ_asked", "_educ_school_year"
    )


# Distance, minus frequency, distances and minus values from the last answer back.
_SeriesKey = tuple[float, int, tuple[float, ...], tuple[float, ...]]


def _nearest_series(answers: list[float]) -> list[float]:
    """The non-decreasing series of given values nearest to the answers (D-157)."""
    given = Counter(answers)
    values = sorted(given)
    # Per last value the smallest key of a series.
    best: dict[float, _SeriesKey] = dict.fromkeys(values, (0.0, 0, (), ()))
    for answer in answers:
        lowest = best[values[0]]
        for value in values:
            lowest = min(lowest, best[value])
            distance, frequency, distances, negated = lowest
            step = abs(value - answer)
            best[value] = (
                distance + step,
                frequency - given[value],
                (step, *distances),
                (-value, *negated),
            )
    return [-value for value in reversed(min(best.values())[3])]


def _fitted_answers(
    panel: pl.DataFrame, min_answers: int | Literal["never"]
) -> pl.DataFrame:
    """`_fitted` for the persons with enough answers that fall somewhere."""
    answer = pl.col("educ_answer")
    fall = (answer.diff() < 0).any().over("person_id")
    count = pl.len().over("person_id")
    enough = pl.lit(False) if min_answers == "never" else count >= min_answers
    falling = (
        panel.filter(answer.is_not_null())
        .sort("person_id", "survey_year")
        .filter(enough & fall)
    )
    series = falling.group_by("person_id", maintain_order=True).agg("educ_answer")
    fitted = [
        z
        for answers in series["educ_answer"].to_list()
        for z in _nearest_series(answers)
    ]
    return falling.select(
        "person_id", "survey_year", _fitted=pl.Series(fitted, dtype=pl.Float64)
    )


def repair_educ(panel: pl.DataFrame, options: EducationOptions) -> pl.DataFrame:
    """`educ_years`, `educ_group` and `_prov_educ_years` from the answers (D-150, D-157).

    Needs the repaired `age`. Drops `_educ_value`.
    """
    fitted = _fitted_answers(panel, options.min_answers)
    keys = ["person_id", "survey_year"]
    panel = panel.join(fitted, on=keys, how="left", maintain_order="left")
    own = pl.coalesce("_fitted", "educ_answer")
    is_answer = own.is_not_null()
    age, year = pl.col("age"), pl.col("survey_year")

    def on_answers(value: pl.Expr) -> pl.Expr:
        return pl.when(is_answer).then(value)

    def of_previous(value: pl.Expr) -> pl.Expr:
        return (
            on_answers(value).forward_fill().over("person_id", order_by="survey_year")
        )

    def of_next(value: pl.Expr) -> pl.Expr:
        return (
            on_answers(value).backward_fill().over("person_id", order_by="survey_year")
        )

    # 0 and false, not null, so that the fill does not pass over an answer. The date
    # of a changed answer is not used.
    date = pl.when(own == pl.col("educ_answer")).then("educ_school_year").fill_null(0)
    young = (age < options.grow_before_age).fill_null(False)
    panel = panel.with_columns(
        _own=own,
        _previous=of_previous(own),
        _previous_year=of_previous(year),
        _young=of_previous(young),
        _next=of_next(own),
        _next_year=of_next(year),
        _date=of_next(date),
    )
    previous, following = pl.col("_previous"), pl.col("_next")
    school_year, previous_year = pl.col("_date"), pl.col("_previous_year")
    rise = following > previous
    dated = rise & (school_year > previous_year) & (school_year <= pl.col("_next_year"))
    old_enough = (age >= options.fill_from_age).fill_null(False)
    years = (
        pl.when(pl.col("_own").is_not_null())
        .then("_own")
        .when(previous.is_null())
        .then(pl.when(old_enough).then(following))
        .when(following.is_null())
        .then(pl.when(pl.col("_educ_value").is_not_null() | old_enough).then(previous))
        .when(dated & (year >= school_year))
        .then(following)
        .when(dated)
        .then(pl.max_horizontal(previous, following - (school_year - year)))
        .when(rise & pl.col("_young"))
        .then(pl.min_horizontal(following, previous + (year - previous_year)))
        .otherwise(previous)
    )
    prov = (
        pl.when(pl.col("educ_years").is_null())
        .then(None)
        .when(pl.col("educ_years_reported").is_null())
        .then(pl.lit("filled"))
        .when(pl.col("educ_years") != pl.col("educ_years_reported"))
        .then(pl.lit("corrected"))
        .otherwise(pl.lit("reported"))
    )
    return (
        panel.with_columns(educ_years=years.cast(pl.Float64))
        .with_columns(
            educ_group=group_of_years(pl.col("educ_years")), _prov_educ_years=prov
        )
        .drop(
            "_educ_value",
            "_fitted",
            "_own",
            "_previous",
            "_previous_year",
            "_young",
            "_next",
            "_next_year",
            "_date",
        )
    )


def set_zero_years(
    panel: pl.DataFrame, config: PsidPanelConfig, fill_from_age: int
) -> pl.DataFrame:
    """0 years for a person who has no answer and gave the code 0 (D-149, D-158).

    Needs `repair_educ`; `_prov_educ_years` is `filled` in these rows.
    """
    year = pl.col("survey_year")
    spouse = pl.any_horizontal(
        year.is_between(band.first, band.last)
        & is_spouse_with_record(band.spouse_record)
        for band in config.roles
    )
    head = is_head()
    # In 1968 the code also means still in school.
    given = ((pl.col("educ_code") == 0) & (year > 1968) & (head | spouse)).fill_null(
        False
    )
    no_answer = pl.col("educ_answer").is_null().all().over("person_id")
    zero = (
        no_answer
        & given.any().over("person_id")
        & (given | (pl.col("age") >= fill_from_age))
    )
    return panel.with_columns(
        educ_years=pl.when(zero).then(0.0).otherwise("educ_years"),
        _prov_educ_years=pl.when(zero)
        .then(pl.lit("filled"))
        .otherwise("_prov_educ_years"),
    ).with_columns(educ_group=group_of_years(pl.col("educ_years")))


def repair_race(
    panel: pl.DataFrame, rules: RepairRules, options: RaceOptions
) -> pl.DataFrame:
    """`race3` and `_prov_race3`, one race per person from their own records (D-151).

    Drops `_latino_answer`.
    """
    copy = pl.col("survey_year").is_between(*rules.race_copy_years)
    # Lowest first: an answer before a copy, then not Latino before Latino (D-155).
    level = 2 * copy.cast(pl.Int8)
    if options.latino_answer == "only_without_another":
        level += pl.col("_latino_answer").cast(pl.Int8)
    # `most_frequent`: a tie goes to the latest record.
    latest_only = options.own_answer == "latest"
    order = ["latest"] if latest_only else ["records", "latest"]
    one_race = (
        panel.filter(pl.col("race3_reported").is_not_null())
        .with_columns(level=level)
        .filter(pl.col("level") == pl.col("level").min().over("person_id"))
        .group_by("person_id", "race3_reported")
        .agg(records=pl.len(), latest=pl.col("survey_year").max())
        .sort(order)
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
