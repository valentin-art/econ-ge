"""What the user of a PSID research chooses, `config/cleaning/<name>/pipeline.yaml` (D-163)."""

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from src.config.psid_parsing import UniqueKeyLoader


class _Strict(BaseModel):
    # Strict: `true` or `"2"` must not pass for a whole number.
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class AgeChoices(_Strict):
    corrected_from: int = Field(ge=1)


class EducationChoices(_Strict):
    min_answers: int | Literal["never"]
    grow_before_age: int = Field(ge=0, le=125)
    fill_from_age: int = Field(ge=0, le=125)
    zero_years: Literal["own_answer", "missing"]

    # Before the union, which would give two messages for one bad value.
    @field_validator("min_answers", mode="before")
    @classmethod
    def check_min_answers(cls, value: object) -> object:
        # Two answers are the fewest that can fall; `type` refuses `true`.
        if value == "never" or (type(value) is int and value >= 2):
            return value
        raise ValueError("must be a whole number from 2, or never")

    @model_validator(mode="after")
    def check_ages(self) -> "EducationChoices":
        # A child would get the education of the adult (D-164).
        if self.fill_from_age < self.grow_before_age:
            raise ValueError(
                "fill_from_age must not be below grow_before_age: "
                "raise fill_from_age or lower grow_before_age"
            )
        return self


class PsidChoices(_Strict):
    """No defaults: a research states every choice."""

    age: AgeChoices
    education: EducationChoices


def load_psid_choices(path: Path) -> PsidChoices:
    """Read the choices of one research.

    Raises:
        ValueError: an unknown, missing or repeated key, or a value out of range.
    """
    payload = yaml.load(path.read_text(encoding="utf-8"), Loader=UniqueKeyLoader)
    return PsidChoices.model_validate(payload)
