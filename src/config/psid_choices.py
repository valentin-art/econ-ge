"""What the user of a PSID research chooses, `config/cleaning/<name>/pipeline.yaml` (D-163)."""

from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field

from src.config.psid_parsing import UniqueKeyLoader


class _Strict(BaseModel):
    # Strict: `true` or `"2"` must not pass for a whole number.
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class AgeChoices(_Strict):
    corrected_from: int = Field(ge=1)


class EducationChoices(_Strict):
    # Two answers are the fewest that can fall.
    min_answers: int = Field(ge=2)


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
