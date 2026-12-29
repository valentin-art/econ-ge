"""The PSID panel names, samples and roles, `config/cleaning/psid/panel.yaml` (D-21, D-143)."""

from collections import Counter
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.config.psid_parsing import UniqueKeyLoader

SURVEY_YEARS = (*range(1968, 1998), *range(1999, 2024, 2))
# The only gaps: 1968 has no sequence number and the cross-section weight starts in 1997.
_FIRST_WAVE = {"sequence_number": 1969, "weight_cross": 1997}


def _check_unique(what: str, items: list) -> None:
    duplicates = sorted(item for item, count in Counter(items).items() if count > 1)
    if duplicates:
        raise ValueError(f"duplicate {what}: {duplicates}")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class WaveVariables(_Strict):
    """Per silver name, survey year -> variable. `family_number` is in the family file."""

    family_file: dict[int, str]
    family_number: dict[int, str]
    family_id: dict[int, str]
    sequence_number: dict[int, str]
    relation_code: dict[int, str]
    weight_long: dict[int, str]
    weight_cross: dict[int, str]

    @model_validator(mode="after")
    def check_waves(self) -> "WaveVariables":
        for name, by_year in self:
            first = _FIRST_WAVE.get(name, SURVEY_YEARS[0])
            expected = {year for year in SURVEY_YEARS if year >= first}
            missing = sorted(expected - set(by_year))
            extra = sorted(set(by_year) - expected)
            if missing or extra:
                raise ValueError(f"{name}: missing waves {missing}, extra {extra}")
        _check_unique("names", [v for _, by_year in self for v in by_year.values()])
        return self


class PersonVariables(_Strict):
    """The individual file variables that do not change between waves."""

    ER30001: str
    ER30002: str
    ER32006: str
    stratum: str
    cluster: str

    @model_validator(mode="after")
    def check_names(self) -> "PersonVariables":
        _check_unique("names", [name for _, name in self])
        return self


class RoleBand(_Strict):
    """The relation codes of the waves `first` to `last` (D-142)."""

    first: int
    last: int
    reference_person: tuple[int, ...] = Field(min_length=1)
    spouse: tuple[int, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def check_band(self) -> "RoleBand":
        if self.first > self.last:
            raise ValueError(f"band ends before it starts: {self.first}")
        _check_unique("codes", [*self.reference_person, *self.spouse])
        return self


Sample = Literal["src", "seo", "immigrant_1997", "immigrant_2017", "latino"]


class PsidPanelConfig(_Strict):
    """The whole table; `samples` holds the first and last `ER30001` of each (D-139)."""

    waves: WaveVariables
    person: PersonVariables
    samples: dict[Sample, tuple[int, int]] = Field(min_length=5)
    roles: tuple[RoleBand, ...]

    @model_validator(mode="after")
    def check_ranges(self) -> "PsidPanelConfig":
        previous = 0
        for low, high in sorted(self.samples.values()):
            if not previous < low <= high:
                raise ValueError(f"empty or overlapping sample range at {low}")
            previous = high
        for year in SURVEY_YEARS:
            bands = sum(band.first <= year <= band.last for band in self.roles)
            if bands != 1:
                raise ValueError(f"wave {year} has {bands} role bands")
        return self

    def role_band(self, year: int) -> RoleBand:
        return next(band for band in self.roles if band.first <= year <= band.last)


def load_psid_panel(path: Path) -> PsidPanelConfig:
    """Read the panel table.

    Raises:
        ValueError: an unknown key, a duplicate, a gap or overlapping ranges.
    """
    payload = yaml.load(path.read_text(encoding="utf-8"), Loader=UniqueKeyLoader)
    return PsidPanelConfig.model_validate(payload)
