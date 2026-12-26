"""The IPUMS extract request of a research, read from its extract.yaml (D-96)."""

from collections import Counter
from pathlib import Path

import yaml

from src.config.sources import IPUMSExtractRequest
from src.extractors.ipums.ipums_coverage import parse_sample_year

_KEYS = {"collection", "samples", "variables", "description", "data_quality_flags"}


def load_extract_request(path: Path) -> IPUMSExtractRequest:
    """Read an extract.yaml; variable names are upper-cased.

    Raises:
        ValueError: an unknown key, an empty, repeated or mistyped entry, a
            sample without a year, or two samples of one year. The message
            names the file and the key.
    """
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"{path}: must be a mapping")
    if unknown := sorted(set(raw) - _KEYS, key=str):
        raise ValueError(f"{path}: unknown key(s) {unknown}")

    collection = raw.get("collection")
    if not isinstance(collection, str) or not collection:
        raise ValueError(f"{path}: 'collection' must be a non-empty string")
    description = raw.get("description", "")
    if not isinstance(description, str):
        raise ValueError(f"{path}: 'description' must be a string")
    flags = raw.get("data_quality_flags", True)
    if not isinstance(flags, bool):
        raise ValueError(f"{path}: 'data_quality_flags' must be true or false")

    samples = _names(path, raw, "samples")
    variables = [name.upper() for name in _names(path, raw, "variables")]
    _reject_repeats(path, "samples", samples)
    _reject_repeats(path, "variables", variables)

    years = [parse_sample_year(sample) for sample in samples]
    if undated := [s for s, year in zip(samples, years) if year is None]:
        raise ValueError(f"{path}: 'samples' without a year: {undated}")
    dated = [year for year in years if year is not None]
    if shared := sorted(year for year, n in Counter(dated).items() if n > 1):
        raise ValueError(f"{path}: 'samples' has two samples of one year: {shared}")

    return IPUMSExtractRequest(
        collection=collection,
        samples=tuple(samples),
        variables=tuple(variables),
        description=description,
        data_quality_flags=flags,
    )


def _names(path: Path, raw: dict, key: str) -> list[str]:
    names = raw.get(key)
    if not isinstance(names, list) or not names:
        raise ValueError(f"{path}: '{key}' must be a non-empty list")
    if not all(isinstance(name, str) and name for name in names):
        raise ValueError(f"{path}: '{key}' has an empty or non-text entry")
    return names


def _reject_repeats(path: Path, key: str, names: list[str]) -> None:
    if repeated := sorted(name for name, n in Counter(names).items() if n > 1):
        raise ValueError(f"{path}: '{key}' repeats {repeated}")
