"""Age, sex and education from their source codes (psid-demographics.md; D-149; EP-96)."""

import polars as pl
import pytest

from src.cleaning.psid_demographics import add_age, add_educ, add_sex, group_of_years
from src.cleaning.psid_panel import build_wave
from src.parsers.psid.checks import PsidCheckError
from src.schemas.silver.psid_silver import validate_psid_silver
from tests.unit.psid.test_panel import CONFIG, bronze, build, families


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

    assert result.to_dicts() == [{"age": age, "_prov_age_missing": missing}]
    assert result.schema["age"] == pl.Int64


@pytest.mark.parametrize(
    ("code", "sex", "missing"),
    [(0, None, True), (1, 1, False), (2, 2, False), (9, None, True)],
)
def test_sex_of_a_code(code, sex, missing):
    result = add_sex(pl.DataFrame({"sex": [code]}), True)

    assert result.to_dicts() == [{"sex": sex, "_prov_sex_missing": missing}]
    assert result.schema["sex"] == pl.Int8


@pytest.mark.parametrize(("add", "name"), [(add_age, "age"), (add_sex, "sex")])
def test_a_wave_without_the_variable_is_not_missing(add, name):
    frame = pl.DataFrame({name: [None, None]}, schema={name: pl.Int64})

    result = add(frame, False)

    assert result[name].to_list() == [None, None]
    assert result[f"_prov_{name}_missing"].to_list() == [False, False]


def test_the_wave_keeps_every_row_and_its_key():
    people = [
        {"ER30002": 1, "age": 0, "sex": 9},
        {"ER30002": 2, "age": 999, "sex": 1, "relation_code": 30},
    ]

    result = build(1983, *people)

    assert result["person_id"].to_list() == [17001, 17002]
    assert result["age"].to_list() == [None, None]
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

    result = build_wave(1983, bronze(1983, {}), families(1983), config)

    assert result["age"].to_list() == [None]
    assert result.schema["age"] == pl.Int64
    assert result["_prov_age_missing"].to_list() == [False]


@pytest.mark.parametrize(
    ("column", "value"), [("age", 0), ("age", 126), ("sex", 0), ("sex", 3)]
)
def test_the_schema_refuses_a_value_out_of_range(column, value):
    frame = build(1983, {})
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
            "educ_years": years,
            "educ_group": group,
            "educ_scheme": "psid_years_educ4",
            "_prov_educ_years_missing": missing,
        }
    ]
    assert result.schema["educ_years"] == pl.Float64
    assert result.schema["educ_group"] == pl.Int8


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
            "educ_years": None,
            "educ_group": None,
            "educ_scheme": "psid_years_educ4",
            "_prov_educ_years_missing": False,
        }
    ]
    assert result.schema == build(1983, {}).schema


def test_the_wave_keeps_the_code_behind_missing_years():
    people = [{"ER30002": 1, "educ_code": 99}, {"ER30002": 2, "relation_code": 30}]

    result = build(1983, *people)

    assert result["educ_code"].to_list() == [99, 14]
    assert result["educ_years"].to_list() == [None, 14.0]
    assert result["_prov_educ_years_missing"].to_list() == [True, False]


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("educ_years", -1.0),
        ("educ_years", 18.0),
        ("educ_group", 0),
        ("educ_group", 5),
        ("educ_scheme", None),
    ],
)
def test_the_schema_refuses_bad_education(column, value):
    frame = build(1983, {})
    changed = frame.with_columns(pl.lit(value, frame.schema[column]).alias(column))

    with pytest.raises(PsidCheckError) as error:
        validate_psid_silver(changed, "1983")

    assert (error.value.check, error.value.variable) == ("schema", column)


def test_the_schema_allows_zero_years():
    frame = build(1983, {}).with_columns(educ_years=pl.lit(0.0))

    assert validate_psid_silver(frame, "1983").height == 1
