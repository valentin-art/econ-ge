"""The bronze job shows only check lines (D-134, D-138)."""

import zlib
from pathlib import Path
from types import SimpleNamespace

import pytest
from click.testing import CliRunner

from src.config.settings import PsidPaths, settings
from src.jobs.parse_psid_bronze import main
from tests.unit.psid.conftest import with_advice

# Fits the five columns of V2.
MARKER = "QZJXK"
CLOSING = (
    "some files failed; an earlier version of them, if any, may still be in bronze/\n"
)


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
    assert err.endswith(
        "Error: unknown --file: FAM1900\nWhat to do: Use a name from "
        "config/parsing/psid/variables.yaml, such as FAM1968, FAM1994ER or "
        "IND2023ER.\n"
    )
    assert not (psid_root / "bronze").exists()


def test_bad_value_shows_only_the_check_line(make_archive):
    make_archive("FAM1968", v2=("1", MARKER, "3"))
    make_archive("FAM1969")

    line = with_advice("FAM1968 numeric V2 fail", "numeric")
    assert invoke() == (1, f"{line}\nFAM1969 pass\n{CLOSING}", "")


def test_a_text_file_named_zip_is_not_a_readable_archive(make_archive):
    make_archive("FAM1968").write_text(MARKER, encoding="utf-8")
    make_archive("FAM1969")

    line = with_advice("FAM1968 archive_readable fail", "archive_readable")
    assert invoke() == (1, f"{line}\nFAM1969 pass\n{CLOSING}", "")


@pytest.mark.parametrize("error", [zlib.error, EOFError])
def test_a_cut_off_archive_is_not_readable(make_archive, monkeypatch, error):
    def explode(*args):
        raise error(MARKER)

    make_archive("FAM1968")
    monkeypatch.setattr("src.pipelines.psid_bronze_pipeline.parse_records", explode)

    line = with_advice("FAM1968 archive_readable fail", "archive_readable")
    assert invoke("--file", "FAM1968") == (1, f"{line}\n{CLOSING}", "")


@pytest.mark.parametrize(
    ("error", "check"),
    [
        (ValueError, "unexpected"),
        (type("Panic", (BaseException,), {}), "unexpected"),
        (OSError, "disk_access"),
    ],
)
def test_unexpected_error_hides_its_message(make_archive, monkeypatch, error, check):
    def explode(*args):
        raise error(MARKER)

    make_archive("FAM1968")
    make_archive("FAM1969")
    monkeypatch.setattr("src.pipelines.psid_bronze_pipeline.parse_records", explode)

    code, out, err = invoke()

    first, *advice, second, closing = out.splitlines()
    assert code == 1
    assert first.startswith(f"FAM1968 unexpected_{error.__name__} src.pipelines.")
    assert "\n".join([first, *advice]) == with_advice(first, check)
    # The second file fails the same way and is not explained again.
    assert second.startswith(f"FAM1969 unexpected_{error.__name__} src.pipelines.")
    assert closing + "\n" == CLOSING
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

    first = out.splitlines()[0]
    assert code == 1
    assert first.startswith("psid unexpected_")
    assert first.endswith(" fail")
    # No file failed, so there is no closing line.
    assert out == with_advice(first, "unexpected") + "\n"
    assert MARKER not in out + err
    assert manifest.read_text(encoding="utf-8") == f"a: [{MARKER}\n"


NOT_SET = (
    "Error: PSID_ROOT is not set\nWhat to do: Write the full path of your PSID folder "
    "as PSID_ROOT in the file .env; .env.example shows how.\n"
)


@pytest.mark.parametrize(
    ("value", "message"),
    [
        (None, NOT_SET),
        ("", NOT_SET),
        (
            "relative/psid",
            "Error: PSID_ROOT must be an absolute path\nWhat to do: Write the full "
            "path, starting with /, in the file .env.\n",
        ),
        (
            str(Path(__file__).resolve().parents[3] / "psid"),
            "Error: PSID_ROOT must be outside the repository\nWhat to do: Move the "
            "PSID folder out of the project and correct PSID_ROOT in the file .env.\n",
        ),
    ],
)
def test_bad_root_is_an_error(monkeypatch, value, message):
    use_root(monkeypatch, value)

    assert invoke() == (1, "", message)


def test_missing_raw_creates_no_folder(psid_root):
    assert invoke() == (
        1,
        "",
        "Error: PSID_ROOT has no raw/ folder\nWhat to do: Open the PSID container. If "
        "it is open, check PSID_ROOT, or make the folder raw/ and put the PSID archives "
        "there.\n",
    )
    assert list(psid_root.iterdir()) == []
