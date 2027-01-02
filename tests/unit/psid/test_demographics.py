"""Demographics from their source codes (psid-demographics.md; D-149, D-151, D-152)."""

import polars as pl
import pytest

from src.cleaning.psid_demographics import (
    add_age,
    add_children,
    add_educ,
    add_marital_status,
    add_race,
    add_sex,
    group_of_years,
)
from src.cleaning.psid_panel import build_wave, count_families
from src.cleaning.psid_repair import repair_panel
from src.config.psid_options import PsidOptions
from src.parsers.psid.checks import PsidCheckError
from src.schemas.silver.psid_silver import validate_psid_silver
from tests.unit.psid.default_options import DEFAULT_OPTIONS, OPTIONS
from tests.unit.psid.test_panel import (
    CONFIG,
    bronze,
    build,
    families,
    family_variables,
)


@pytest.mark.parametrize(
    ("code", "age", "missing"),
    [
        (0, None, True),  # not in the wave
        (1, 1, False),
        (125, 125, False),
        (126, None, True),
        (999, None, True),
        (None, None, True),
    ],
)
def test_age_of_a_code(code, age, missing):
    result = add_age(pl.DataFrame({"age": [code]}, schema={"age": pl.Int64}), True)

    assert result.to_dicts() == [{"age_reported": age, "_prov_age_missing": missing}]
    assert result.schema["age_reported"] == pl.Int64


@pytest.mark.parametrize(
    ("code", "sex", "missing"),
    [(0, None, True), (1, 1, False), (2, 2, False), (9, None, True)],
)
def test_sex_of_a_code(code, sex, missing):
    result = add_sex(pl.DataFrame({"sex": [code]}), True)

    assert result.to_dicts() == [{"sex": sex, "_prov_sex_missing": missing}]
    assert result.schema["sex"] == pl.Int8


@pytest.mark.parametrize(
    ("add", "name", "output"),
    [(add_age, "age", "age_reported"), (add_sex, "sex", "sex")],
)
def test_a_wave_without_the_variable_is_not_missing(add, name, output):
    frame = pl.DataFrame({name: [None, None]}, schema={name: pl.Int64})

    result = add(frame, False)

    assert result[output].to_list() == [None, None]
    assert result[f"_prov_{name}_missing"].to_list() == [False, False]


def test_the_wave_keeps_every_row_and_its_key():
    people = [
        {"ER30002": 1, "age": 0, "sex": 9},
        {"ER30002": 2, "age": 999, "sex": 1, "relation_code": 30},
    ]

    result = build(1983, *people)

    assert result["person_id"].to_list() == [17001, 17002]
    assert result["age_reported"].to_list() == [None, None]
    assert result["sex"].to_list() == [None, 1]
    assert result["_prov_age_missing"].to_list() == [True, True]
    assert result["_prov_sex_missing"].to_list() == [True, False]
    assert validate_psid_silver(result, "1983").height == 2


def test_a_wave_without_an_age_variable_gives_null():
    individual = CONFIG.by_wave.individual
    ages = {year: v for year, v in individual.age.items() if year != 1983}
    by_wave = CONFIG.by_wave.model_copy(
        update={"individual": individual.model_copy(update={"age": ages})}
    )
    config = CONFIG.model_copy(update={"by_wave": by_wave})

    result = build_wave(1983, bronze(1983, {}), families(1983), config, OPTIONS)

    assert result["age_reported"].to_list() == [None]
    assert result.schema["age_reported"] == pl.Int64
    assert result["_prov_age_missing"].to_list() == [False]


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("age_reported", 0),
        ("age_reported", 126),
        ("age", -1),
        ("age", 126),
        ("sex", 0),
        ("sex", 3),
    ],
)
def test_the_schema_refuses_a_value_out_of_range(column, value):
    frame = repair_panel(build(1983, {}), CONFIG, OPTIONS)
    changed = frame.with_columns(pl.lit(value, frame.schema[column]).alias(column))

    with pytest.raises(PsidCheckError) as error:
        validate_psid_silver(changed, "1983")

    assert (error.value.check, error.value.variable) == ("schema", column)


@pytest.mark.parametrize(
    ("code", "years", "group", "missing"),
    [
        (0, None, None, True),  # several meanings, repaired later (D-149)
        (1, 1.0, 1, False),
        (11, 11.0, 1, False),
        (12, 12.0, 2, False),
        (13, 13.0, 3, False),
        (15, 15.0, 3, False),
        (16, 16.0, 4, False),
        (17, 17.0, 4, False),
        (96, None, None, True),
        (98, None, None, True),
        (99, None, None, True),
        (None, None, None, True),
    ],
)
def test_education_of_a_code(code, years, group, missing):
    frame = pl.DataFrame({"educ_code": [code]}, schema={"educ_code": pl.Int64})

    result = add_educ(frame, True)

    assert result.to_dicts() == [
        {
            "educ_code": code,
            "educ_years_reported": years,
            "educ_scheme": "psid_years_educ4",
            "_prov_educ_years_missing": missing,
        }
    ]
    assert result.schema["educ_years_reported"] == pl.Float64
    grouped = result.select(group=group_of_years(pl.col("educ_years_reported")))
    assert grouped["group"].to_list() == [group]
    assert grouped.schema["group"] == pl.Int8


@pytest.mark.parametrize(
    ("years", "group"),
    [
        (0.0, 1),
        (11.5, 1),
        (12.0, 2),
        (12.5, 2),
        (13.0, 3),
        (15.5, 3),
        (16.0, 4),
        (None, None),
    ],
)
def test_group_of_repaired_years(years, group):
    frame = pl.DataFrame({"years": [years]}, schema={"years": pl.Float64})

    result = frame.select(group=group_of_years(pl.col("years")))

    assert result["group"].to_list() == [group]


@pytest.mark.parametrize("year", [1969, 1970, 1971, 1973, 1974])
def test_a_wave_without_an_education_variable(year):
    result = build(year, {"relation_code": 1})

    assert result.select("^.*educ.*$").to_dicts() == [
        {
            "educ_code": None,
            "educ_years_reported": None,
            "educ_scheme": "psid_years_educ4",
            "_prov_educ_years_missing": False,
            "_educ_value": None,
            "_educ_asked": False,
            "_educ_school_year": None,
        }
    ]
    assert result.schema == build(1983, {}).schema


def test_the_wave_keeps_the_code_behind_missing_years():
    people = [{"ER30002": 1, "educ_code": 99}, {"ER30002": 2, "relation_code": 30}]

    result = build(1983, *people)

    assert result["educ_code"].to_list() == [99, 14]
    assert result["educ_years_reported"].to_list() == [None, 14.0]
    assert result["_prov_educ_years_missing"].to_list() == [True, False]


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("educ_years", -1.0),
        ("educ_years", 18.0),
        ("educ_group", 0),
        ("educ_group", 5),
        ("educ_scheme", None),
        ("educ_years_reported", 0.0),
        ("educ_school_year", 1900),
    ],
)
def test_the_schema_refuses_bad_education(column, value):
    frame = repair_panel(build(1983, {}), CONFIG, OPTIONS)
    changed = frame.with_columns(pl.lit(value, frame.schema[column]).alias(column))

    with pytest.raises(PsidCheckError) as error:
        validate_psid_silver(changed, "1983")

    assert (error.value.check, error.value.variable) == ("schema", column)


def test_the_schema_allows_zero_years():
    frame = build(1983, {}).with_columns(educ_years=pl.lit(0.0))

    assert validate_psid_silver(frame, "1983").height == 1


RACE = [(1, 1), (2, 2), (3, 3), (4, 3), (5, 3), (6, 3), (7, 3)]
NO_RACE = [(0, None), (8, None), (9, None), (None, None)]


def family_codes(role: str, code: int | None) -> pl.DataFrame:
    """One person with the same code in every family variable."""
    return pl.DataFrame(
        {
            "role": [role],
            "relation_code": [20],
            "reference_person_race3": [code],
            "reference_person_marital_status": [code],
            "spouse_race3": [code],
        },
        schema_overrides={
            "reference_person_race3": pl.Int64,
            "reference_person_marital_status": pl.Int64,
            "spouse_race3": pl.Int64,
        },
    )


@pytest.mark.parametrize("role", ["reference_person", "spouse"])
@pytest.mark.parametrize(("code", "race"), RACE + NO_RACE)
def test_race_of_a_code(role, code, race):
    result = add_race(family_codes(role, code), (20, 22), True, None)

    assert result["race3_reported"].to_list() == [race]
    assert result["_prov_race3_missing"].to_list() == [race is None]
    assert result.schema["race3_reported"] == pl.Int8


@pytest.mark.parametrize("year", [1968, 1969, 2023])
@pytest.mark.parametrize(
    ("code", "status"),
    [(1, 1), (2, 2), (3, 3), (4, 4), (5, 5), (0, None), (6, None), (7, None)]
    + [(9, None), (None, None)],
)
def test_marital_status_of_a_code(year, code, status):
    result = add_marital_status(family_codes("reference_person", code), year, (88,))

    assert result["marital_status"].to_list() == [status]
    assert result["_prov_marital_status_missing"].to_list() == [status is None]
    assert result.schema["marital_status"] == pl.Int8


@pytest.mark.parametrize(("year", "status"), [(1968, 5), (1969, None), (2023, None)])
def test_married_spouse_absent_is_a_code_of_1968_only(year, status):
    result = build(
        year,
        {"relation_code": 1 if year < 1983 else 10},
        reference_person_marital_status=8,
    )

    assert result["marital_status"].to_list() == [status]
    assert result["_prov_marital_status_missing"].to_list() == [status is None]


def couple(year: int, spouse_code: int, options=OPTIONS, **codes) -> pl.DataFrame:
    """A reference person and one spouse of the same family."""
    head = 1 if year < 1983 else 10
    return build(
        year,
        {"relation_code": head},
        {"ER30002": 2, "relation_code": spouse_code},
        options=options,
        **codes,
    )


def of_person(frame: pl.DataFrame, index: int) -> tuple:
    names = (
        "race3_reported",
        "marital_status",
        "_prov_race3_missing",
        "_prov_marital_status_missing",
    )
    return frame.select(names).row(index)


@pytest.mark.parametrize(
    ("year", "code", "race"),
    [
        (1968, 2, None),  # no variable about the wife before 1985
        (1984, 20, None),
        (1985, 20, 2),
        (1985, 22, 2),
        (2023, 20, 2),
        (2023, 22, 2),
    ],
)
def test_the_spouse_with_a_record(year, code, race):
    result = couple(year, code, spouse_race3=2, reference_person_marital_status=4)

    assert of_person(result, 0) == (1, 4, False, False)
    assert of_person(result, 1) == (race, 1, False, False)


@pytest.mark.parametrize("raw", [0, 9, None])
def test_a_spouse_with_a_record_and_no_race_is_flagged(raw):
    result = couple(1985, 20, spouse_race3=raw)

    assert of_person(result, 1) == (None, 1, True, False)


@pytest.mark.parametrize(
    ("year", "code"), [(1982, 9), (1983, 90), (2015, 90), (2017, 92)]
)
def test_a_spouse_without_a_record(year, code):
    result = couple(year, code, spouse_race3=9, reference_person_marital_status=9)

    assert of_person(result, 1) == (None, 1, False, False)


@pytest.mark.parametrize("year", [1983, 1985, 2015, 2017, 2023])
def test_a_first_year_cohabitor_has_no_marital_status(year):
    result = couple(year, 88, spouse_race3=9, reference_person_marital_status=4)

    assert of_person(result, 0) == (1, 4, False, False)
    assert of_person(result, 1) == (None, None, False, False)
    assert result["role"].to_list() == ["reference_person", "spouse"]


@pytest.mark.parametrize(
    "person",
    [
        {"relation_code": 30},  # another member
        {"relation_code": 10, "sequence_number": 71},  # moved out
        {"relation_code": 20, "sequence_number": 51},  # in an institution
    ],
)
def test_who_owns_no_family_record(person):
    result = build(1985, {"ER30002": 2} | person, reference_person_race3=9)

    assert of_person(result, 0) == (None, None, False, False)


def test_each_person_gets_the_codes_of_the_own_family():
    people = [
        {"ER30002": 1, "family_id": 502, "relation_code": 20},
        {"ER30002": 2, "family_id": 500},
        {"ER30002": 3, "family_id": 502},
        {"ER30002": 4, "family_id": 500, "relation_code": 20},
    ]

    result = build(
        1985,
        *people,
        numbers=(501, 500, 502),
        reference_person_race3=[7, 1, 2],
        reference_person_marital_status=[2, 3, 4],
        spouse_race3=[1, 2, 3],
    )

    assert result["ER30002"].to_list() == [1, 2, 3, 4]
    assert result["race3_reported"].to_list() == [3, 1, 2, 2]
    assert result["marital_status"].to_list() == [1, 3, 4, 1]


@pytest.mark.parametrize("name", family_variables(1985))
def test_a_missing_family_variable_fails(name):
    variable = family_variables(1985)[name]
    family = families(1985).drop(variable)

    with pytest.raises(PsidCheckError) as error:
        build_wave(1985, bronze(1985, {}), family, CONFIG, OPTIONS)

    assert (error.value.check, error.value.variable) == ("bronze_columns", variable)


@pytest.mark.parametrize("name", family_variables(1985))
def test_a_family_variable_of_another_dtype_fails(name):
    variable = family_variables(1985)[name]
    family = families(1985).with_columns(pl.col(variable).cast(pl.Float64))

    with pytest.raises(PsidCheckError) as error:
        build_wave(1985, bronze(1985, {}), family, CONFIG, OPTIONS)

    assert (error.value.check, error.value.variable) == ("column_type", variable)


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("race3_reported", 0),
        ("race3_reported", 4),
        ("race3", 0),
        ("race3", 4),
        ("marital_status", 0),
        ("marital_status", 6),
    ],
)
def test_the_schema_refuses_a_family_value_out_of_range(column, value):
    frame = repair_panel(build(1983, {}), CONFIG, OPTIONS)
    changed = frame.with_columns(pl.lit(value, frame.schema[column]).alias(column))

    with pytest.raises(PsidCheckError) as error:
        validate_psid_silver(changed, "1983")

    assert (error.value.check, error.value.variable) == ("schema", column)


def test_children_of_each_family_unit():
    head, spouse, child, grandchild, unrelated = 10, 20, 30, 60, 98
    people = [
        {"relation_code": head, "age": 17},  # not a child
        {"relation_code": spouse, "age": 17},  # not a child
        {"relation_code": child, "age": 17},  # counted
        {"relation_code": child, "age": 18},
        {"relation_code": grandchild, "age": 3},  # counted: whose it is does not matter
        {"relation_code": unrelated, "age": 999},  # unknown age
        {"relation_code": child, "age": 5, "sequence_number": 71},  # moved out
        {"relation_code": child, "age": 4, "sequence_number": 51},  # institution
        {"relation_code": head, "family_id": 502},  # a family without children
        {"relation_code": spouse, "family_id": 502},
    ]
    people = [{"ER30002": n} | person for n, person in enumerate(people, 1)]

    result = repair_panel(build(1985, *people, numbers=(500, 502)), CONFIG, OPTIONS)

    assert result["ER30002"].to_list() == list(range(1, 11))
    assert result["children_in_family"].to_list() == [2] * 6 + [None, None, 0, 0]
    assert result.schema["children_in_family"] == pl.Int64


def test_a_person_outside_the_family_unit_is_never_a_child():
    frame = pl.DataFrame(
        {
            "survey_year": [1985, 1985],
            "family_id": [500, 500],
            "fu_status": ["in_fu", "moved_out"],
            "role": ["other", "other"],
            "age": [40, 5],
        }
    )

    assert add_children(frame, 18)["children_in_family"].to_list() == [0, None]


def test_the_schema_refuses_a_negative_number_of_children():
    changed = repair_panel(build(1983, {}), CONFIG, OPTIONS).with_columns(
        children_in_family=pl.lit(-1, pl.Int64)
    )

    with pytest.raises(PsidCheckError) as error:
        validate_psid_silver(changed, "1983")

    assert error.value.variable == "children_in_family"


def options_with(**family) -> PsidOptions:
    """The default options with keys of `family` replaced."""
    changed = {**DEFAULT_OPTIONS["family"], **family}
    return PsidOptions.model_validate({**DEFAULT_OPTIONS, "family": changed})


BOTH_ROLES = [("spouse", "spouse"), ("other", "other")]


@pytest.mark.parametrize(("option", "role"), BOTH_ROLES)
@pytest.mark.parametrize("year", [1983, 2015, 2017, 2023])
def test_the_role_of_a_first_year_partner(year, option, role):
    """Only `role` differs before the repair; the reference person keeps status 4."""
    options = options_with(first_year_partner=option)
    codes = {"spouse_race3": 2, "reference_person_marital_status": 4}

    result = couple(year, 88, options=options, **codes)

    assert result["role"].to_list() == ["reference_person", role]
    assert result["marital_status"].to_list() == [4, None]
    shipped = couple(year, 88, options=OPTIONS, **codes)
    assert result.drop("role").equals(shipped.drop("role"))


@pytest.mark.parametrize("option", ["spouse", "other"])
@pytest.mark.parametrize(
    ("year", "code"),
    [(1982, 9), (1983, 20), (1983, 22), (2015, 90), (2017, 90), (2017, 92)],
)
def test_the_other_spouse_codes_stay_spouses(year, code, option):
    result = couple(year, code, options=options_with(first_year_partner=option))

    assert result["role"].to_list() == ["reference_person", "spouse"]
    assert result["marital_status"].to_list() == [1, 1]


@pytest.mark.parametrize(("limit", "children"), [(18, 1), (21, 3)])
def test_children_below_the_age_limit(limit, children):
    people = [{"relation_code": 10, "age": 40}]
    people += [{"relation_code": 30, "age": age} for age in (17, 18, 20, 21)]
    people = [{"ER30002": n} | person for n, person in enumerate(people, 1)]
    options = options_with(children_under_age=limit)

    result = repair_panel(build(1985, *people), CONFIG, options)

    assert result["children_in_family"].to_list() == [children] * 5


@pytest.mark.parametrize(("option", "children"), [("spouse", 0), ("other", 1)])
def test_a_young_first_year_partner_counts_as_a_child_with_the_role_other(
    option, children
):
    options = options_with(first_year_partner=option)
    people = [
        {"relation_code": 10, "age": 40},
        {"ER30002": 2, "relation_code": 88, "age": 17},
    ]

    result = repair_panel(build(1985, *people, options=options), CONFIG, options)

    assert result["children_in_family"].to_list() == [children] * 2


@pytest.mark.parametrize(("option", "two"), [("spouse", 1), ("other", 0)])
def test_a_first_year_partner_beside_a_spouse(option, two):
    people = [
        {"relation_code": 10},
        {"ER30002": 2, "relation_code": 20},
        {"ER30002": 3, "relation_code": 88},
    ]
    rows = build(1985, *people, options=options_with(first_year_partner=option))

    counts = count_families(rows, families(1985), 1985, CONFIG)

    assert counts["families_with_two_spouses"].to_list() == [two]


def test_no_option_changes_columns_or_types():
    alternative = PsidOptions.model_validate(
        {
            "age": {"birth_year": "latest", "corrected_from": 1},
            "race": {"own_answer": "latest", "latino_answer": "other"},
            "education": {
                "min_answers": "never",
                "grow_before_age": 0,
                "fill_from_age": 0,
                "zero_years": "missing",
            },
            "family": {"first_year_partner": "other", "children_under_age": 30},
            "labor": {
                "max_annual_hours": 5840,
                "full_time_hours": 1,
                "hours_match_share": 0,
            },
        }
    )

    def silver(options: PsidOptions) -> pl.DataFrame:
        waves = [
            build(
                year,
                {"relation_code": 1 if year < 1983 else 10},
                {"ER30002": 2, "relation_code": 2 if year < 1983 else 88},
                options=options,
            )
            for year in (1968, 1985, 1995, 2023)
        ]
        return repair_panel(pl.concat(waves), CONFIG, options)

    assert silver(alternative).schema == silver(OPTIONS).schema
