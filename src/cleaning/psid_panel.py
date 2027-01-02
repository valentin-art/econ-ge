"""One row per person and PSID wave from the bronze frames (D-139 to D-143, D-145)."""

from collections.abc import Mapping
from typing import Any

import polars as pl

from src.cleaning.psid_demographics import (
    add_age,
    add_birth_year_report,
    add_educ,
    add_educ_record,
    add_marital_status,
    add_race,
    add_sex,
)
from src.cleaning.psid_labor import (
    add_annual_hours,
    add_employment_status,
    add_self_employment,
    add_weeks_and_usual_hours,
)
from src.config.psid_options import PsidOptions
from src.config.psid_panel import (
    DEMOGRAPHIC_COLUMNS,
    LABOR_COLUMNS,
    PANEL_COLUMNS,
    PsidPanelConfig,
)
from src.parsers.psid.checks import PsidCheckError
from src.schemas.silver.psid_silver import PsidSilverRow, validate_psid_silver

_ROLES = ("reference_person", "spouse")
_SCHOOL_DATES = ("high_school", "last_college", "degree")
# Labor answers of the family file that a wave may lack.
_LABOR_ANSWERS = (
    "weeks",
    "weekly_hours",
    "employment_code",
    "self_employment",
    "current_main_job",
)

# First and last code of each status (D-141).
_STATUS_BY_SEQUENCE_NUMBER = {
    "in_fu": (1, 20),
    "institution": (51, 59),
    "moved_out": (71, 80),
    "died": (81, 89),
}
# 1968 has no sequence number, so the person number gives the status (D-141).
_STATUS_BY_PERSON_NUMBER_1968 = {
    "in_fu": (1, 19),
    "institution": (20, 26),
    "moved_out": (227, 227),
    "died": (228, 228),
}


def _individual_sources(year: int, config: PsidPanelConfig) -> dict[str, str]:
    """Silver name -> variable of the individual file, for the names the wave has."""
    waves = config.waves
    by_wave = {
        "family_id": waves.family_id,
        "sequence_number": waves.sequence_number,
        "relation_code": waves.relation_code,
        "weight_long": waves.weight_long,
        "weight_cross": waves.weight_cross,
    } | dict(config.by_wave.individual)
    sources = {name: years[year] for name, years in by_wave.items() if year in years}
    module = config.education.module
    if year == module.year:
        sources |= {"_module_grade": module.grade, "_module_ged": module.ged}
        sources["_module_school_year"] = config.education.school_dates.module
    return sources | config.person


def _check_input(
    frame: pl.DataFrame, variable: str, dtype: type[pl.DataType] | None, wave: str
) -> None:
    if variable not in frame.columns:
        raise PsidCheckError(wave, "bronze_columns", variable)
    if dtype is not None and frame.schema[variable] != dtype:
        raise PsidCheckError(wave, "column_type", variable)


def _select_people(
    individual: pl.DataFrame, sources: dict[str, str], wave: str
) -> pl.DataFrame:
    """The variables of the wave under their silver names."""
    for name, variable in sources.items():
        # The longitudinal weight is the only decimal one in bronze (D-137).
        dtype = pl.Float64 if name == "weight_long" else pl.Int64
        # A variable the schema does not know keeps its bronze dtype (D-145).
        known = name in PsidSilverRow.columns or name.startswith("_")
        _check_input(individual, variable, dtype if known else None, wave)
    people = individual.select(
        pl.col(variable).alias(name) for name, variable in sources.items()
    )
    optional = (
        "sequence_number",
        "weight_cross",
        "age",
        "birth_year",
        "sex",
        "educ_code",
        "employment_code",
        "_module_grade",
        "_module_ged",
        "_module_school_year",
    )
    absent = [n for n in optional if n not in sources]
    people = people.with_columns(pl.lit(None, pl.Int64).alias(n) for n in absent)
    return people.with_columns(pl.col("weight_cross").cast(pl.Float64))


def _name_of_range(code: pl.Expr, ranges: Mapping[Any, tuple[int, int]]) -> pl.Expr:
    """The name whose range holds the code; null if none does."""
    return pl.coalesce(
        pl.when(code.is_between(first, last)).then(pl.lit(name))
        for name, (first, last) in ranges.items()
    )


def _rows_with_status(
    people: pl.DataFrame, year: int, sources: dict[str, str], wave: str
) -> pl.DataFrame:
    """Who has a row in the wave, with `fu_status` (D-141)."""
    if year == 1968:
        relation = pl.col("relation_code")
        rows = people.filter(relation.is_null() | (relation > 0))
        if rows["relation_code"].null_count():
            raise PsidCheckError(wave, "status_code", sources["relation_code"])
        code, ranges = "ER30002", _STATUS_BY_PERSON_NUMBER_1968
    else:
        sequence = pl.col("sequence_number")
        # A null stays to fail below.
        rows = people.filter(sequence.is_null() | (sequence != 0))
        code, ranges = "sequence_number", _STATUS_BY_SEQUENCE_NUMBER
    rows = rows.with_columns(fu_status=_name_of_range(pl.col(code), ranges))
    if rows["fu_status"].null_count():
        raise PsidCheckError(wave, "status_code", sources[code])
    return rows


def _role(year: int, config: PsidPanelConfig, options: PsidOptions) -> pl.Expr:
    """Null outside the family unit: the code can refer to an earlier head (D-142)."""
    band = config.role_band(year)
    spouses = band.spouse
    if options.family.first_year_partner == "other":
        spouses = tuple(c for c in spouses if c not in band.spouse_first_year)
    code = pl.col("relation_code")
    return (
        pl.when(pl.col("fu_status") != "in_fu")
        .then(None)
        .when(code.is_in(band.reference_person))
        .then(pl.lit("reference_person"))
        .when(code.is_in(spouses))
        .then(pl.lit("spouse"))
        .otherwise(pl.lit("other"))
    )


def _check_family_records(
    rows: pl.DataFrame,
    family: pl.DataFrame,
    year: int,
    config: PsidPanelConfig,
    wave: str,
) -> None:
    number = config.waves.family_number[year]
    _check_input(family, number, pl.Int64, wave)
    numbers = family[number]
    if numbers.null_count() or numbers.is_duplicated().any():
        raise PsidCheckError(wave, "family_key", number)
    in_fu_ids = rows.filter(pl.col("fu_status") == "in_fu")["family_id"]
    matched = in_fu_ids.is_in(numbers.implode()) & (in_fu_ids != 0)
    if not matched.fill_null(False).all():
        raise PsidCheckError(wave, "family_match", config.waves.family_id[year])


def _family_sources(year: int, config: PsidPanelConfig) -> dict[str, str]:
    """Name -> variable of the family file, for the names the wave has."""
    head, spouse = config.by_wave.reference_person, config.by_wave.spouse
    education = config.education
    by_wave = {
        "reference_person_race3": head.race3,
        "reference_person_marital_status": head.marital_status,
        "spouse_race3": spouse.race3,
        "reference_person_checkpoint": education.checkpoint.reference_person,
        "spouse_checkpoint": education.checkpoint.spouse,
        "reference_person_ged": education.ged.reference_person,
        "spouse_ged": education.ged.spouse,
        "wife_interview": education.wife_interview,
        "spouse_in_fu_checkpoint": config.labor.spouse_in_fu_checkpoint,
        "reference_person_annual_hours": config.labor.annual_hours.reference_person,
        "spouse_annual_hours": config.labor.annual_hours.spouse,
        "reference_person_weeks": config.labor.weeks.reference_person,
        "spouse_weeks": config.labor.weeks.spouse,
        "reference_person_weekly_hours": config.labor.weekly_hours.reference_person,
        "spouse_weekly_hours": config.labor.weekly_hours.spouse,
        # Only joined to be checked; `unmatched_hours_totals` reads the family file.
        "reference_person_overtime": config.labor.overtime.reference_person,
        "spouse_overtime": config.labor.overtime.spouse,
        "reference_person_extra_hours": config.labor.extra_hours.reference_person,
        "spouse_extra_hours": config.labor.extra_hours.spouse,
        "reference_person_employment_code": config.labor.employment_code.reference_person,
        "spouse_employment_code": config.labor.employment_code.spouse,
        "reference_person_self_employment": config.labor.self_employment.reference_person,
        "spouse_self_employment": config.labor.self_employment.spouse,
        "reference_person_current_main_job": (
            config.labor.current_main_job.reference_person
        ),
        "spouse_current_main_job": config.labor.current_main_job.spouse,
    }
    for kind in _SCHOOL_DATES:
        by_role = getattr(education.school_dates, kind)
        by_wave[f"reference_person_{kind}"] = by_role.reference_person
        by_wave[f"spouse_{kind}"] = by_role.spouse
    sources = {name: years[year] for name, years in by_wave.items() if year in years}
    for role, by_year in config.labor.accuracy:
        parts = enumerate(by_year.get(year, ()))
        sources |= {f"{role}_accuracy_{i}": variable for i, variable in parts}
    return sources


def _join_family(
    rows: pl.DataFrame,
    family: pl.DataFrame,
    sources: dict[str, str],
    number: str,
    wave: str,
) -> pl.DataFrame:
    """The family codes beside each person, in the order of the persons."""
    for name, variable in sources.items():
        dtype: type[pl.DataType] = pl.Int64
        # Weeks have one decimal in every wave but 2019.
        if name.endswith("_weeks") and family.schema.get(variable) == pl.Float64:
            dtype = pl.Float64
        _check_input(family, variable, dtype, wave)
    codes = family.select(
        pl.col(number).alias("family_id"),
        *(pl.col(variable).alias(name) for name, variable in sources.items()),
    )
    optional = (
        "spouse_race3",
        "reference_person_checkpoint",
        "spouse_checkpoint",
        "reference_person_ged",
        "spouse_ged",
        "wife_interview",
        "spouse_in_fu_checkpoint",
        *(f"{role}_{kind}" for role in _ROLES for kind in _SCHOOL_DATES),
        *(f"{role}_{name}" for role in _ROLES for name in _LABOR_ANSWERS),
    )
    absent = [n for n in optional if n not in sources]
    codes = codes.with_columns(pl.lit(None, pl.Int64).alias(n) for n in absent)
    return rows.join(codes, on="family_id", how="left", maintain_order="left")


def _check_one_reference_person(rows: pl.DataFrame, variable: str, wave: str) -> None:
    heads = rows.filter(pl.col("role") == "reference_person")
    if heads["family_id"].is_duplicated().any():
        raise PsidCheckError(wave, "one_reference_person", variable)


def build_wave(
    year: int,
    individual: pl.DataFrame,
    family: pl.DataFrame,
    config: PsidPanelConfig,
    options: PsidOptions,
) -> pl.DataFrame:
    """The rows of one wave before the repair, from the bronze files of the wave.

    Raises:
        PsidCheckError: the wave fails a check; the error holds no value (D-134).
    """
    wave = str(year)
    sources = _individual_sources(year, config)
    people = _select_people(individual, sources, wave)
    rows = _rows_with_status(people, year, sources, wave)
    rows = rows.with_columns(
        survey_year=pl.lit(year, pl.Int16),
        income_year=pl.lit(year - 1, pl.Int16),
        person_id=pl.col("ER30001") * 1000 + pl.col("ER30002"),
        role=_role(year, config, options),
        sample=_name_of_range(pl.col("ER30001"), config.samples),
    )
    if rows["sample"].null_count():
        raise PsidCheckError(wave, "sample_range", sources["ER30001"])
    _check_family_records(rows, family, year, config, wave)
    rows = add_age(rows, "age" in sources)
    rows = add_birth_year_report(rows, config.repair.max_age)
    rows = add_sex(rows, "sex" in sources)
    rows = add_educ(rows, "educ_code" in sources)
    family_sources = _family_sources(year, config)
    number = config.waves.family_number[year]
    rows = _join_family(rows, family, family_sources, number, wave)
    band = config.role_band(year)
    rows = add_educ_record(rows, year, config.education, band.spouse_record)
    spouse_in_wave = "spouse_race3" in family_sources
    latino_code = config.repair.latino_code(year)
    rows = add_race(rows, band.spouse_record, spouse_in_wave, latino_code)
    rows = add_marital_status(rows, year, band.spouse_first_year)
    max_hours = options.labor.max_annual_hours
    rows = add_annual_hours(rows, year, config.labor, band.spouse_record, max_hours)
    rows = add_weeks_and_usual_hours(
        rows, year, config.labor, band.spouse_record, options.labor.full_time_hours
    )
    rows = add_employment_status(rows, year, config.labor, band.spouse_record)
    rows = add_self_employment(rows, year, config.labor, band.spouse_record)
    # `sex` is optional in `person`, but the output always has it.
    columns = dict.fromkeys(
        (
            *PANEL_COLUMNS,
            *config.person,
            "sex",
            *DEMOGRAPHIC_COLUMNS,
            *LABOR_COLUMNS,
        )
    )
    rows = validate_psid_silver(rows.select(list(columns)), wave)
    _check_one_reference_person(rows, sources["relation_code"], wave)
    return rows


def count_persons(rows: pl.DataFrame) -> pl.DataFrame:
    """Persons and weights per wave, sample and status, for the report."""
    aggregates = [
        pl.len().alias("persons"),
        (pl.col("role") == "reference_person").sum().alias("reference_persons"),
        (pl.col("role") == "spouse").sum().alias("spouses"),
    ]
    for name in ("weight_long", "weight_cross"):
        weight = pl.col(name)
        # Polars sums nulls to 0; a weight the wave lacks must stay empty.
        held = weight.count() > 0
        aggregates += [
            pl.when(held).then((weight > 0).sum()).alias(f"{name}_positive"),
            pl.when(held).then(weight.sum()).alias(f"{name}_sum"),
        ]
    keys = ["survey_year", "sample", "fu_status"]
    return rows.group_by(keys).agg(aggregates).sort(keys)


def count_families(
    rows: pl.DataFrame, family: pl.DataFrame, year: int, config: PsidPanelConfig
) -> pl.DataFrame:
    """One report line on the records of the wave's family file."""
    numbers = family[config.waves.family_number[year]]
    in_fu = pl.col("fu_status") == "in_fu"
    members = (
        rows.filter(in_fu)
        .group_by("family_id")
        .agg(
            heads=(pl.col("role") == "reference_person").sum(),
            spouses=(pl.col("role") == "spouse").sum(),
        )
    )
    others = rows.filter(~in_fu)["family_id"]
    with_record = others.is_in(numbers.implode()).fill_null(False)
    empty = ~numbers.is_in(members["family_id"].implode())
    # A family without persons is not counted again as one without a reference person.
    return pl.DataFrame(
        {
            "survey_year": [year],
            "families": [numbers.len()],
            "families_without_persons": [empty.sum()],
            "families_without_reference_person": [(members["heads"] == 0).sum()],
            "families_with_two_spouses": [(members["spouses"] >= 2).sum()],
            "persons_without_family_record": [(~with_record).sum()],
        }
    )
