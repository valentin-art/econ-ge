"""The bronze job shows only check lines (D-134, D-138)."""

from types import SimpleNamespace

import pytest
from click.testing import CliRunner

from src.config.settings import PsidPaths, settings
from src.jobs.parse_psid_bronze import main

# Fits the five columns of V2.
MARKER = "QZJXK"


@pytest.fixture(autouse=True)
def two_files(monkeypatch, tmp_path):
    config = tmp_path / "parsing" / "psid" / "variables.yaml"
    config.parent.mkdir(parents=True)
    config.write_text(
        "files:\n  FAM1968: {variables: [V2]}\n  FAM1969: {variables: [V2]}\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(settings, "parsing_config_root", tmp_path / "parsing")


def invoke(*args):
    result = CliRunner().invoke(main, list(args))
    return result.exit_code, result.stdout, result.stderr


def use_root(monkeypatch, value):
    if value is None:
        monkeypatch.delenv("PSID_ROOT")
    else:
        monkeypatch.setenv("PSID_ROOT", value)
    monkeypatch.setattr(settings, "psid", PsidPaths())


def test_pass_then_unchanged(make_archive):
    make_archive("FAM1968")
    make_archive("FAM1969")

    assert invoke() == (0, "FAM1968 pass\nFAM1969 pass\n", "")
    assert invoke() == (0, "FAM1968 unchanged\nFAM1969 unchanged\n", "")
    assert invoke("--force") == (0, "FAM1968 pass\nFAM1969 pass\n", "")


def test_file_option_is_repeatable(make_archive):
    make_archive("FAM1968")
    make_archive("FAM1969")

    assert invoke("--file", "FAM1969") == (0, "FAM1969 pass\n", "")
    assert invoke("--file", "FAM1969", "--file", "FAM1968")[1] == (
        "FAM1968 pass\nFAM1969 unchanged\n"
    )


def test_unknown_file_stops_before_any_work(psid_root, make_archive):
    make_archive("FAM1968")

    code, out, err = invoke("--file", "FAM1968", "--file", "FAM1900")

    assert code != 0
    assert out == ""
    assert "unknown --file: FAM1900" in err
    assert not (psid_root / "bronze").exists()


def test_bad_value_shows_only_the_check_line(make_archive):
    make_archive("FAM1968", v2=("1", MARKER, "3"))
    make_archive("FAM1969")

    assert invoke() == (1, "FAM1968 numeric V2 fail\nFAM1969 pass\n", "")


def test_corrupt_zip_is_an_unexpected_line(psid_root, make_archive):
    make_archive("FAM1968").write_text(MARKER, encoding="utf-8")
    make_archive("FAM1969")

    code, out, err = invoke()

    first, second = out.splitlines()
    assert first.startswith(
        "FAM1968 unexpected_BadZipFile src.pipelines.psid_bronze_pipeline:"
    )
    assert first.endswith(" fail")
    assert (code, second, err) == (1, "FAM1969 pass", "")


@pytest.mark.parametrize("error", [ValueError, type("Panic", (BaseException,), {})])
def test_unexpected_error_hides_its_message(make_archive, monkeypatch, error):
    def explode(*args):
        raise error(MARKER)

    make_archive("FAM1968")
    make_archive("FAM1969")
    monkeypatch.setattr("src.pipelines.psid_bronze_pipeline.parse_records", explode)

    code, out, err = invoke()

    assert code == 1
    assert len(out.splitlines()) == 2
    assert f"FAM1968 unexpected_{error.__name__} src.pipelines." in out
    assert MARKER not in out + err


def test_place_is_the_deepest_line_of_our_code(make_archive, monkeypatch):
    """The pipeline calls records.py, which fails outside src/: records.py is named."""

    def explode(*args, **kwargs):
        raise ValueError(MARKER)

    make_archive("FAM1968")
    stub = SimpleNamespace(DataFrame=None, Series=explode, String=None)
    monkeypatch.setattr("src.parsers.psid.records.pl", stub)

    out = invoke("--file", "FAM1968")[1]

    assert out.startswith("FAM1968 unexpected_ValueError src.parsers.psid.records:")


def test_damaged_manifest_is_not_quoted(psid_root, make_archive):
    make_archive("FAM1968")
    (psid_root / "bronze").mkdir()
    manifest = psid_root / "bronze" / "_MANIFEST.yaml"
    manifest.write_text(f"a: [{MARKER}\n", encoding="utf-8")

    code, out, err = invoke()

    assert code == 1
    assert out.startswith("psid unexpected_")
    assert out.endswith(" fail\n")
    assert len(out.splitlines()) == 1
    assert MARKER not in out + err
    assert manifest.read_text(encoding="utf-8") == f"a: [{MARKER}\n"


@pytest.mark.parametrize(
    ("value", "rule"),
    [
        (None, "PSID_ROOT is not set"),
        ("", "PSID_ROOT is not set"),
        ("relative/psid", "PSID_ROOT must be an absolute path"),
    ],
)
def test_bad_root_is_an_error(monkeypatch, value, rule):
    use_root(monkeypatch, value)

    assert invoke() == (1, "", f"Error: {rule}\n")


def test_missing_raw_creates_no_folder(psid_root):
    assert invoke() == (1, "", "Error: PSID_ROOT has no raw/ folder\n")
    assert list(psid_root.iterdir()) == []
