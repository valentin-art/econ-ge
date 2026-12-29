"""Read a PSID Stata setup file (`<file>.do`) into a checked record layout."""

import re
from dataclasses import dataclass

from src.parsers.psid.checks import PsidCheckError

ROWS = re.compile(r"\bRows\s*:\s*(\d+)")
COLUMNS = re.compile(r"\bColumns\s*:\s*(\d+)")
FILE_DATE = re.compile(r"\bASCII File Date\s*:[ \t]*(.*\S)")
INFIX = re.compile(r"^[ \t]*infix\b", re.MULTILINE)
USING = re.compile(r"^[ \t]*using\s+\[path\]\\(\w+)\.txt", re.MULTILINE)
ENTRY = re.compile(r"(?:\b(str|long)\s+)?\b([A-Za-z_]\w*)\s+(\d+)\s*-\s*(\d+)")
LABEL = re.compile(r'^[ \t]*label\s+variable\s+(\w+)\s+"(.*)"\s*;', re.MULTILINE)


@dataclass(frozen=True)
class SetupVariable:
    """One `infix` entry; `start` and `end` are 1-based and inclusive."""

    name: str
    start: int
    end: int
    is_string: bool
    label: str


@dataclass(frozen=True)
class SetupLayout:
    """The layout of one fixed-width PSID file."""

    file: str
    rows: int
    ascii_file_date: str
    record_length: int
    variables: tuple[SetupVariable, ...]


def parse_setup(text: str, file: str) -> SetupLayout:
    """Parse the setup text of `file`.

    Raises:
        PsidCheckError: `setup_syntax`, `setup_identity`, `setup_columns` or `setup_positions`.
    """
    infix = INFIX.search(text)
    using = USING.search(text, infix.end()) if infix else None
    if infix is None or using is None:
        raise PsidCheckError(file, "setup_syntax")

    header = text[: infix.start()]
    rows = ROWS.search(header)
    columns = COLUMNS.search(header)
    file_date = FILE_DATE.search(header)
    block = text[infix.end() : using.start()]
    if not (rows and columns and file_date) or ENTRY.sub("", block).strip():
        raise PsidCheckError(file, "setup_syntax")

    if using[1] != file:
        raise PsidCheckError(file, "setup_identity")

    entries = ENTRY.findall(block)
    names = [name for _, name, _, _ in entries]
    labels = LABEL.findall(text)
    if (
        int(columns[1]) != len(names)
        or len(set(names)) != len(names)
        or sorted(name for name, _ in labels) != sorted(names)
    ):
        raise PsidCheckError(file, "setup_columns")

    label_of = dict(labels)
    variables = tuple(
        SetupVariable(name, int(start), int(end), kind == "str", label_of[name])
        for kind, name, start, end in entries
    )

    next_start = 1
    for variable in variables:
        if variable.start != next_start or variable.end < variable.start:
            raise PsidCheckError(file, "setup_positions")
        next_start = variable.end + 1

    return SetupLayout(file, int(rows[1]), file_date[1], next_start - 1, variables)
