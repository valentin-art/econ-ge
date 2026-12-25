"""Schema for the CPS silver table built by the CPS production pipeline.

Lowercase columns are harmonized (D-28); bronze UPPERCASE source codes and
`_prov_*` Boolean flags pass through as superfluous columns. Case-insensitive
name pairs are rejected: DuckDB would silently read one for the other (D-36).
"""

import patito as pt
import polars as pl


class CpsSilverRow(pt.Model):
    survey_year: int = pt.Field(
        dtype=pl.Int16, ge=1962, le=2100, description="ASEC survey year"
    )
    income_year: int = pt.Field(
        dtype=pl.Int16, description="Income reference year, = survey_year - 1"
    )
    sex: int | None = pt.Field(
        dtype=pl.Int8, ge=1, le=2, description="Sex: 1 = male, 2 = female; else null"
    )
    age: int = pt.Field(ge=17, le=90, description="Age in years, topcoded at 90")
    weight: float = pt.Field(
        ge=0,
        description="ASEC person weight (ASECWT); in survey year 2014 times 5/8 "
        "(HFLAG 0) or 3/8 (HFLAG 1) (D-71)",
    )
    wage_annual_nom: float | None = pt.Field(
        ge=0,
        description="Annual wage and salary income, nominal USD; null where missing",
    )
    earn_longest_job_nom: float | None = pt.Field(
        dtype=pl.Float64,
        description="Longest-job earnings (INCLONGJ), nominal USD, for the "
        "self-employed a profit or a loss (negative, D-70), topcode-adjusted "
        "(D-59); null before survey year 1988 or if missing",
    )
    wage_other_nom: float | None = pt.Field(
        dtype=pl.Float64,
        ge=0,
        description="Other wage and salary income (OINCWAGE), nominal USD, "
        "topcode-adjusted (D-59); null before survey year 1988 or if missing",
    )
    wage_worker: bool | None = pt.Field(
        dtype=pl.Boolean,
        description="Wage and salary worker, private or government (CLASSWLY); null if unknown",
    )
    self_employed: bool | None = pt.Field(
        dtype=pl.Boolean,
        description="Self-employed (CLASSWLY); null if unknown",
    )
    government_worker: bool | None = pt.Field(
        dtype=pl.Boolean,
        description="Government worker (CLASSWLY); null if unknown or sector unstated",
    )
    educ_group: int | None = pt.Field(
        dtype=pl.Int8,
        ge=1,
        description="Education group, codes of the crosswalk named in educ_scheme "
        "(D-79); null if unknown",
    )
    educ_scheme: str = pt.Field(
        dtype=pl.String,
        description="Crosswalk that defines the educ_group codes (D-79)",
    )
    race3: int | None = pt.Field(
        dtype=pl.Int8,
        ge=1,
        le=3,
        description="Race: 1 = white, 2 = black, 3 = other (RACE, D-51); null if unknown",
    )
    educ_years: float | None = pt.Field(
        dtype=pl.Float64,
        ge=0,
        le=18,
        description="Years of schooling (EDUC x sex x race3, D-51); null if unknown",
    )
    pexp: float | None = pt.Field(
        dtype=pl.Float64,
        ge=0,
        description="Potential experience, max(min(age - educ_years - 7, age - 17), 0) "
        "on topcoded survey age (D-51); null if educ_years is null",
    )
    usual_hours: float | None = pt.Field(
        dtype=pl.Float64,
        ge=1,
        le=98,
        description="Usual hours worked per week last year (UHRSWORKLY), "
        "topcoded at 98; null if missing or out of bounds (D-48); "
        "before 1976 imputed from 1976–78 donors (D-53, D-57)",
    )
    weeks_worked: float | None = pt.Field(
        dtype=pl.Float64,
        ge=0,
        le=52,
        description="Weeks worked last year (WKSWORK1), 0 is a value; "
        "null if missing or out of bounds (D-48); before 1976 the 1976–78 donor "
        "cell mean (D-53)",
    )
    full_year: bool | None = pt.Field(
        dtype=pl.Boolean,
        description="Full year: WKSWORK2 in 4-6, i.e. 40+ weeks (D-49); null if unknown",
    )
    nilf: bool | None = pt.Field(
        dtype=pl.Boolean,
        description="Not in labour force (EMPSTAT 30-36, D-53); null if unknown "
        "(EMPSTAT 0); dropping NILF rows is a gold decision",
    )
    full_time: bool | None = pt.Field(
        dtype=pl.Boolean,
        description="Full time: usual_hours >= 35 (D-49); null if usual_hours is null"
        "; null where hours are imputed before 1976 (D-53)",
    )
    full_time_self: bool | None = pt.Field(
        dtype=pl.Boolean,
        description="Self-reported full time: FULLPART == 1 (D-49); "
        "null if unknown or FULLPART is not extracted",
    )
    wgt_wks: float | None = pt.Field(
        dtype=pl.Float64,
        ge=0,
        description="Weeks-weighted person weight, weight * weeks_worked (D-52); "
        "null if weeks_worked is null",
    )
    wgt_hrs: float | None = pt.Field(
        dtype=pl.Float64,
        ge=0,
        description="Hours-weighted person weight, weight * weeks_worked * usual_hours "
        "(D-52); null if either is null",
    )
    wgt_hrs_ft: float | None = pt.Field(
        dtype=pl.Float64,
        ge=0,
        description="Weight * usual_hours, no weeks term (D-52); null if usual_hours is null",
    )
    cpi_deflator: float | None = pt.Field(
        gt=0, description="CPI deflator, base year 2008; null after 2008"
    )
    gdp_pce_deflator: float | None = pt.Field(
        gt=0, description="GDP PCE deflator, base year 2008; income years 1961-2024"
    )
    wage_nom_wk: float | None = pt.Field(
        dtype=pl.Float64,
        gt=0,
        description="Weekly wage, nominal USD = wage_annual_nom / weeks_worked; null if the wage or weeks_worked is not > 0",
    )
    wage_nom_hr: float | None = pt.Field(
        dtype=pl.Float64,
        gt=0,
        description="Hourly wage, nominal USD = wage_nom_wk / usual_hours; null if wage_nom_wk or usual_hours is not > 0; capped at the annual topcode limit / 1400 (D-62)",
    )
    wage_real_wk: float | None = pt.Field(
        dtype=pl.Float64,
        gt=0,
        description="Weekly wage, real USD (PCE deflator, base year 2008); null if the nominal wage or the deflator is null",
    )
    wage_real_hr: float | None = pt.Field(
        dtype=pl.Float64,
        gt=0,
        description="Hourly wage, real USD (PCE deflator, base year 2008), from the capped wage_nom_hr (D-62); null if the nominal wage or the deflator is null",
    )
    wage_low_wk: bool | None = pt.Field(
        dtype=pl.Boolean,
        description="Weekly wage below $40 in 1982 dollars (PCE deflator; D-62); null if wage_nom_wk or the deflator is null",
    )
    wage_low_hr: bool | None = pt.Field(
        dtype=pl.Boolean,
        description="Hourly wage (wage_nom_wk / usual_hours, uncapped) below $1 in 1982 dollars (PCE deflator; D-62); null if the rate or the deflator is null",
    )
    wage_low_wk_km: bool | None = pt.Field(
        dtype=pl.Boolean,
        description="Weekly wage below $67 in 1982 dollars, Katz-Murphy (PCE deflator; D-62); null if wage_nom_wk or the deflator is null",
    )
    wage_low_hr_km: bool | None = pt.Field(
        dtype=pl.Boolean,
        description="Hourly wage (wage_nom_wk / usual_hours, uncapped) below $1.675 in 1982 dollars, Katz-Murphy (PCE deflator; D-62); null if the rate or the deflator is null",
    )


def validate_cps_silver(df: pl.DataFrame) -> pl.DataFrame:
    """Validate the CPS silver table; raises on failure."""
    lowered = [c.lower() for c in df.columns]
    clashes = sorted({c for c in lowered if lowered.count(c) > 1})
    if clashes:
        raise ValueError(f"columns equal case-insensitively: {clashes}")
    CpsSilverRow.validate(df, allow_superfluous_columns=True)
    if df.filter(pl.col("income_year") != pl.col("survey_year") - 1).height:
        raise ValueError("income_year must equal survey_year - 1")
    return df


def column_descriptions() -> dict[str, str]:
    """Short-name -> one-line description, derived from the field `description=`s above."""
    properties = CpsSilverRow.model_json_schema()["properties"]
    return {name: info["description"] for name, info in properties.items()}
