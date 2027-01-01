"""The bronze variables of each PSID file, `config/parsing/psid/variables.yaml` (D-136, D-137)."""

from collections import Counter
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator


class FileVariables(BaseModel):
    """The variables bronze keeps from one file; `decimals` names those read as `Float64`."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    variables: tuple[str, ...] = Field(min_length=1)
    decimals: tuple[str, ...] = Field(default=(), min_length=1)

    @model_validator(mode="after")
    def check_names(self) -> "FileVariables":
        for names in (self.variables, self.decimals):
            duplicates = sorted(n for n, count in Counter(names).items() if count > 1)
            if duplicates:
                raise ValueError(f"duplicate names: {duplicates}")
        stray = sorted(set(self.decimals) - set(self.variables))
        if stray:
            raise ValueError(f"decimals not listed in variables: {stray}")
        return self


class _Config(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    files: dict[str, FileVariables] = Field(min_length=1)


class DuplicateKeys(ValueError):
    """Its text names only keys, so a job may print it (D-162)."""


class UniqueKeyLoader(yaml.SafeLoader):
    # PyYAML keeps the last of two equal keys, which would drop an entry unseen.
    def construct_mapping(self, node, deep=False):
        keys = Counter(key.value for key, _ in node.value)
        duplicates = sorted(key for key, count in keys.items() if count > 1)
        if duplicates:
            raise DuplicateKeys(f"duplicate keys: {duplicates}")
        return super().construct_mapping(node, deep)


def load_psid_variables(path: Path) -> dict[str, FileVariables]:
    """Read the variable lists, keyed by file name.

    Raises:
        ValueError: an empty list, a duplicate, an unknown key or a stray decimal.
    """
    payload = yaml.load(path.read_text(encoding="utf-8"), Loader=UniqueKeyLoader)
    return _Config.model_validate(payload).files
