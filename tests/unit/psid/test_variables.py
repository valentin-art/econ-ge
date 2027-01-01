import re
from pathlib import Path

import pytest

from src.config.psid_parsing import load_psid_variables
from src.parsers.psid.setup_file import parse_setup

ROOT = Path(__file__).resolve().parents[3]
CONFIG = ROOT / "config" / "parsing" / "psid" / "variables.yaml"
SETUP_DIR = ROOT / "docs" / "psid" / "setup"
FAMILY_FILES = [f"FAM{year}" for year in range(1968, 1994)] + [
    f"FAM{year}ER" for year in [*range(1994, 1998), *range(1999, 2024, 2)]
]
# The individual variables bronze keeps, by label; birth weight (ER32014) is not one.
LISTED = re.compile(
    r"INTERVIEW NUMBER|^PERSON NUMBER|^SEQUENCE NUMBER"
    r"|^RELATION(SHIP)? TO (HEAD|REFERENCE PERSON)"
    r"|\bIND(IVIDUAL)?\b.*\b(WEIGHT|WT)\b"
    r"|^SAMPLING ERROR|^SEX OF INDIVIDUAL|^WHETHER SAMPLE OR NONSAMPLE"
    # EP-96: age, completed education, birth year, the 1995 module
    r"|^AGE OF INDIVIDUAL|^YEAR IND(IVIDUAL)? BORN"
    r"|COMPLETED EDUC|^YRS SCHL COMPL|^HIGHEST GRADE FINISH"
    r"|^K49 EDUCATION|^EDUCATION ATTAINED"
    r"|^M7 YEAR LAST ATTENDED|^M10 HIGHEST GRADE|^M11A RECEIVED GED"
    # EP-100: employment status from 1980; 1979 has another label
    r"|^1980 EMPL STATUS|^EMPLOYMENT STAT"
)
# EP-100: the labor supply variables of the family files, by label.
LABOR = {
    "hours": r"^(?!ACC)(?!.*(WEEKLY|OVERTIME|EXTRA))(?=.*(HRS|HOURS))",
    "accuracy": r"^ACC",
    "status": r"EMPLOYMENT STATUS|EMP STATUS|^WORKING NOW",
    "self_employment": r"SELF",
    "main_job": r"MAIN JOB INDICATOR",
    "weeks": r"^(?!ACC).*WORK WEEKS",
    "weekly_hours": r"^(?!ACC).*WEEKLY WORK HOURS",
    "overtime": r"^(?!ACC).*OVERTIME WORK HOURS",
    "extra_hours": r"EXTRA JOB WORK HOURS",
}


def labor_counts(year: int) -> dict[str, int]:
    """Variables per measure of one family file, both roles (D-165 to D-170)."""
    accuracy = 2 if year <= 1984 else 6 if year <= 1992 or year >= 2009 else 0
    status = 0 if year >= 1980 else 2 if year in (1976, 1979) else 1
    return {
        "hours": 2,
        "accuracy": accuracy,
        "status": status,
        "self_employment": 2 if year == 1976 or year >= 1979 else 1,
        "main_job": 2 if year >= 2003 else 0,
        "weeks": 2 if year >= 1994 else 0,
        "weekly_hours": 2 if year >= 1994 else 0,
        "overtime": 2 if year >= 1994 else 0,
        "extra_hours": 2 if 1994 <= year <= 2001 else 0,
    }


def test_files_and_counts():
    files = load_psid_variables(CONFIG)

    assert list(files) == [*FAMILY_FILES, "IND2023ER"]
    assert sum(len(files[name].variables) for name in FAMILY_FILES) == 685
    assert len(files["IND2023ER"].variables) == 345


def test_weeks_are_decimals_except_in_2019():
    files = load_psid_variables(CONFIG)

    for name in FAMILY_FILES:
        year = int(name[3:7])
        expected = 2 if year >= 1994 and year != 2019 else 0
        assert len(files[name].decimals) == expected, name


@pytest.mark.skipif(not SETUP_DIR.is_dir(), reason="no local PSID setup files")
def test_labor_variables_fit_their_labels():
    files = load_psid_variables(CONFIG)

    for name in FAMILY_FILES:
        year = int(name[3:7])
        text = (SETUP_DIR / f"{name}.do").read_text(encoding="cp1252")
        labels = {v.name: v.label for v in parse_setup(text, name).variables}
        found = {
            measure: sum(
                bool(re.search(pattern, labels[v])) for v in files[name].variables
            )
            for measure, pattern in LABOR.items()
        }
        assert found == labor_counts(year), name
        weeks = [v for v in files[name].decimals if "WORK WEEKS" not in labels[v]]
        assert not weeks, name


def test_weight_with_a_point_is_a_decimal():
    individual = load_psid_variables(CONFIG)["IND2023ER"]

    assert "ER30019" in individual.decimals
    assert "ER30001" not in individual.decimals


@pytest.mark.skipif(not SETUP_DIR.is_dir(), reason="no local PSID setup files")
def test_listed_names_are_in_the_setup_files():
    for file, listed in load_psid_variables(CONFIG).items():
        text = (SETUP_DIR / f"{file}.do").read_text(encoding="cp1252")
        is_string = {v.name: v.is_string for v in parse_setup(text, file).variables}

        assert set(listed.variables) <= set(is_string)
        assert not any(is_string[name] for name in listed.decimals)


@pytest.mark.skipif(not SETUP_DIR.is_dir(), reason="no local PSID setup files")
def test_individual_list_is_the_one_chosen_by_label():
    text = (SETUP_DIR / "IND2023ER.do").read_text(encoding="cp1252")
    variables = parse_setup(text, "IND2023ER").variables
    by_label = {v.name for v in variables if LISTED.search(v.label)}

    assert by_label == set(load_psid_variables(CONFIG)["IND2023ER"].variables)


def load_text(tmp_path, text):
    path = tmp_path / "variables.yaml"
    path.write_text(text, encoding="utf-8")
    return load_psid_variables(path)


def test_lists_of_two_files(tmp_path):
    files = load_text(
        tmp_path,
        "files:\n"
        "  FAM1968: {variables: [V2, V3]}\n"
        "  IND2023ER: {variables: [ER30001, ER30019], decimals: [ER30019]}\n",
    )

    assert list(files) == ["FAM1968", "IND2023ER"]
    assert files["FAM1968"].variables == ("V2", "V3")
    assert files["FAM1968"].decimals == ()
    assert files["IND2023ER"].decimals == ("ER30019",)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "files: {}",
        "files: {FAM1968: {variables: []}}",
        "files: {FAM1968: {variables: [V2], decimals: []}}",
        "files: {FAM1968: {decimals: [V2]}}",
        "files: {FAM1968: {variables: [V2, V2]}}",
        "files: {FAM1968: {variables: [V2], decimals: [V2, V2]}}",
        "files: {FAM1968: {variables: [V2], decimals: [V3]}}",
        "files: {FAM1968: {variables: [V2], decimal: [V2]}}",
        "files: {FAM1968: {variables: [V2]}}\nfile: {}",
        "files:\n  FAM1968: {variables: [V2]}\n  FAM1968: {variables: [V3]}\n",
    ],
)
def test_malformed_config_is_a_value_error(tmp_path, text):
    with pytest.raises(ValueError):
        load_text(tmp_path, text)
