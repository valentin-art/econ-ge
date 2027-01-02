"""The options of a PSID research (D-163). The shipped values are pinned here only."""

import re
from copy import deepcopy
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from src.config.psid_options import load_psid_options
from tests.unit.psid.default_options import DEFAULT_OPTIONS

ROOT = Path(__file__).resolve().parents[3]
SHIPPED = ROOT / "config" / "cleaning" / "psid" / "pipeline.yaml"


def load(tmp_path: Path, text: str):
    path = tmp_path / "pipeline.yaml"
    path.write_text(text, encoding="utf-8")
    return load_psid_options(path)


def test_the_shipped_options():
    assert load_psid_options(SHIPPED).model_dump() == DEFAULT_OPTIONS


def test_the_lowest_allowed_values(tmp_path):
    education = {
        "min_answers": 2,
        "grow_before_age": 0,
        "fill_from_age": 0,
        "zero_years": "missing",
    }
    payload = {
        "age": {"birth_year": "latest", "corrected_from": 1},
        "race": {"own_answer": "latest", "latino_answer": "other"},
        "education": education,
        "family": {"first_year_partner": "other", "children_under_age": 1},
        "labor": {
            "max_annual_hours": 5840,
            "full_time_hours": 1,
            "hours_match_share": 0,
        },
    }

    assert load(tmp_path, yaml.safe_dump(payload)).model_dump() == payload


@pytest.mark.parametrize(
    ("group", "key", "value"),
    [
        ("age", "corrected_from", 0),
        ("age", "corrected_from", 1.5),
        ("age", "corrected_from", True),
        ("age", "birth_year", "QZJXK"),
        ("race", "own_answer", "QZJXK"),
        ("race", "latino_answer", "QZJXK"),
        ("education", "min_answers", 1),
        ("education", "min_answers", "3"),
        ("education", "grow_before_age", -1),
        ("education", "grow_before_age", 126),
        ("education", "fill_from_age", 126),
        ("education", "zero_years", "QZJXK"),
        ("family", "first_year_partner", "QZJXK"),
        ("family", "children_under_age", 0),
        ("family", "children_under_age", 31),
        ("family", "children_under_age", "18"),
        ("age", "unknown_key", 1),
        ("labor", "max_annual_hours", 5839),
        ("labor", "max_annual_hours", 8761),
        ("labor", "max_annual_hours", "8760"),
        ("labor", "full_time_hours", 0),
        ("labor", "full_time_hours", 5841),
        ("labor", "full_time_hours", 1820.5),
        ("labor", "hours_match_share", -0.01),
        ("labor", "hours_match_share", 1.01),
        ("labor", "hours_match_share", "0.95"),
    ],
)
def test_a_bad_option_names_the_key(tmp_path, group, key, value):
    payload = deepcopy(DEFAULT_OPTIONS)
    payload[group][key] = value

    with pytest.raises(ValueError, match=re.escape(f"{group}.{key}")):
        load(tmp_path, yaml.safe_dump(payload))


@pytest.mark.parametrize("value", ["never", 4])
def test_min_answers_takes_never_or_a_number(tmp_path, value):
    payload = deepcopy(DEFAULT_OPTIONS)
    payload["education"]["min_answers"] = value

    assert load(tmp_path, yaml.safe_dump(payload)).education.min_answers == value


@pytest.mark.parametrize("value", [1, True, "3", 2.5, "QZJXK", None, [3]])
def test_a_bad_min_answers_gives_one_message(tmp_path, value):
    payload = deepcopy(DEFAULT_OPTIONS)
    payload["education"]["min_answers"] = value

    with pytest.raises(ValidationError) as error:
        load(tmp_path, yaml.safe_dump(payload))

    assert [(found["loc"], found["msg"]) for found in error.value.errors()] == [
        (
            ("education", "min_answers"),
            "Value error, must be a whole number from 2, or never",
        )
    ]


def test_filling_must_not_start_before_growth_ends(tmp_path):
    payload = deepcopy(DEFAULT_OPTIONS)
    payload["education"]["fill_from_age"] = 24

    message = (
        "fill_from_age must not be below grow_before_age: "
        "raise fill_from_age or lower grow_before_age"
    )
    with pytest.raises(ValueError, match=message):
        load(tmp_path, yaml.safe_dump(payload))


@pytest.mark.parametrize(
    ("group", "key"),
    [
        ("age", "birth_year"),
        ("age", "corrected_from"),
        ("race", "own_answer"),
        ("race", "latino_answer"),
        ("education", "min_answers"),
        ("education", "grow_before_age"),
        ("education", "fill_from_age"),
        ("education", "zero_years"),
        ("family", "first_year_partner"),
        ("family", "children_under_age"),
        ("labor", "max_annual_hours"),
        ("labor", "full_time_hours"),
        ("labor", "hours_match_share"),
    ],
)
def test_every_key_is_required(tmp_path, group, key):
    payload = deepcopy(DEFAULT_OPTIONS)
    del payload[group][key]

    with pytest.raises(ValueError, match=re.escape(f"{group}.{key}")):
        load(tmp_path, yaml.safe_dump(payload))


def test_the_highest_age_limit_of_children(tmp_path):
    payload = deepcopy(DEFAULT_OPTIONS)
    payload["family"]["children_under_age"] = 30

    assert load(tmp_path, yaml.safe_dump(payload)).family.children_under_age == 30


def test_the_highest_full_time_limit(tmp_path):
    payload = deepcopy(DEFAULT_OPTIONS)
    payload["labor"]["full_time_hours"] = 5840

    assert load(tmp_path, yaml.safe_dump(payload)).labor.full_time_hours == 5840


@pytest.mark.parametrize("share", [0, 1])
def test_the_ends_of_the_matching_share(tmp_path, share):
    payload = deepcopy(DEFAULT_OPTIONS)
    payload["labor"]["hours_match_share"] = share

    assert load(tmp_path, yaml.safe_dump(payload)).labor.hours_match_share == share


@pytest.mark.parametrize("group", ["race", "family", "labor"])
def test_a_missing_group_is_named(tmp_path, group):
    payload = deepcopy(DEFAULT_OPTIONS)
    del payload[group]

    with pytest.raises(ValidationError) as error:
        load(tmp_path, yaml.safe_dump(payload))

    assert [found["loc"] for found in error.value.errors()] == [(group,)]


def test_a_key_written_twice_is_refused(tmp_path):
    text = yaml.safe_dump(DEFAULT_OPTIONS) + "age: {corrected_from: 3}\n"

    with pytest.raises(ValueError, match="duplicate keys"):
        load(tmp_path, text)
