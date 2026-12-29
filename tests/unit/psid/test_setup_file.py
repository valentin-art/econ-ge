from pathlib import Path

import pytest

from src.parsers.psid.checks import PsidCheckError
from src.parsers.psid.setup_file import SetupVariable, parse_setup

SETUP_DIR = Path(__file__).resolve().parents[3] / "docs" / "psid" / "setup"


@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_layout_of_four_variables(setup_text, newline):
    layout = parse_setup(setup_text().replace("\n", newline), "FAM1968")

    assert layout.file == "FAM1968"
    assert layout.rows == 3
    assert layout.ascii_file_date == "December 5, 2013"
    assert layout.record_length == 11
    assert layout.variables == (
        SetupVariable("V1", 1, 1, False, "LABEL OF V1"),
        SetupVariable("V2", 2, 6, False, "LABEL OF V2"),
        SetupVariable("V197_A", 7, 9, False, "LABEL OF V197_A"),
        SetupVariable("V9", 10, 11, True, "LABEL OF V9"),
    )


@pytest.mark.parametrize(
    ("old", "new", "check"),
    [
        ("   Rows", "   Lines", "setup_syntax"),
        ("   Columns", "   Cols", "setup_syntax"),
        ("ASCII File Date", "File Date", "setup_syntax"),
        ("infix", "input", "setup_syntax"),
        ("using", "from", "setup_syntax"),
        ("long V2", "int V2", "setup_syntax"),
        ("FAM1968.txt", "FAM1969.txt", "setup_identity"),
        ("Columns         : 4", "Columns         : 5", "setup_columns"),
        ('label variable  V9      "LABEL OF V9" ;', "", "setup_columns"),
        ("label variable  V9 ", "label variable  V8 ", "setup_columns"),
        ("V1      1 - 1", "V1      2 - 2", "setup_positions"),
        ("7 - 9", "8 - 9", "setup_positions"),
        ("7 - 9", "6 - 9", "setup_positions"),
        ("10 - 11", "10 - 9", "setup_positions"),
    ],
)
def test_broken_text_fails_its_check(setup_text, old, new, check):
    text = setup_text()
    assert old in text

    with pytest.raises(PsidCheckError) as error:
        parse_setup(text.replace(old, new), "FAM1968")

    assert str(error.value) == f"FAM1968 {check} fail"


def test_repeated_name_fails_setup_columns(setup_text):
    variables = (("", "V1", 1, 1), ("", "V1", 2, 2))

    with pytest.raises(PsidCheckError) as error:
        parse_setup(setup_text(variables=variables), "FAM1968")

    assert str(error.value) == "FAM1968 setup_columns fail"


def test_error_text_names_the_variable():
    assert str(PsidCheckError("FAM1968", "numeric", "V337")) == (
        "FAM1968 numeric V337 fail"
    )


@pytest.mark.skipif(not SETUP_DIR.is_dir(), reason="no local PSID setup files")
def test_local_setup_files_parse():
    paths = [p for p in SETUP_DIR.glob("*.do") if not p.stem.endswith("_formats")]
    assert len(paths) == 44

    for path in paths:
        parse_setup(path.read_text(encoding="cp1252"), path.stem)
