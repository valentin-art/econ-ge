"""Synthetic bronze frames; codes and names come from the real panel.yaml (D-141, D-142)."""

import traceback
from pathlib import Path

import polars as pl
import pytest

from src.cleaning.psid_panel import build_wave
from src.cleaning.psid_repair import repair_panel
from src.cleaning.psid_reports import count_demographics
from src.config.psid_panel import load_psid_panel
from src.parsers.psid.checks import PsidCheckError
from src.schemas.silver.psid_silver import validate_psid_silver
from tests.unit.psid.default_options import OPTIONS

ROOT = Path(__file__).resolve().parents[3]
CONFIG = load_psid_panel(ROOT / "config" / "parsing" / "psid" / "panel.yaml")

PEOPLE_DEFAULTS = {
    "ER30001": 17,
    "ER30002": 1,
    "ER32006": 1,
    "stratum": 3,
    "cluster": 2,
    "family_id": 500,
    "sequence_number": 1,
    "relation_code": 10,
    "weight_long": 1.5,
    "weight_cross": 2,
    "age": 40,
    "birth_year": 0,
    "sex": 2,
    "educ_code": 14,
    "employment_code": 1,
    "_module_grade": 0,
    "_module_ged": 0,
    "_module_school_year": 0,
}


def variables(year: int) -> dict[str, str]:
    """Silver name -> individual file variable of the wave."""
    names = ["family_id", "sequence_number", "relation_code", "weight_long"]
    names.append("weight_cross")
    by_wave = {name: getattr(CONFIG.waves, name) for name in names}
    by_wave |= dict(CONFIG.by_wave.individual)
    found = {name: years[year] for name, years in by_wave.items() if year in years}
    module = CONFIG.education.module
    if year == module.year:
        found |= {"_module_grade": module.grade, "_module_ged": module.ged}
        found["_module_school_year"] = CONFIG.education.school_dates.module
    return found | dict(CONFIG.person)


def bronze(year: int, *people: dict) -> pl.DataFrame:
    """An individual file of the wave; each person overrides the defaults."""
    columns = {}
    for name, variable in variables(year).items():
        # In 1968 `family_id` is ER30001 itself, so ER30001 wins.
        if year == 1968 and name == "family_id":
            continue
        dtype = pl.Float64 if name == "weight_long" else pl.Int64
        values = [person.get(name, PEOPLE_DEFAULTS[name]) for person in people]
        columns[variable] = pl.Series(values, dtype=dtype)
    return pl.DataFrame(columns)


FAMILY_DEFAULTS = {
    "reference_person_race3": 1,
    "reference_person_marital_status": 1,
    "spouse_race3": 2,
    "reference_person_checkpoint": 5,
    "spouse_checkpoint": 5,
    "reference_person_ged": 1,
    "spouse_ged": 1,
    "wife_interview": 0,
    "reference_person_high_school": 0,
    "reference_person_last_college": 0,
    "reference_person_degree": 0,
    "spouse_high_school": 0,
    "spouse_last_college": 0,
    "spouse_degree": 0,
    "reference_person_annual_hours": 2000,
    "spouse_annual_hours": 1000,
    "reference_person_weeks": 52,
    "spouse_weeks": 30,
    "reference_person_weekly_hours": 40,
    "spouse_weekly_hours": 20,
    "reference_person_overtime": 0,
    "spouse_overtime": 0,
    "reference_person_extra_hours": 0,
    "spouse_extra_hours": 0,
    "reference_person_employment_code": 1,
    "spouse_employment_code": 3,
    "reference_person_self_employment": 1,
    "spouse_self_employment": 3,
    "reference_person_current_main_job": 1,
    "spouse_current_main_job": 1,
    "spouse_in_fu_checkpoint": 1,
}


def family_variables(year: int) -> dict[str, str]:
    """Name -> family file variable of the wave; no spouse race before 1985."""
    head, spouse = CONFIG.by_wave.reference_person, CONFIG.by_wave.spouse
    lists = [head.race3, head.marital_status, spouse.race3]
    education = CONFIG.education
    lists += [
        education.checkpoint.reference_person,
        education.checkpoint.spouse,
        education.ged.reference_person,
        education.ged.spouse,
        education.wife_interview,
    ]
    dates = education.school_dates
    for role in ("reference_person", "spouse"):
        for by_role in (dates.high_school, dates.last_college, dates.degree):
            lists.append(getattr(by_role, role))
    hours = CONFIG.labor.annual_hours
    lists += [hours.reference_person, hours.spouse]
    labor = CONFIG.labor
    for name in (labor.weeks, labor.weekly_hours, labor.overtime, labor.extra_hours):
        lists += [name.reference_person, name.spouse]
    for name in (labor.employment_code, labor.self_employment, labor.current_main_job):
        lists += [name.reference_person, name.spouse]
    lists.append(labor.spouse_in_fu_checkpoint)
    variables = {
        name: years[year]
        for name, years in zip(FAMILY_DEFAULTS, lists, strict=True)
        if year in years
    }
    for role, by_year in CONFIG.labor.accuracy:
        for i, variable in enumerate(by_year.get(year, ())):
            variables[f"{role}_accuracy_{i}"] = variable
    return variables


def families(year: int, *numbers, **codes) -> pl.DataFrame:
    """A family file; `codes` holds one code, or one per family, by name."""
    default = 17 if year == 1968 else 500
    values = list(numbers) or [default]
    number = CONFIG.waves.family_number[year]
    columns = {number: pl.Series(values, dtype=pl.Int64)}
    for name, variable in family_variables(year).items():
        # The accuracy variables default to 0, not assigned.
        code = codes.get(name, FAMILY_DEFAULTS.get(name, 0))
        per_family = code if isinstance(code, list) else [code] * len(values)
        # Weeks have a decimal in bronze in every wave but 2019.
        decimal = name.endswith("_weeks") and year != 2019
        dtype = pl.Float64 if decimal else pl.Int64
        columns[variable] = pl.Series(per_family, dtype=dtype, strict=False)
    return pl.DataFrame(columns)


def build(
    year: int, *people: dict, numbers=(), options=OPTIONS, **codes
) -> pl.DataFrame:
    family = families(year, *numbers, **codes)
    return build_wave(year, bronze(year, *people), family, CONFIG, options)


def failure(year: int, *people: dict, numbers=()) -> tuple[str, str, str | None]:
    with pytest.raises(PsidCheckError) as error:
        build(year, *people, numbers=numbers)
    return error.value.file, error.value.check, error.value.variable


@pytest.mark.parametrize("year", [1968, 1969, 1982, 1983, 1997, 2015, 2017])
def test_one_row_of_a_wave(year):
    head = 1 if year < 1983 else 10

    row = build(year, {"relation_code": head, "sequence_number": 1}).to_dicts()[0]

    assert row == {
        "survey_year": year,
        "income_year": year - 1,
        "person_id": 17001,  # 17 * 1000 + 1
        "family_id": 17 if year == 1968 else 500,
        "fu_status": "in_fu",
        "sequence_number": None if year == 1968 else 1,
        "relation_code": head,
        "role": "reference_person",
        "sample": "src",
        "weight_long": 1.5,
        "weight_cross": 2.0 if year >= 1997 else None,
        "stratum": 3,
        "cluster": 2,
        "ER30001": 17,
        "ER30002": 1,
        "ER32006": 1,
        "sex": 2,
        "age_reported": 40,
        "birth_year_reported": None,
        "_prov_age_missing": False,
        "_prov_sex_missing": False,
        # Every wave of this test but 1969 has an education variable.
        "educ_code": None if year == 1969 else 14,
        "educ_years_reported": None if year == 1969 else 14.0,
        "educ_scheme": "psid_years_educ4",
        "_prov_educ_years_missing": False,
        "_educ_value": None if year == 1969 else 14.0,
        # A head of checkpoint 5: all asked in 1968, only a change from 2013.
        "_educ_asked": True if year == 1968 else None if year >= 2013 else False,
        "_educ_school_year": None,
        "race3_reported": 1,
        "_latino_answer": False,
        "marital_status": 1,
        "_prov_race3_missing": False,
        "_prov_marital_status_missing": False,
        "annual_hours": 2000,
        "_prov_annual_hours_missing": False,
        # The accuracy codes are 0; no wave of 1993-2007 has them.
        "_prov_annual_hours": "unknown" if year == 1997 else "reported",
        # Of the waves of this test, 1997 on have weeks and usual hours.
        "weeks_worked": 52.0 if year >= 1994 else None,
        "_prov_weeks_worked_missing": False,
        "usual_hours": 40.0 if year >= 1994 else None,
        "_prov_usual_hours_missing": False,
        "hours_scheme": {
            1997: "psid_main_jobs",
            2015: "psid_all_jobs",
            2017: "psid_all_jobs",
        }.get(year),
        "full_time_year": True,  # 2000 hours, from 1820
        "full_year": True if year >= 1994 else None,
        "full_time": True if year >= 1994 else None,
        "employment_code": 1,
        "employment_status": 1,
        "_prov_employment_status_missing": False,
        "nilf": False,
        "self_employment": 1,
        "_prov_self_employment_missing": False,
    }


def test_all_waves_have_the_same_columns_and_dtypes():
    frames = [build(year, {"relation_code": 1}) for year in (1968, 1969, 1997, 2023)]

    assert all(frame.schema == frames[0].schema for frame in frames)
    assert frames[0].schema["weight_cross"] == pl.Float64
    assert frames[0].schema["sequence_number"] == pl.Int64
    assert pl.concat(frames).height == 4


def test_interview_number_without_a_sequence_number_gives_no_row():
    result = build(1983, {}, {"ER30002": 2, "sequence_number": 0, "family_id": 500})

    assert result["ER30002"].to_list() == [1]


@pytest.mark.parametrize(
    ("sequence", "status"),
    [
        (1, "in_fu"),
        (20, "in_fu"),
        (51, "institution"),
        (59, "institution"),
        (71, "moved_out"),
        (80, "moved_out"),
        (81, "died"),
        (89, "died"),
    ],
)
def test_status_of_a_sequence_number(sequence, status):
    result = build(1969, {"sequence_number": sequence})

    assert result["fu_status"].to_list() == [status]


@pytest.mark.parametrize("sequence", [21, 50, 60, 70, 90, -1, None])
def test_sequence_number_outside_the_ranges_fails(sequence):
    assert failure(1969, {"sequence_number": sequence}) == (
        "1969",
        "status_code",
        "ER30021",
    )


@pytest.mark.parametrize(
    ("number", "status"),
    [
        (1, "in_fu"),
        (19, "in_fu"),
        (20, "institution"),
        (26, "institution"),
        (227, "moved_out"),
        (228, "died"),
    ],
)
def test_status_of_a_person_number_in_1968(number, status):
    result = build(1968, {"ER30002": number, "relation_code": 3})

    assert result["fu_status"].to_list() == [status]
    assert result["sequence_number"].to_list() == [None]


@pytest.mark.parametrize("number", [0, 27, 226, 229, None])
def test_person_number_outside_the_groups_fails_in_1968(number):
    assert failure(1968, {"ER30002": number, "relation_code": 3}) == (
        "1968",
        "status_code",
        "ER30002",
    )


def test_relation_zero_gives_no_row_in_1968():
    """The person number of such a person is not checked."""
    result = build(
        1968,
        {"relation_code": 1},
        {"ER30002": 170, "relation_code": 0},
    )

    assert result["ER30002"].to_list() == [1]


def test_null_relation_fails_in_1968():
    assert failure(1968, {"relation_code": None}) == ("1968", "status_code", "ER30003")


def test_a_head_who_moved_out_has_no_role():
    result = build(
        1983,
        {"relation_code": 10, "sequence_number": 71},
        {"ER30002": 2, "relation_code": 10, "sequence_number": 1},
    )

    assert result["role"].to_list() == [None, "reference_person"]


@pytest.mark.parametrize("code", [10, 20])
def test_a_person_in_an_institution_has_no_role(code):
    result = build(2017, {"relation_code": code, "sequence_number": 51})

    assert result["role"].to_list() == [None]


@pytest.mark.parametrize(
    ("year", "code", "role"),
    [
        (1968, 1, "reference_person"),
        (1968, 2, "spouse"),
        (1968, 8, "other"),
        (1968, 9, "other"),
        (1969, 1, "reference_person"),
        (1969, 9, "spouse"),
        (1982, 1, "reference_person"),
        (1982, 2, "spouse"),
        (1982, 9, "spouse"),
        (1982, 10, "other"),
        (1982, 20, "other"),
        (1983, 1, "other"),
        (1983, 2, "other"),
        (1983, 9, "other"),
        (1983, 10, "reference_person"),
        (1983, 20, "spouse"),
        (1983, 22, "spouse"),
        (1983, 88, "spouse"),
        (1983, 90, "spouse"),
        (1983, 92, "other"),
        (2015, 92, "other"),
        (2017, 88, "spouse"),
        (2017, 90, "spouse"),
        (2017, 92, "spouse"),
        (2017, 98, "other"),
    ],
)
def test_role_of_a_relation_code(year, code, role):
    result = build(year, {"relation_code": code})

    assert result["role"].to_list() == [role]


def test_two_spouses_and_no_reference_person_pass():
    result = build(
        1983,
        {"relation_code": 20},
        {"ER30002": 2, "relation_code": 88},
    )

    assert result["role"].to_list() == ["spouse", "spouse"]


def test_two_reference_persons_in_one_family_fail():
    people = ({}, {"ER30002": 2, "sequence_number": 2})

    assert failure(1983, *people) == ("1983", "one_reference_person", "ER30401")


def test_reference_persons_of_two_families_pass():
    result = build(1983, {}, {"ER30002": 2, "family_id": 501}, numbers=(500, 501))

    assert result["role"].to_list() == ["reference_person", "reference_person"]


@pytest.mark.parametrize(
    ("first", "last", "sample"),
    [
        (1, 2930, "src"),
        (3001, 3511, "immigrant_1997"),
        (4001, 4851, "immigrant_2017"),
        (5001, 6872, "seo"),
        (7001, 9308, "latino"),
    ],
)
def test_both_ends_of_a_sample(first, last, sample):
    result = build(1983, {"ER30001": first}, {"ER30001": last, "relation_code": 30})

    assert result["sample"].to_list() == [sample, sample]


@pytest.mark.parametrize(
    "number", [0, 2931, 3000, 3512, 4000, 4852, 5000, 6873, 7000, 9309, None]
)
def test_number_outside_the_samples_fails(number):
    assert failure(1983, {"ER30001": number}) == ("1983", "sample_range", "ER30001")


def test_a_row_that_is_dropped_needs_no_sample():
    result = build(1983, {}, {"ER30001": 2931, "sequence_number": 0})

    assert result.height == 1


@pytest.mark.parametrize("numbers", [(500, None), (500, 500)])
def test_null_or_repeated_family_number_fails(numbers):
    assert failure(1983, {}, numbers=numbers) == ("1983", "family_key", "V8802")


@pytest.mark.parametrize("family_id", [499, 0, None])
def test_a_person_in_the_family_unit_needs_a_family(family_id):
    # 0 fails even when the family file has a 0.
    assert failure(1983, {"family_id": family_id}, numbers=(500, 0)) == (
        "1983",
        "family_match",
        "ER30399",
    )


@pytest.mark.parametrize("family_id", [499, 0, None])
def test_others_need_no_family(family_id):
    result = build(1983, {"sequence_number": 71, "family_id": family_id})

    assert result["family_id"].to_list() == [family_id]


def test_a_repeated_person_fails():
    people = ({"relation_code": 30}, {"relation_code": 30})

    assert failure(1983, *people) == ("1983", "person_key", "person_id")


@pytest.mark.parametrize(
    ("year", "person", "column"),
    [
        (1983, {"relation_code": None}, "relation_code"),
        (1983, {"weight_long": None}, "weight_long"),
        (1983, {"weight_long": -1.0}, "weight_long"),
        (1997, {"weight_cross": None}, "weight_cross"),
        (1997, {"weight_cross": -1}, "weight_cross"),
        (1983, {"ER30002": None}, "person_id"),
    ],
)
def test_a_value_the_schema_refuses(year, person, column):
    assert failure(year, person) == (str(year), "schema", column)


def test_a_person_who_left_may_have_no_relation_code():
    result = build(1983, {"sequence_number": 81, "relation_code": None})

    assert result["role"].to_list() == [None]


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("role", None),
        ("fu_status", "gone"),
        ("sample", "other"),
        ("weight_cross", 1.0),
        ("sequence_number", None),
    ],
)
def test_schema_refuses_a_column_that_does_not_fit(column, value):
    frame = build(1983, {})
    changed = frame.with_columns(pl.lit(value, frame.schema[column]).alias(column))

    with pytest.raises(PsidCheckError) as error:
        validate_psid_silver(changed, "1983")

    assert (error.value.check, error.value.variable) == ("schema", column)


REQUIRED = ["survey_year", "person_id", "weight_long", "weight_cross"]


def schema_failure(frame: pl.DataFrame) -> tuple[str, str | None]:
    with pytest.raises(PsidCheckError) as error:
        validate_psid_silver(frame, "1983")
    return error.value.check, error.value.variable


@pytest.mark.parametrize("column", REQUIRED)
def test_a_missing_required_column_fails(column):
    assert schema_failure(build(1983, {}).drop(column)) == ("schema", column)


def test_the_required_columns_alone_pass_in_any_order():
    frame = build(1983, {}).select(reversed(REQUIRED))

    assert validate_psid_silver(frame, "1983").columns == frame.columns


def test_an_unknown_column_passes():
    frame = build(1983, {}).with_columns(extra=pl.lit("x"))

    assert validate_psid_silver(frame, "1983").columns == frame.columns


@pytest.mark.parametrize(
    ("column", "value"),
    [("stratum", "x"), ("sample", "other"), ("ER30001", None)],
)
def test_a_present_optional_column_is_checked(column, value):
    dtype = pl.String if isinstance(value, str) else pl.Int64
    frame = build(1983, {}).select(*REQUIRED, column)

    changed = frame.with_columns(pl.lit(value, dtype).alias(column))

    assert schema_failure(changed) == ("schema", column)


@pytest.mark.parametrize(
    ("columns", "column", "value"),
    [
        (("fu_status", "relation_code"), "relation_code", None),
        (("fu_status", "role"), "role", None),
        (("sequence_number",), "sequence_number", None),
    ],
)
def test_a_cross_column_check_needs_all_its_columns(columns, column, value):
    frame = build(1983, {}).select(*REQUIRED, *columns)
    changed = frame.with_columns(pl.lit(value, frame.schema[column]).alias(column))

    assert schema_failure(changed) == ("schema", column)
    for other in columns:
        if other != column:
            assert validate_psid_silver(changed.drop(other), "1983").height == 1


def test_the_null_rule_of_the_cross_section_weight_needs_only_required_columns():
    frame = build(1983, {}).select(REQUIRED)

    changed = frame.with_columns(weight_cross=pl.lit(1.0))

    assert schema_failure(changed) == ("schema", "weight_cross")


@pytest.mark.parametrize("extra", ["Weight_long", "WEIGHT_LONG"])
def test_names_equal_but_for_case_fail(extra):
    frame = build(1983, {}).with_columns(pl.lit(PLANTED).alias(extra))

    with pytest.raises(PsidCheckError) as error:
        validate_psid_silver(frame, "1983")

    # The first of the two names in sorted order.
    assert (error.value.check, error.value.variable) == ("column_names", extra)
    assert str(PLANTED) not in str(error.value)


def with_person(person: dict[str, str]):
    return CONFIG.model_copy(update={"person": person})


def test_a_panel_without_the_optional_person_variables():
    config = with_person({"ER30001": "ER30001", "ER30002": "ER30002"})
    individual = bronze(1983, {}).drop("ER32006", "ER31996", "ER31997")

    result = build_wave(1983, individual, families(1983), config, OPTIONS)

    assert result.columns == [
        "survey_year",
        "income_year",
        "person_id",
        "family_id",
        "fu_status",
        "sequence_number",
        "relation_code",
        "role",
        "sample",
        "weight_long",
        "weight_cross",
        "ER30001",
        "ER30002",
        "sex",
        "age_reported",
        "birth_year_reported",
        "_prov_age_missing",
        "_prov_sex_missing",
        "educ_code",
        "educ_years_reported",
        "educ_scheme",
        "_prov_educ_years_missing",
        "race3_reported",
        "_latino_answer",
        "marital_status",
        "_prov_race3_missing",
        "_prov_marital_status_missing",
        "_educ_value",
        "_educ_asked",
        "_educ_school_year",
        "annual_hours",
        "_prov_annual_hours_missing",
        "_prov_annual_hours",
        "weeks_worked",
        "_prov_weeks_worked_missing",
        "usual_hours",
        "_prov_usual_hours_missing",
        "hours_scheme",
        "full_time_year",
        "full_year",
        "full_time",
        "employment_code",
        "employment_status",
        "_prov_employment_status_missing",
        "nilf",
        "self_employment",
        "_prov_self_employment_missing",
    ]
    assert result["sex"].to_list() == [None]
    assert result["_prov_sex_missing"].to_list() == [False]
    repaired = repair_panel(result, config, OPTIONS)
    sex = count_demographics(repaired).filter(pl.col("variable") == "sex")
    assert sex.select("value", "persons", "share").rows() == [("missing", 1, 1.0)]


@pytest.mark.parametrize(
    ("dtype", "value"), [(pl.Int64, 4), (pl.Float64, 1.5), (pl.String, "a")]
)
def test_an_added_person_variable_passes_through(dtype, value):
    config = with_person(dict(CONFIG.person) | {"added": "ER32001"})
    individual = bronze(1983, {}).with_columns(ER32001=pl.lit(value, dtype))

    result = build_wave(1983, individual, families(1983), config, OPTIONS)

    assert result["added"].to_list() == [value]
    assert result.schema["added"] == dtype


@pytest.mark.parametrize(
    "variable", ["ER30399", "ER30001", "ER31996", "ER30402", "ER32000"]
)
def test_a_missing_individual_column_fails(variable):
    individual = bronze(1983, {}).drop(variable)

    with pytest.raises(PsidCheckError) as error:
        build_wave(1983, individual, families(1983), CONFIG, OPTIONS)

    assert (error.value.check, error.value.variable) == ("bronze_columns", variable)


def test_a_missing_family_column_fails():
    family = families(1983).rename({"V8802": "V1"})

    with pytest.raises(PsidCheckError) as error:
        build_wave(1983, bronze(1983, {}), family, CONFIG, OPTIONS)

    assert (error.value.check, error.value.variable) == ("bronze_columns", "V8802")


@pytest.mark.parametrize(
    ("variable", "dtype"),
    [
        ("ER33401", pl.String),
        ("ER30001", pl.Float64),
        ("ER33430", pl.Int64),
        # Cross-section weights have no decimals in bronze.
        ("ER33438", pl.Float64),
    ],
)
def test_an_unexpected_bronze_dtype_fails(variable, dtype):
    individual = bronze(1997, {}).with_columns(pl.col(variable).cast(dtype))

    with pytest.raises(PsidCheckError) as error:
        build_wave(1997, individual, families(1997), CONFIG, OPTIONS)

    assert (error.value.check, error.value.variable) == ("column_type", variable)


def test_an_unexpected_family_dtype_fails():
    family = families(1997).with_columns(pl.all().cast(pl.String))

    with pytest.raises(PsidCheckError) as error:
        build_wave(1997, bronze(1997, {}), family, CONFIG, OPTIONS)

    assert (error.value.check, error.value.variable) == ("column_type", "ER10002")


PLANTED = 987654
PLANTED_ID = 2222  # a src number, so the row reaches the later checks


@pytest.mark.parametrize(
    ("person", "numbers", "check"),
    [
        ({"sequence_number": PLANTED}, (), "status_code"),
        ({"ER30001": PLANTED}, (), "sample_range"),
        ({"ER30001": PLANTED_ID}, (PLANTED, PLANTED), "family_key"),
        ({"family_id": PLANTED}, (), "family_match"),
        ({"weight_long": -float(PLANTED)}, (), "schema"),
    ],
)
def test_no_message_holds_a_value(person, numbers, check):
    with pytest.raises(PsidCheckError) as error:
        build(1983, person, numbers=numbers)

    assert error.value.check == check
    shown = "".join(traceback.format_exception(error.value))
    assert str(PLANTED) not in shown
    assert str(PLANTED_ID) not in shown


@pytest.mark.parametrize(
    "people",
    [
        ({"ER30001": PLANTED_ID}, {"ER30001": PLANTED_ID}),
        (
            {"ER30001": PLANTED_ID},
            {"ER30001": PLANTED_ID, "ER30002": 2},
        ),
    ],
)
def test_no_key_message_holds_a_value(people):
    with pytest.raises(PsidCheckError) as error:
        build(1983, *people)

    assert str(PLANTED_ID) not in "".join(traceback.format_exception(error.value))
