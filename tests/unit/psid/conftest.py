"""Synthetic PSID setup texts, records and archives; no PSID data is read (D-134)."""

from pathlib import Path
from zipfile import ZipFile

import pytest
import yaml

from src.config.settings import PsidPaths, settings
from src.parsers.psid.messages import ADVICE
from tests.unit.psid.default_choices import DEFAULT_CHOICES

# (type, name, start, end)
FOUR_VARIABLES = (
    ("", "V1", 1, 1),
    ("long", "V2", 2, 6),
    ("", "V197_A", 7, 9),
    ("str", "V9", 10, 11),
)


def with_advice(line: str, check: str) -> str:
    """`line` as a job prints it the first time `check` fails."""
    advice = ADVICE[check]
    return (
        f"{line}\n    What happened: {advice.happened}\n    What to do: {advice.action}"
    )


def write_choices(root: Path, name: str, **age: int) -> Path:
    """`<name>/pipeline.yaml` under `root`: the default choices, `age` keys replaced."""
    choices = {**DEFAULT_CHOICES, "age": {**DEFAULT_CHOICES["age"], **age}}
    path = root / name / "pipeline.yaml"
    path.parent.mkdir(parents=True)
    path.write_text(yaml.safe_dump(choices), encoding="utf-8")
    return path


@pytest.fixture
def choices_root(monkeypatch, tmp_path):
    """The job reads these, so a user who edits the shipped file breaks none of them."""
    root = tmp_path / "cleaning"
    write_choices(root, "psid")
    monkeypatch.setattr(settings, "cleaning_config_root", root)
    return root


def build_setup_text(file="FAM1968", variables=FOUR_VARIABLES, rows=3) -> str:
    """A setup text in the shape of the PSID Stata files."""
    entries = "\n".join(
        f"      {kind} {name}      {start} - {end}"
        for kind, name, start, end in variables
    )
    labels = "\n".join(
        f'label variable  {name}      "LABEL OF {name}" ;'
        for _, name, _, _ in variables
    )
    return f"""
#delimit ;

**************************************************************************
   Label           : Synthetic file
   Rows            : {rows}
   Columns         : {len(variables)}
   ASCII File Date : December 5, 2013
*************************************************************************;


infix
{entries}
using [path]\\{file}.txt, clear
;
{labels}
"""


def build_records(values, variables=FOUR_VARIABLES, ending=b"\n") -> list[bytes]:
    """Fixed-width lines; `values` holds one {name: text} per record, unnamed fields blank."""
    return [
        "".join(
            row.get(name, "").rjust(end - start + 1)
            for _, name, start, end in variables
        ).encode("latin-1")
        + ending
        for row in values
    ]


@pytest.fixture(autouse=True)
def psid_root(monkeypatch, tmp_path):
    """Every PSID test works under `tmp_path`, so none can reach a real PSID_ROOT."""
    root = tmp_path / "psid"
    root.mkdir()
    monkeypatch.setenv("PSID_ROOT", str(root))
    monkeypatch.setattr(settings, "psid", PsidPaths())
    return root


@pytest.fixture
def make_archive(psid_root):
    """Zip a synthetic `raw/{file}.zip` of three records; `v2` sets the field V2."""

    def make(file="FAM1968", v2=("11111", "22222", "33333"), members=None):
        if members is None:
            values = [{"V1": "1", "V2": text, "V9": "ab"} for text in v2]
            members = {
                f"Data/{file}.TXT": b"".join(build_records(values)),
                f"{file.lower()}.do": build_setup_text(file).encode("cp1252"),
            }
        path = psid_root / "raw" / f"{file.lower()}.zip"
        path.parent.mkdir(exist_ok=True)
        with ZipFile(path, "w") as archive:
            for name, content in members.items():
                archive.writestr(name, content)
        return path

    return make


@pytest.fixture
def setup_text():
    return build_setup_text


@pytest.fixture
def records():
    return build_records
