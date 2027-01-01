"""The choices of a PSID research (D-163). The shipped values are pinned here only."""

import re
from copy import deepcopy
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from src.config.psid_choices import load_psid_choices
from tests.unit.psid.default_choices import DEFAULT_CHOICES

ROOT = Path(__file__).resolve().parents[3]
SHIPPED = ROOT / "config" / "cleaning" / "psid" / "pipeline.yaml"


def load(tmp_path: Path, text: str):
    path = tmp_path / "pipeline.yaml"
    path.write_text(text, encoding="utf-8")
    return load_psid_choices(path)


def test_the_shipped_choices():
    assert load_psid_choices(SHIPPED).model_dump() == DEFAULT_CHOICES


def test_the_lowest_allowed_values(tmp_path):
    education = {
        "min_answers": 2,
        "grow_before_age": 0,
        "fill_from_age": 0,
        "zero_years": "missing",
    }
    payload = {"age": {"corrected_from": 1}, "education": education}

    assert load(tmp_path, yaml.safe_dump(payload)).model_dump() == payload


@pytest.mark.parametrize(
    ("group", "key", "value"),
    [
        ("age", "corrected_from", 0),
        ("age", "corrected_from", 1.5),
        ("age", "corrected_from", True),
        ("education", "min_answers", 1),
        ("education", "min_answers", "3"),
        ("education", "grow_before_age", -1),
        ("education", "grow_before_age", 126),
        ("education", "fill_from_age", 126),
        ("education", "zero_years", "QZJXK"),
        ("age", "unknown_key", 1),
    ],
)
def test_a_bad_choice_names_the_key(tmp_path, group, key, value):
    payload = deepcopy(DEFAULT_CHOICES)
    payload[group][key] = value

    with pytest.raises(ValueError, match=re.escape(f"{group}.{key}")):
        load(tmp_path, yaml.safe_dump(payload))


@pytest.mark.parametrize("value", ["never", 4])
def test_min_answers_takes_never_or_a_number(tmp_path, value):
    payload = deepcopy(DEFAULT_CHOICES)
    payload["education"]["min_answers"] = value

    assert load(tmp_path, yaml.safe_dump(payload)).education.min_answers == value


@pytest.mark.parametrize("value", [1, True, "3", 2.5, "QZJXK", None, [3]])
def test_a_bad_min_answers_gives_one_message(tmp_path, value):
    payload = deepcopy(DEFAULT_CHOICES)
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
    payload = deepcopy(DEFAULT_CHOICES)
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
        ("age", "corrected_from"),
        ("education", "min_answers"),
        ("education", "grow_before_age"),
        ("education", "fill_from_age"),
        ("education", "zero_years"),
    ],
)
def test_every_key_is_required(tmp_path, group, key):
    payload = deepcopy(DEFAULT_CHOICES)
    del payload[group][key]

    with pytest.raises(ValueError, match=re.escape(f"{group}.{key}")):
        load(tmp_path, yaml.safe_dump(payload))


def test_a_key_written_twice_is_refused(tmp_path):
    text = yaml.safe_dump(DEFAULT_CHOICES) + "age: {corrected_from: 3}\n"

    with pytest.raises(ValueError, match="duplicate keys"):
        load(tmp_path, text)
