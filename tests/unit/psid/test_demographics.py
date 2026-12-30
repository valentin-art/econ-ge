"""Age and sex from their source codes (psid-demographics.md, "Age"; EP-96)."""

import polars as pl
import pytest

from src.cleaning.psid_demographics import add_age, add_sex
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
