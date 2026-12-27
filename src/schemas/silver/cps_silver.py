"""Schema for the CPS silver table built by the CPS production pipeline.

Only a key and a weight are required (D-93); the other columns are checked if
present. Lowercase columns are harmonized (D-28); source codes and `_prov_*`
flags pass through. Case-insensitive
name pairs are rejected: DuckDB would silently read one for the other (D-36).
"""

import patito as pt
import polars as pl


class CpsSilverRow(pt.Model):
    survey_year: int = pt.Field(
        dtype=pl.Int16, ge=1962, le=2100, description="Survey year"
    )
    SERIAL: int = pt.Field(description="Household identifier within a survey year")
    PERNUM: int = pt.Field(description="Person number within the household")
    weight: float = pt.Field(ge=0, description="Person sampling weight")
    income_year: int = pt.Field(
        dtype=pl.Int16, description="Calendar year the income refers to"
    )
    sex: int | None = pt.Field(
        dtype=pl.Int8,
        ge=1,
        le=2,
        description="Sex: 1 = male, 2 = female; null if unknown",
    )
    age: int | None = pt.Field(ge=0, description="Age, years; null if unknown")
    wage_annual_nom: float | None = pt.Field(
        ge=0, description="Annual wage and salary income, nominal USD; null if unknown"
    )
    earn_longest_job_nom: float | None = pt.Field(
        dtype=pl.Float64,
        description="Earnings from the longest job, nominal USD; negative values are losses; null if unknown",
    )
    wage_other_nom: float | None = pt.Field(
        dtype=pl.Float64,
        ge=0,
        description="Other wage and salary income, nominal USD; null if unknown",
    )
    wage_worker: bool | None = pt.Field(
        dtype=pl.Boolean,
        description="Wage and salary worker, private or government; null if unknown",
    )
    self_employed: bool | None = pt.Field(
        dtype=pl.Boolean, description="Self-employed; null if unknown"
    )
    government_worker: bool | None = pt.Field(
        dtype=pl.Boolean,
        description="Government worker; null if unknown or the sector is not stated",
    )
    educ_group: int | None = pt.Field(
        dtype=pl.Int8,
        ge=1,
        description="Education group, codes of the classification named in educ_scheme; null if unknown",
    )
    educ_scheme: str = pt.Field(
        dtype=pl.String, description="Classification that defines the educ_group codes"
    )
    race3: int | None = pt.Field(
        dtype=pl.Int8,
        ge=1,
        le=3,
        description="Race: 1 = white, 2 = black, 3 = other; null if unknown",
    )
    educ_years: float | None = pt.Field(
        dtype=pl.Float64, ge=0, description="Years of schooling; null if unknown"
    )
    pexp: float | None = pt.Field(
        dtype=pl.Float64,
        ge=0,
        description="Potential labour-market experience, years; null if unknown",
    )
    usual_hours: float | None = pt.Field(
        dtype=pl.Float64,
        ge=0,
        le=99,
        description="Usual hours worked per week last year; null if unknown",
    )
    weeks_worked: float | None = pt.Field(
        dtype=pl.Float64,
        ge=0,
        le=52,
        description="Weeks worked last year, 0 if none; null if unknown",
    )
    full_year: bool | None = pt.Field(
        dtype=pl.Boolean, description="Full-year worker; null if unknown"
    )
    nilf: bool | None = pt.Field(
        dtype=pl.Boolean, description="Not in the labour force; null if unknown"
    )
    full_time: bool | None = pt.Field(
        dtype=pl.Boolean, description="Full-time by usual weekly hours; null if unknown"
    )
    full_time_self: bool | None = pt.Field(
        dtype=pl.Boolean,
        description="Full-time as reported by the respondent; null if unknown",
    )
    wgt_wks: float | None = pt.Field(
        dtype=pl.Float64,
        ge=0,
        description="Weeks-weighted person weight; null if unknown",
    )
    wgt_hrs: float | None = pt.Field(
        dtype=pl.Float64,
        ge=0,
        description="Hours-weighted person weight, annual hours; null if unknown",
    )
    wgt_hrs_ft: float | None = pt.Field(
        dtype=pl.Float64,
        ge=0,
        description="Person weight weighted by usual weekly hours; null if unknown",
    )
    cpi_deflator: float | None = pt.Field(
        gt=0, description="CPI price deflator; null if unknown"
    )
    gdp_pce_deflator: float | None = pt.Field(
        gt=0, description="GDP PCE price deflator; null if unknown"
    )
    wage_nom_wk: float | None = pt.Field(
        dtype=pl.Float64,
        gt=0,
        description="Weekly wage, nominal USD; null if unknown or not positive",
    )
    wage_nom_hr: float | None = pt.Field(
        dtype=pl.Float64,
        gt=0,
        description="Hourly wage, nominal USD; null if unknown or not positive",
    )
    wage_real_wk: float | None = pt.Field(
        dtype=pl.Float64,
        gt=0,
        description="Weekly wage in dollars of the deflator's base year; null if unknown",
    )
    wage_real_hr: float | None = pt.Field(
        dtype=pl.Float64,
        gt=0,
        description="Hourly wage in dollars of the deflator's base year; null if unknown",
    )
    wage_low_wk: bool | None = pt.Field(
        dtype=pl.Boolean,
        description="Weekly wage below the low-wage threshold; null if unknown",
    )
    wage_low_hr: bool | None = pt.Field(
        dtype=pl.Boolean,
        description="Hourly wage below the low-wage threshold; null if unknown",
    )
    wage_low_wk_km: bool | None = pt.Field(
        dtype=pl.Boolean,
        description="Weekly wage below the Katz-Murphy low-wage threshold; null if unknown",
    )
    wage_low_hr_km: bool | None = pt.Field(
        dtype=pl.Boolean,
        description="Hourly wage below the Katz-Murphy low-wage threshold; null if unknown",
    )
    occ1990dd: int | None = pt.Field(
        dtype=pl.Int16,
        ge=0,
        description="Occupation, occ1990dd code; null if unknown or not harmonized",
    )
    occ1990dd_ly: int | None = pt.Field(
        dtype=pl.Int16,
        ge=0,
        description="Last year's occupation, occ1990dd code; null if unknown or not harmonized",
    )
    occ_group: int | None = pt.Field(
        dtype=pl.Int8,
        ge=1,
        le=5,
        description="Occupation group: 1 = non-routine cognitive, 2 = routine cognitive, 3 = routine manual, 4 = non-routine manual, 5 = agriculture; null if unknown",
    )
    occ_group_ly: int | None = pt.Field(
        dtype=pl.Int8,
        ge=1,
        le=5,
        description="Last year's occupation group, codes of occ_group; null if unknown",
    )
    occ_ambiguous: bool | None = pt.Field(
        dtype=pl.Boolean,
        description="The occupation code may map to another occ1990dd; null if not assessed",
    )
    occ_ambiguous_ly: bool | None = pt.Field(
        dtype=pl.Boolean,
        description="Last year's occupation code may map to another occ1990dd; null if not assessed",
    )
    occ_class: str | None = pt.Field(
        dtype=pl.String,
        description="Source classification of the occupation codes; null if the year has none",
    )


REQUIRED_COLUMNS = ("survey_year", "SERIAL", "PERNUM", "weight")
KEY_COLUMNS = ["survey_year", "SERIAL", "PERNUM"]


def validate_cps_silver(df: pl.DataFrame) -> pl.DataFrame:
    """Validate the CPS silver table of one file; raises on failure."""
    lowered = [c.lower() for c in df.columns]
    clashes = sorted({c for c in lowered if lowered.count(c) > 1})
    if clashes:
        raise ValueError(f"columns equal case-insensitively: {clashes}")
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"required columns missing: {missing}")
    CpsSilverRow.validate(
        df, allow_missing_columns=True, allow_superfluous_columns=True
    )
    if df.select(KEY_COLUMNS).is_duplicated().any():
        raise ValueError(f"rows are not unique on {KEY_COLUMNS}")
    if "income_year" in df.columns:
        if df.filter(pl.col("income_year") != pl.col("survey_year") - 1).height:
            raise ValueError("income_year must equal survey_year - 1")
    return df


def column_descriptions() -> dict[str, str]:
    """Short-name -> one-line description, derived from the field `description=`s above."""
    properties = CpsSilverRow.model_json_schema()["properties"]
    return {name: info["description"] for name, info in properties.items()}
