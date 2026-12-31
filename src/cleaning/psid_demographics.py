"""PSID demographics from the source codes under their silver names.

Each wave apart, except `add_children`, which runs on all waves after the repair.

`_prov_<name>_missing` is true where the wave has a source variable and its code gives
no value; false where the wave has no variable.
For race and marital status it is true only for a person with an own record in the
family file, and `role` says whose record it is.
"""

from collections.abc import Sequence

import polars as pl

from src.config.psid_panel import EducationRules, PsidPanelConfig


def add_age(people: pl.DataFrame, in_wave: bool) -> pl.DataFrame:
    """The reported age, 1-125, as `age_reported`."""
    age = pl.col("age")
    value = pl.when(age.is_between(1, 125)).then(age).cast(pl.Int64)
    return people.with_columns(
        age_reported=value, _prov_age_missing=value.is_null() & pl.lit(in_wave)
    ).drop("age")


def add_birth_year_report(people: pl.DataFrame, max_age: int) -> pl.DataFrame:
    """The reported birth year, if it gives an age of 0 to `max_age` in the wave."""
    born = pl.col("birth_year")
    valid = (pl.col("survey_year") - born).is_between(0, max_age)
    return people.with_columns(
        birth_year_reported=pl.when(valid).then(born).cast(pl.Int64)
    ).drop("birth_year")


def add_sex(people: pl.DataFrame, in_wave: bool) -> pl.DataFrame:
    """Sex, codes 1 and 2."""
    sex = pl.col("sex")
    value = pl.when(sex.is_in([1, 2])).then(sex).cast(pl.Int8)
    return people.with_columns(
        sex=value, _prov_sex_missing=value.is_null() & pl.lit(in_wave)
    )


def group_of_years(years: pl.Expr) -> pl.Expr:
    """Below 12, 12, 13-15, 16 and more years as 1-4 (D-149); fractions are allowed."""
    group = (
        pl.when(years < 12)
        .then(1)
        .when(years < 13)
        .then(2)
        .when(years < 16)
        .then(3)
        .when(years.is_not_null())
        .then(4)
    )
    return group.cast(pl.Int8)


def add_educ(people: pl.DataFrame, in_wave: bool) -> pl.DataFrame:
    """The delivered years of school, codes 1-17; 0 is missing here (D-149)."""
    code = pl.col("educ_code")
    years = pl.when(code.is_between(1, 17)).then(code).cast(pl.Float64)
    return people.with_columns(
        educ_years_reported=years,
        educ_scheme=pl.lit("psid_years_educ4"),
        _prov_educ_years_missing=years.is_null() & pl.lit(in_wave),
    )


# 1 new in the role, 5 not; a spouse may also have 0, no wife (D-156).
_CHECKPOINT_CODES = {"reference_person": (1, 5), "spouse": (0, 1, 5)}


def _is_head() -> pl.Expr:
    return (pl.col("role") == "reference_person").fill_null(False)


def is_spouse_with_record(spouse_record: Sequence[int]) -> pl.Expr:
    """A spouse with a record of their own in the family file."""
    spouse = pl.col("role") == "spouse"
    return (spouse & pl.col("relation_code").is_in(spouse_record)).fill_null(False)


def _school_year(
    year: int, rules: EducationRules, value: pl.Expr, module: pl.Expr
) -> pl.Expr:
    """The school date that belongs to the value of the record; null without one."""
    codes = rules.school_dates.codes.get(year)
    if codes is None:
        return pl.lit(None, pl.Int64)

    def date(name: str) -> pl.Expr:
        code = pl.col(name)
        return pl.when(code.is_between(codes.first, codes.last)).then(code + codes.add)

    def of_role(role: str) -> pl.Expr:
        college = date(f"{role}_last_college")
        return (
            pl.when(value == 12)
            .then(date(f"{role}_high_school"))
            .when(value == 16)
            .then(pl.coalesce(date(f"{role}_degree"), college))
            .when(value.is_between(13, 17))
            .then(college)
        )

    head = pl.when(_is_head()).then(of_role("reference_person"))
    family = head.otherwise(of_role("spouse"))
    # The family columns are null for other members' waves and in 1995.
    return pl.when(module).then(date("_module_school_year")).otherwise(family)


def add_educ_record(
    people: pl.DataFrame,
    year: int,
    rules: EducationRules,
    spouse_record: Sequence[int],
) -> pl.DataFrame:
    """`_educ_value`, the corrected years of the record, `_educ_asked` (D-156) and
    `_educ_school_year` (D-157).

    `_educ_asked` is null where only a first or changed value is an answer, also with
    an unknown checkpoint code (D-160).
    """
    head, spouse = _is_head(), is_spouse_with_record(spouse_record)
    code, grade = pl.col("educ_code"), pl.col("_module_grade")
    module = (head | spouse) & grade.is_between(1, 17)
    ged = (head & (pl.col("reference_person_ged") == 2)) | (
        spouse & (pl.col("spouse_ged") == 2)
    )
    value = (
        pl.when(module & (grade < 12) & (pl.col("_module_ged") == 1))
        .then(12)
        .when(module)
        .then(grade)
        .when(ged & code.is_between(0, 11))
        .then(12)
        .when(code.is_between(1, 17))
        .then(code)
        .cast(pl.Float64)
    )
    asked = {}
    for role in ("reference_person", "spouse"):
        if year in getattr(rules.first_or_changed, role):
            asked[role] = pl.lit(None, pl.Boolean)
        elif year in getattr(rules.asked_all, role):
            asked[role] = pl.lit(True)
        elif year in getattr(rules.checkpoint, role):
            checkpoint = pl.col(f"{role}_checkpoint")
            new = checkpoint == 1
            own = grade.is_between(1, 17)
            if role == "spouse":
                own = own | pl.col("wife_interview").is_between(1, 17)
            known = checkpoint.is_in(_CHECKPOINT_CODES[role])
            # An own answer counts whatever the checkpoint says (D-156).
            asked[role] = pl.when(own.fill_null(False)).then(True).when(known).then(new)
        else:  # no education variable in the wave
            asked[role] = pl.lit(False)
    # Other members answered in every wave; outside the family unit nobody did.
    return people.with_columns(
        _educ_value=value,
        _educ_school_year=pl.when(head | spouse)
        .then(_school_year(year, rules, value, module.fill_null(False)))
        .cast(pl.Int64),
        _educ_asked=pl.when(head)
        .then(asked["reference_person"])
        .when(spouse)
        .then(asked["spouse"])
        .otherwise(pl.col("role").is_not_null()),
    )


def unknown_checkpoints(
    rows: pl.DataFrame, family: pl.DataFrame, year: int, config: PsidPanelConfig
) -> list[str]:
    """The checkpoint variables of the wave with a code outside the codebook on the
    family record of a person in that role."""
    checkpoint = config.education.checkpoint
    record = config.role_band(year).spouse_record
    holders = (
        ("reference_person", checkpoint.reference_person, _is_head()),
        ("spouse", checkpoint.spouse, is_spouse_with_record(record)),
    )
    number = config.waves.family_number[year]
    found = []
    for role, by_year, holds in holders:
        if year not in by_year:
            continue
        families = rows.filter(holds)["family_id"]
        codes = family.filter(pl.col(number).is_in(families.implode()))[by_year[year]]
        if not codes.is_in(_CHECKPOINT_CODES[role]).fill_null(False).all():
            found.append(by_year[year])
    return found


def add_race(
    people: pl.DataFrame,
    spouse_record: Sequence[int],
    spouse_in_wave: bool,
    latino_code: int | None,
) -> pl.DataFrame:
    """`race3_reported`: 1 white, 2 black, 3 other (codes 3-7), of who owns a record.

    `_latino_answer` marks the code that the repair ranks lower (D-151, D-155).
    """
    head = _is_head()
    spouse = is_spouse_with_record(spouse_record) & pl.lit(spouse_in_wave)
    code = (
        pl.when(head).then("reference_person_race3").when(spouse).then("spouse_race3")
    )
    value = (
        pl.when(code == 1)
        .then(1)
        .when(code == 2)
        .then(2)
        .when(code.is_between(3, 7))
        .then(3)
        .cast(pl.Int8)
    )
    latino = code == pl.lit(latino_code, pl.Int64)
    return people.with_columns(
        race3_reported=value,
        _latino_answer=latino.fill_null(False),
        _prov_race3_missing=value.is_null() & (head | spouse),
    )


def add_marital_status(
    people: pl.DataFrame, year: int, spouse_first_year: Sequence[int]
) -> pl.DataFrame:
    """Codes 1-5 of the reference person; a spouse is 1, married or cohabiting (D-152),
    except a first-year cohabitor, who has none (D-153)."""
    head = (pl.col("role") == "reference_person").fill_null(False)
    code = pl.col("reference_person_marital_status")
    # 8, "married, spouse absent", is a code of 1968 only and counts as separated.
    if year == 1968:
        code = pl.when(code == 8).then(5).otherwise(code)
    value = (
        pl.when(head & code.is_between(1, 5))
        .then(code)
        .when(
            (pl.col("role") == "spouse")
            & ~pl.col("relation_code").is_in(spouse_first_year)
        )
        .then(1)
        .cast(pl.Int8)
    )
    return people.with_columns(
        marital_status=value,
        _prov_marital_status_missing=value.is_null() & head,
    )


def add_children(people: pl.DataFrame) -> pl.DataFrame:
    """Members under 18 who are neither reference person nor spouse (D-152)."""
    in_fu = pl.col("fu_status") == "in_fu"
    child = in_fu & (pl.col("role") == "other") & (pl.col("age") < 18)
    # An interview number names a family within one wave only.
    count = child.sum().over("survey_year", "family_id")
    return people.with_columns(
        children_in_family=pl.when(in_fu).then(count).cast(pl.Int64)
    )
