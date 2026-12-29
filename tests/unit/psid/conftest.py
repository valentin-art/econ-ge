"""Synthetic PSID setup texts; no PSID data is read (D-134)."""

import pytest

# (type, name, start, end)
FOUR_VARIABLES = (
    ("", "V1", 1, 1),
    ("long", "V2", 2, 6),
    ("", "V197_A", 7, 9),
    ("str", "V9", 10, 11),
)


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


@pytest.fixture
def setup_text():
    return build_setup_text


@pytest.fixture
def records():
    return build_records
