from pathlib import Path

import pytest
import yaml

from src.config.sources import IPUMSExtractRequest
from src.extractors.ipums.ipums_request import load_extract_request

KM_PATH = Path(__file__).parents[3] / "config" / "cleaning" / "cps" / "extract.yaml"

_VALID = {
    "collection": "cps",
    "samples": ["cps2005_03s", "cps2006_03s"],
    "variables": ["AGE", "SEX"],
}


def _write(tmp_path: Path, **changes) -> Path:
    path = tmp_path / "extract.yaml"
    path.write_text(yaml.safe_dump({**_VALID, **changes}))
    return path


def test_minimal_request_gets_the_defaults(tmp_path: Path) -> None:
    request = load_extract_request(_write(tmp_path, variables=["age", "SEX"]))

    assert request == IPUMSExtractRequest(
        collection="cps",
        samples=("cps2005_03s", "cps2006_03s"),
        variables=("AGE", "SEX"),
        description="",
        data_quality_flags=True,
    )


def test_description_and_flags_are_read(tmp_path: Path) -> None:
    path = _write(tmp_path, description="probe", data_quality_flags=False)

    request = load_extract_request(path)

    assert (request.description, request.data_quality_flags) == ("probe", False)


@pytest.mark.parametrize(
    ("changes", "key"),
    [
        ({"sample": ["cps2005_03s"]}, "sample"),
        ({"collection": ""}, "collection"),
        ({"collection": None}, "collection"),
        ({"description": 1}, "description"),
        ({"data_quality_flags": "false"}, "data_quality_flags"),
        ({"samples": []}, "samples"),
        ({"samples": None}, "samples"),
        ({"variables": "AGE"}, "variables"),
        ({"variables": ["AGE", ""]}, "variables"),
        ({"variables": ["AGE", None]}, "variables"),
        ({"samples": ["cps2005_03s", "cps2005_03s"]}, "samples"),
        ({"variables": ["AGE", "age"]}, "variables"),
        ({"samples": ["cps_03s"]}, "samples"),
        ({"samples": ["cps2006_03s", "cps2006_09s"]}, "samples"),
    ],
)
def test_bad_entry_names_the_file_and_the_key(
    tmp_path: Path, changes: dict, key: str
) -> None:
    path = _write(tmp_path, **changes)

    with pytest.raises(ValueError) as error:
        load_extract_request(path)

    assert str(path) in str(error.value)
    assert f"'{key}'" in str(error.value)


def test_non_mapping_file_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "extract.yaml"
    path.write_text("- AGE\n")

    with pytest.raises(ValueError, match="must be a mapping"):
        load_extract_request(path)


def test_km_request_has_64_march_samples_and_37_variables() -> None:
    request = load_extract_request(KM_PATH)

    assert request.collection == "cps"
    assert request.samples == tuple(f"cps{year}_03s" for year in range(1962, 2026))
    assert len(request.variables) == 37
    assert "HFLAG" not in request.variables
    # ACTNLFLY plus the D-59 annual-wage components
    assert {"ACTNLFLY", "INCLONGJ", "OINCWAGE", "SRCEARN"} <= set(request.variables)


def test_inequality_request_is_the_km_one_plus_four_variables() -> None:
    km = load_extract_request(KM_PATH)
    request = load_extract_request(KM_PATH.parents[1] / "inequality" / "extract.yaml")

    assert request.collection == km.collection
    assert request.samples == km.samples
    assert set(km.variables) <= set(request.variables)
    assert set(request.variables) - set(km.variables) == {
        "HSEQ",
        "LINENO",
        "OCC90LY",
        "OCC10LY",
    }
    assert len(request.variables) == 41
