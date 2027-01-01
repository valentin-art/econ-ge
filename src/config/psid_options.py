"""The options of a PSID research, `config/cleaning/<name>/pipeline.yaml` (D-163)."""

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from src.config.psid_parsing import UniqueKeyLoader


class _Strict(BaseModel):
    # Strict: `true` or `"2"` must not pass for a whole number.
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class AgeOptions(_Strict):
    birth_year: Literal["most_frequent", "latest"]
    corrected_from: int = Field(ge=1)


class RaceOptions(_Strict):
    own_answer: Literal["most_frequent", "latest"]
    latino_answer: Literal["only_without_another", "other"]


class EducationOptions(_Strict):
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
    def check_ages(self) -> "EducationOptions":
        # A child would get the education of the adult (D-164).
        if self.fill_from_age < self.grow_before_age:
            raise ValueError(
                "fill_from_age must not be below grow_before_age: "
                "raise fill_from_age or lower grow_before_age"
            )
        return self


class FamilyOptions(_Strict):
    first_year_partner: Literal["spouse", "other"]
    children_under_age: int = Field(ge=1, le=30)


class LaborOptions(_Strict):
    # 5840 is the top of the codebooks since 1980, 8760 the hours of a year (D-165).
    max_annual_hours: int = Field(ge=5840, le=8760)
    # Annual hours from which `full_time_year` is true (D-168).
    full_time_hours: int = Field(ge=1, le=5840)
    # Share of persons whose hour parts give the PSID total, below which the job warns.
    hours_match_share: float = Field(ge=0, le=1)


class PsidOptions(_Strict):
    """No defaults: a research states every option."""

    age: AgeOptions
    race: RaceOptions
    education: EducationOptions
    family: FamilyOptions
    labor: LaborOptions


def load_psid_options(path: Path) -> PsidOptions:
    """Read the options of one research.

    Raises:
        ValueError: an unknown, missing or repeated key, or a value out of range.
    """
    payload = yaml.load(path.read_text(encoding="utf-8"), Loader=UniqueKeyLoader)
    return PsidOptions.model_validate(payload)
