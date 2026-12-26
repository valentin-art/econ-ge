from pathlib import Path

import pytest
import structlog
import yaml
from click.testing import CliRunner

from src.config.settings import settings
from src.extractors.base import build_extraction_record
from src.extractors.ipums import ipums_api
from src.extractors.ipums.ipums_request import load_extract_request
from src.extractors.manifest import append_to_manifest
from src.jobs import extract_ipums
from src.jobs.extract_ipums import main
from src.pipelines import ipums_extract_pipeline

KM_CONFIG_ROOT = Path(__file__).parents[3] / "config" / "cleaning"


@pytest.fixture(autouse=True)
def _keep_structlog_config(monkeypatch: pytest.MonkeyPatch) -> None:
    # configure_logging caches loggers, which blinds capture_logs in later tests;
    # an earlier job test may have configured it already, hence the reset.
    monkeypatch.setattr(extract_ipums, "configure_logging", structlog.reset_defaults)
    structlog.reset_defaults()


@pytest.fixture
def research(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Data and config roots in tmp_path; no API key, and no client may be built."""
    monkeypatch.setattr(settings.paths, "root", tmp_path / "data")
    monkeypatch.setattr(settings, "cleaning_config_root", tmp_path / "cleaning")
    monkeypatch.setattr(settings, "ipums_api_key", "")

    def _forbidden(*args, **kwargs):
        raise AssertionError("the IPUMS client must not be built")

    monkeypatch.setattr(ipums_extract_pipeline, "IPUMSExtractor", _forbidden)
    monkeypatch.setattr(ipums_api, "IpumsApiClient", _forbidden)
    return tmp_path


def _config(root: Path, samples: list[str], variables: list[str]) -> None:
    path = root / "cleaning" / "probe" / "extract.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        yaml.safe_dump(
            {"collection": "cps", "samples": samples, "variables": variables}
        )
    )


def _on_disk(root: Path, number: int, samples: list[str], variables: list[str]) -> None:
    collection_dir = root / "data" / "raw" / "ipums" / "cps"
    collection_dir.mkdir(parents=True, exist_ok=True)
    data = collection_dir / f"{number}.dat.gz"
    ddi = collection_dir / f"{number}.xml"
    data.touch()
    ddi.touch()
    append_to_manifest(
        collection_dir,
        build_extraction_record(
            source="ipums_api",
            extraction_id=f"cps_{number:05d}",
            file_path=data,
            metadata={
                "samples": samples,
                "variables": variables,
                "delivered_variables": variables,
                "ddi_path": str(ddi),
            },
        ),
    )


def _run(*args: str):
    return CliRunner().invoke(main, list(args))


def test_full_coverage_plans_nothing(research: Path) -> None:
    _config(research, ["cps2006_03s"], ["AGE", "SEX"])
    _on_disk(research, 1, ["cps2006_03s"], ["AGE", "SEX"])

    result = _run("--config", "probe")

    assert result.exit_code == 0, result.output
    assert "0 of 1 sample(s)" in result.output
    assert "--submit" not in result.output


def test_full_coverage_with_submit_builds_no_client(research: Path) -> None:
    _config(research, ["cps2006_03s"], ["AGE"])
    _on_disk(research, 1, ["cps2006_03s"], ["AGE"])

    # the fixture leaves no API key, and its client raises when built
    result = _run("--config", "probe", "--submit")

    assert result.exit_code == 0, result.output
    assert "downloaded" not in result.output


def test_plan_lists_what_each_sample_lacks(research: Path) -> None:
    _config(research, ["cps2005_03s", "cps2006_03s"], ["AGE", "SEX"])
    _on_disk(research, 1, ["cps2006_03s"], ["AGE"])

    result = _run("--config", "probe")

    assert result.exit_code == 0, result.output
    assert "cps2005_03s: new, all 2 variables" in result.output
    assert "cps2006_03s: add SEX\n" in result.output


def test_new_variable_is_one_delta(research: Path) -> None:
    _config(research, ["cps2006_03s"], ["AGE", "SEX"])
    _on_disk(research, 1, ["cps2006_03s"], ["AGE"])

    missing = ipums_extract_pipeline.plan_ipums_extract(
        load_extract_request(research / "cleaning" / "probe" / "extract.yaml"),
        research / "data" / "raw" / "ipums",
    )

    assert list(missing) == ["cps2006_03s"]
    assert missing["cps2006_03s"].request_kind == "variable_delta"
    assert missing["cps2006_03s"].variables == ("SEX",)


@pytest.mark.parametrize("flags", [[], ["--submit"]])
def test_second_sample_of_a_covered_year_is_refused(
    research: Path, flags: list[str]
) -> None:
    _config(research, ["cps2006_09s"], ["AGE"])
    _on_disk(research, 1, ["cps2006_03s"], ["AGE"])

    result = _run("--config", "probe", *flags)

    assert result.exit_code == 1
    assert "cps2006_09s is refused" in result.output
    assert "2006 from cps2006_03s" in result.output


def test_km_plan_is_empty_beside_an_extra_2006_sample(research: Path) -> None:
    request = load_extract_request(KM_CONFIG_ROOT / "cps" / "extract.yaml")
    _on_disk(research, 1, list(request.samples), list(request.variables))
    _on_disk(research, 2, ["cps2006_09s"], ["AGE", "SEX"])

    raw_dir = research / "data" / "raw" / "ipums"

    assert ipums_extract_pipeline.plan_ipums_extract(request, raw_dir) == {}


def test_without_submit_nothing_is_built_or_written(research: Path) -> None:
    _config(research, ["cps2006_03s"], ["AGE"])

    result = _run("--config", "probe")

    # the fixture's client raises when built
    assert result.exit_code == 0, result.output
    assert "pass --submit" in result.output
    assert not (research / "data").exists()


def test_submit_hands_the_request_to_the_incremental_extractor(
    research: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[dict] = []

    class _FakeExtractor:
        def __init__(self, api_key: str) -> None:
            pass

        def extract_incremental(self, **kwargs):
            calls.append(kwargs)
            return []

    monkeypatch.setattr(ipums_extract_pipeline, "IPUMSExtractor", _FakeExtractor)
    monkeypatch.setattr(
        settings, "ipums_api_key", "fake-key"
    )  # pragma: allowlist secret
    _config(research, ["cps2006_03s"], ["AGE"])

    result = _run("--config", "probe", "--submit")

    assert result.exit_code == 0, result.output
    assert [(c["samples"], c["variables"]) for c in calls] == [
        (("cps2006_03s",), ("AGE",))
    ]
    assert "fake-key" not in result.output


def test_unknown_config_lists_the_valid_names(research: Path) -> None:
    _config(research, ["cps2006_03s"], ["AGE"])
    (research / "cleaning" / "crosswalks").mkdir()

    result = _run("--config", "nope")

    assert result.exit_code == 1
    assert "unknown config 'nope'; available: ['probe']" in result.output
