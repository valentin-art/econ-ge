"""Schema of one wave of the PSID silver panel (D-139 to D-143, D-145).

Only the key and the weights are required; the other columns are checked if present
and unknown ones pass. `weight_long` and `weight_cross` stand in for the `weight`
of the CPS contract (D-140).
"""

from typing import Literal

import patito as pt
import polars as pl

from src.config.psid_panel import Sample
from src.parsers.psid.checks import PsidCheckError

FuStatus = Literal["in_fu", "institution", "moved_out", "died"]
Role = Literal["reference_person", "spouse", "other"]


class PsidSilverRow(pt.Model):
    survey_year: int = pt.Field(dtype=pl.Int16, ge=1968, description="Wave")
    income_year: int = pt.Field(
        dtype=pl.Int16, description="Calendar year the income refers to"
    )
    person_id: int = pt.Field(dtype=pl.Int64, description="ER30001 * 1000 + ER30002")
    family_id: int | None = pt.Field(
        dtype=pl.Int64, description="Interview number of the wave"
    )
    fu_status: FuStatus = pt.Field(
        dtype=pl.String, description="Where the person was at the interview"
    )
    sequence_number: int | None = pt.Field(
        dtype=pl.Int64, description="Sequence number; null in 1968"
    )
    relation_code: int | None = pt.Field(
        dtype=pl.Int64, description="Relation to the reference person, as delivered"
    )
    role: Role | None = pt.Field(
        dtype=pl.String, description="Null outside the family unit"
    )
    sample: Sample = pt.Field(dtype=pl.String, description="PSID sample of the person")
    weight_long: float = pt.Field(
        dtype=pl.Float64, ge=0, description="Longitudinal weight, as delivered"
    )
    weight_cross: float | None = pt.Field(
        dtype=pl.Float64, ge=0, description="Cross-section weight; null before 1997"
    )
    stratum: int | None = pt.Field(dtype=pl.Int64, description="Sampling error stratum")
    cluster: int | None = pt.Field(dtype=pl.Int64, description="Sampling error cluster")
    ER30001: int = pt.Field(dtype=pl.Int64, description="1968 interview number")
    ER30002: int = pt.Field(dtype=pl.Int64, description="Person number")
    ER32006: int | None = pt.Field(dtype=pl.Int64, description="Sample or nonsample")
    age_reported: int | None = pt.Field(
        dtype=pl.Int64, ge=1, le=125, description="Age as reported in the wave"
    )
    birth_year_reported: int | None = pt.Field(
        dtype=pl.Int64, description="Birth year as reported in the wave, from 1983"
    )
    birth_year: int | None = pt.Field(
        dtype=pl.Int64, description="One birth year of the person (D-148)"
    )
    # From 0: born in the survey year.
    age: int | None = pt.Field(
        dtype=pl.Int64, ge=0, le=125, description="survey_year - birth_year"
    )
    sex: int | None = pt.Field(
        dtype=pl.Int8, ge=1, le=2, description="1 male, 2 female"
    )
    educ_code: int | None = pt.Field(
        dtype=pl.Int64, description="Education code of the wave, as delivered"
    )
    educ_years_reported: float | None = pt.Field(
        dtype=pl.Float64, ge=1, le=17, description="Years of school as delivered"
    )
    # From 0: the repair phase gives 0 years to some persons (D-149).
    educ_years: float | None = pt.Field(
        dtype=pl.Float64, ge=0, le=17, description="Years of school, repaired (D-157)"
    )
    educ_group: int | None = pt.Field(
        dtype=pl.Int8, ge=1, le=4, description="Below 12, 12, 13-15, 16 and more"
    )
    educ_scheme: Literal["psid_years_educ4"] = pt.Field(
        dtype=pl.String, description="Coding behind educ_years and educ_group"
    )
    educ_answer: float | None = pt.Field(
        dtype=pl.Float64,
        ge=1,
        le=17,
        description="The person's own answer in the wave; null for a copy (D-156)",
    )
    educ_school_year: int | None = pt.Field(
        dtype=pl.Int64,
        ge=1901,
        le=2009,
        description="When school ended, with the answer of the wave (D-157)",
    )
    race3_reported: int | None = pt.Field(
        dtype=pl.Int8, ge=1, le=3, description="1 white, 2 black, 3 other, of the wave"
    )
    race3: int | None = pt.Field(
        dtype=pl.Int8, ge=1, le=3, description="One race of the person (D-151)"
    )
    marital_status: int | None = pt.Field(
        dtype=pl.Int8,
        ge=1,
        le=5,
        description="1 married or cohabiting, 2 never married, 3 widowed, "
        "4 divorced, 5 separated",
    )
    children_in_family: int | None = pt.Field(
        dtype=pl.Int64,
        ge=0,
        description="Members below family.children_under_age but reference person "
        "and spouse; null outside",
    )
    annual_hours: int | None = pt.Field(
        dtype=pl.Int64,
        ge=0,
        le=8760,
        description="Hours of work for money in income_year (D-165)",
    )
    weeks_worked: float | None = pt.Field(
        dtype=pl.Float64, ge=0, le=52, description="Weeks worked in income_year"
    )
    usual_hours: float | None = pt.Field(
        dtype=pl.Float64,
        ge=1,
        le=112,
        description="Usual hours a week in income_year; null for no work",
    )
    hours_scheme: Literal["psid_main_jobs", "psid_all_jobs"] | None = pt.Field(
        dtype=pl.String,
        description="Jobs behind weeks_worked and usual_hours; null before 1994",
    )
    full_time_year: bool | None = pt.Field(
        dtype=pl.Boolean,
        description="annual_hours from labor.full_time_hours on (D-168)",
    )
    full_year: bool | None = pt.Field(
        dtype=pl.Boolean, description="weeks_worked of 40 or more (D-168)"
    )
    full_time: bool | None = pt.Field(
        dtype=pl.Boolean, description="usual_hours of 35 or more (D-168)"
    )
    employment_code: int | None = pt.Field(
        dtype=pl.Int64, description="Employment status at the interview, as delivered"
    )
    employment_status: int | None = pt.Field(
        dtype=pl.Int8,
        ge=1,
        le=6,
        description="1 working or temporarily laid off, 2 unemployed, 3 retired or "
        "disabled, 4 housewife, 5 student, 6 other (D-169)",
    )
    nilf: bool | None = pt.Field(
        dtype=pl.Boolean, description="employment_status 3 to 6"
    )
    self_employment: int | None = pt.Field(
        dtype=pl.Int8,
        ge=1,
        le=3,
        description="1 someone else only, 2 both, 3 self only (D-170)",
    )


REQUIRED_COLUMNS = ("survey_year", "person_id", "weight_long", "weight_cross")
KEY_COLUMNS = ["survey_year", "person_id"]


def _cross_column_breaches() -> dict[str, pl.Expr]:
    """Per column, the rows whose null does not fit the wave or the status."""
    in_fu = pl.col("fu_status") == "in_fu"
    year = pl.col("survey_year")
    return {
        "relation_code": in_fu & pl.col("relation_code").is_null(),
        "role": pl.col("role").is_null() == in_fu,
        "sequence_number": pl.col("sequence_number").is_null() != (year == 1968),
        "weight_cross": pl.col("weight_cross").is_null() != (year < 1997),
        # Here, as a model field cannot start with "_" (D-166).
        "_prov_annual_hours": (
            pl.col("_prov_annual_hours").is_null() != pl.col("annual_hours").is_null()
        )
        | ~pl.col("_prov_annual_hours").is_in(["reported", "assigned", "unknown"]),
    }


def validate_psid_silver(frame: pl.DataFrame, wave: str) -> pl.DataFrame:
    """Validate one wave.

    Raises:
        PsidCheckError: `column_names`, `schema` or `person_key`.
    """
    # DuckDB would silently read one of two such columns for the other (D-36).
    lowered = [name.lower() for name in frame.columns]
    clashes = [name for name in frame.columns if lowered.count(name.lower()) > 1]
    if clashes:
        raise PsidCheckError(wave, "column_names", min(clashes))
    for required in REQUIRED_COLUMNS:
        if required not in frame.columns:
            raise PsidCheckError(wave, "schema", required)
    try:
        PsidSilverRow.validate(
            frame, allow_missing_columns=True, allow_superfluous_columns=True
        )
    except pt.exceptions.DataFrameValidationError as error:
        # Patito quotes values, hence `from None`; its error order is not fixed.
        failed = {str(item["loc"][0]) for item in error.errors()}
        column = next((name for name in PsidSilverRow.columns if name in failed), None)
        raise PsidCheckError(wave, "schema", column) from None
    for column, breach in _cross_column_breaches().items():
        if not set(breach.meta.root_names()) <= set(frame.columns):
            continue
        if frame.filter(breach).height:
            raise PsidCheckError(wave, "schema", column)
    if frame.select(KEY_COLUMNS).is_duplicated().any():
        raise PsidCheckError(wave, "person_key", "person_id")
    return frame
