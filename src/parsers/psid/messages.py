"""What a failed PSID check means and what to do (D-161). No text holds data (D-134)."""

import traceback
from dataclasses import dataclass
from pathlib import Path

from src.parsers.psid.checks import PsidCheckError

_SRC = Path(__file__).resolve().parents[2]

PARSE = "uv run python -m src.jobs.parse_psid_bronze"
# The redirect matters: a Polars panic can write values to stderr.
ISSUE = (
    "Open an issue in the project repository with the output of this command. To copy "
    "it safely, run the command again with `2>/dev/null` at the end. Do not attach data "
    "files."
)


@dataclass(frozen=True)
class Advice:
    happened: str
    action: str


_DOWNLOAD_AGAIN = (
    "Download the archive again: the file is damaged or mixes two releases."
)
_SETUP = (
    "Download the archive again. If the line comes back, PSID has changed the format. "
    f"{ISSUE}"
)
_STATUS = (
    f"Download the archive of IND2023ER again, run `{PARSE}` and then this job. If the "
    f"line comes back: {ISSUE}"
)

ADVICE: dict[str, Advice] = {
    "archive_present": Advice(
        "The archive of this file is not in the folder raw/.",
        "Download it from the PSID website and put it into raw/. The name must be the "
        "file name in small letters, such as fam1970.zip.",
    ),
    "archive_readable": Advice(
        "The archive is damaged or is not a zip file. The download was probably cut "
        "off, or a login page was saved instead.",
        "Log in to the PSID website, download the archive again and replace the file "
        "in raw/.",
    ),
    "archive_members": Advice(
        "The archive does not hold exactly one data file (.txt) and one Stata setup "
        "file (.do) with its name.",
        "Download the archive again and put it into raw/ as it is. Do not unpack it or "
        "pack it again.",
    ),
    "setup_syntax": Advice(
        "The setup file in the archive cannot be read in full.", _SETUP
    ),
    "setup_identity": Advice(
        "The archive belongs to another PSID file.",
        "Put the right archive under this name into raw/.",
    ),
    "setup_columns": Advice(
        "The setup file does not agree with itself about its variables or their "
        "labels.",
        _SETUP,
    ),
    "setup_positions": Advice(
        "The columns in the setup file overlap or leave a gap.", _SETUP
    ),
    "listed_variables": Advice(
        "A variable listed in config/parsing/psid/variables.yaml is not in this PSID "
        "file.",
        "If you added it, check its name and wave in the codebook. If not, download "
        "the archive again.",
    ),
    "decimal_type": Advice(
        "The variable is listed under decimals, but PSID stores it as text.",
        "Remove it from decimals in config/parsing/psid/variables.yaml.",
    ),
    "record_length": Advice(
        "A line of the data file is longer or shorter than the setup file says.",
        _DOWNLOAD_AGAIN,
    ),
    "row_count": Advice(
        "The data file has more or fewer lines than the setup file says.",
        _DOWNLOAD_AGAIN,
    ),
    "numeric": Advice(
        "A field of this variable is not a number of the expected kind.",
        "If you added the variable and the codebook shows decimals, list it also under "
        "decimals in config/parsing/psid/variables.yaml. If not, download the archive "
        "again.",
    ),
    "decimal_point": Advice(
        "The variable is listed under decimals, but no value has a decimal point.",
        "If the codebook shows whole numbers, remove it from decimals in "
        "config/parsing/psid/variables.yaml. If it shows decimals, do not use the "
        f"variable. {ISSUE}",
    ),
    "written_file": Advice(
        "The file on the disk is not the same as what was written.",
        "Check that the disk has free space and the container is still open. Then run "
        "this job again.",
    ),
    "bronze_present": Advice(
        "The bronze file named in the line is missing.",
        f"Run `{PARSE}`; it builds only what is missing. Then run this job again.",
    ),
    "bronze_readable": Advice(
        "The bronze file named in the line is damaged.",
        f"Run `{PARSE}`; it finds the damaged file and builds it again. Then run this "
        "job again.",
    ),
    "bronze_columns": Advice(
        "The bronze file has no variable with this name.",
        f"Run `{PARSE}`, then this job again. If the line comes back, add the variable "
        "to config/parsing/psid/variables.yaml and repeat both.",
    ),
    "column_type": Advice(
        "The variable has another type than this job expects.",
        "If you changed this variable in panel.yaml or variables.yaml, undo the "
        f"change. If not: {ISSUE}",
    ),
    "column_names": Advice(
        "Two columns have names that differ only in capital letters.",
        "Rename the one you added under person in panel.yaml.",
    ),
    "schema": Advice(
        "A column of the result has a missing or impossible value.",
        "If the line names weight_long, weight_cross or relation_code, download the "
        f"archive of IND2023ER again, run `{PARSE}` and then this job. For any other "
        f"column: {ISSUE}",
    ),
    "status_code": Advice(
        "A person has a code that does not say whether they live in the family.",
        _STATUS,
    ),
    "sample_range": Advice(
        "A person belongs to no PSID sample this project knows.", _STATUS
    ),
    "family_key": Advice(
        "A family number is empty or occurs twice in the family file of this wave.",
        f"Download the archive of this wave again, run `{PARSE}` and then this job. If "
        f"the line comes back: {ISSUE}",
    ),
    "family_match": Advice(
        "A person lives in a family that is not in the family file of this wave. The "
        "two files are probably of different releases.",
        f"Download the archives of this wave and of IND2023ER again, run `{PARSE}` and "
        f"then this job. If the line comes back: {ISSUE}",
    ),
    "one_reference_person": Advice("A family has two reference persons.", _STATUS),
    "person_key": Advice("A person occurs twice in one wave.", _STATUS),
    "unknown_checkpoint": Advice(
        'The question "new in this role?" has a code that is not in the codebook. The '
        "education of these persons counts as an answer only if it is their first or "
        "has changed.",
        "Nothing. You can look up the variable in the codebook.",
    ),
    "disk_access": Advice(
        "The computer could not read or write a file.",
        "Check that the disk has free space, the container is open and not read-only, "
        "and no other program has the file open. Then run this job again.",
    ),
    "unexpected": Advice("The program failed in a way it does not know.", ISSUE),
}


def advice_lines(check: str, explained: set[str]) -> list[str]:
    """The advice on `check` the first time in a run, then nothing."""
    if check in explained:
        return []
    explained.add(check)
    advice = ADVICE[check]
    return [f"    What happened: {advice.happened}", f"    What to do: {advice.action}"]


def unexpected_line(subject: str, error: BaseException) -> str:
    """The class and our own last line, without the message, which can quote values (D-138)."""
    place = "unknown"
    for frame, line_number in traceback.walk_tb(error.__traceback__):
        path = Path(frame.f_code.co_filename).resolve()
        if path.is_relative_to(_SRC):
            module = ".".join(path.relative_to(_SRC.parent).with_suffix("").parts)
            place = f"{module}:{line_number}"
    return f"{subject} unexpected_{type(error).__name__} {place} fail"


def failure_lines(subject: str, error: BaseException, explained: set[str]) -> list[str]:
    """The line of a failure and its advice; an interrupt is raised again."""
    if isinstance(error, (KeyboardInterrupt, SystemExit)):
        raise error
    if isinstance(error, PsidCheckError):
        line, check = str(error), error.check
    else:
        line = unexpected_line(subject, error)
        check = "disk_access" if isinstance(error, OSError) else "unexpected"
    return [line, *advice_lines(check, explained)]
