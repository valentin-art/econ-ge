"""What a failed PSID check means and what to do (D-161). No text holds data (D-134)."""

import traceback
from dataclasses import dataclass
from pathlib import Path

import yaml
from pydantic import ValidationError
from pydantic_core import ErrorDetails

from src.config.psid_parsing import DuplicateKeys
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
    "Download the archive again: the file is damaged or mixes two releases. If the "
    f"line comes back: {ISSUE}"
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
        f"the archive again. If the line comes back: {ISSUE}",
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
        f"again. If the line comes back: {ISSUE}",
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
        f"archive of IND2023ER again, run `{PARSE}` and then this job. If the line "
        f"comes back, or names another column: {ISSUE}",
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
    "unknown_labor_code": Advice(
        "A labor supply variable has a code that is not in the codebook, or is empty. "
        "It is not read as a known answer, so a value made from it can be marked "
        "unknown or left missing.",
        "Nothing. You can look up the variable in the codebook.",
    ),
    "hours_identity": Advice(
        "The annual hours that the PSID gives in this variable agree with weeks worked "
        "times weekly hours, plus overtime (and extra jobs to 2001), for a smaller "
        "share of persons than labor.hours_match_share in pipeline.yaml asks. A "
        "variable in panel.yaml may be wrong.",
        "Silver is written as usual. Compare the variables of this wave under labor in "
        f"panel.yaml with the codebook. If they are right: {ISSUE}",
    ),
    "hours_without_spouse": Advice(
        "The family file has annual hours above 0 in this variable, the hours of the "
        "spouse, for a family in which no person is a spouse with a record of their "
        "own. These hours belong to nobody in silver.",
        "Silver is written as usual. In 1994, 1995, 1996 and 1999 this is expected: "
        "do nothing. In another wave compare the variable and the spouse codes under "
        f"roles in panel.yaml with the codebook. If they are right: {ISSUE}",
    ),
    "settings": Advice(
        "A settings file has a mistake, shown above.",
        "Correct it and run this job again. pipeline.yaml is in config/cleaning/<name>/; "
        "panel.yaml and variables.yaml are in config/parsing/psid/.",
    ),
    "bronze_manifest": Advice(
        "The list of finished bronze files was damaged, so the files are built again.",
        "Nothing, if you ran the job without --file. If you used --file, run it once "
        "without it.",
    ),
    "report_written": Advice(
        "The data are complete, but the report was not written in full: its files can "
        "be from different runs.",
        "You can use the data. Close the report files if they are open in another "
        f"program, and run this job again. If the line comes back: {ISSUE}",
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


def unexpected_line(subject: str, error: BaseException, result: str = "fail") -> str:
    """The class and our own last line, without the message, which can quote values (D-138)."""
    place = "unknown"
    for frame, line_number in traceback.walk_tb(error.__traceback__):
        path = Path(frame.f_code.co_filename).resolve()
        if path.is_relative_to(_SRC):
            module = ".".join(path.relative_to(_SRC.parent).with_suffix("").parts)
            place = f"{module}:{line_number}"
    return f"{subject} unexpected_{type(error).__name__} {place} {result}"


def _raise_interrupt(error: BaseException) -> None:
    if isinstance(error, (KeyboardInterrupt, SystemExit)):
        raise error


def failure_lines(subject: str, error: BaseException, explained: set[str]) -> list[str]:
    """The line of a failure and its advice; an interrupt is raised again."""
    _raise_interrupt(error)
    if isinstance(error, PsidCheckError):
        line, check = str(error), error.check
    else:
        line = unexpected_line(subject, error)
        check = "disk_access" if isinstance(error, OSError) else "unexpected"
    return [line, *advice_lines(check, explained)]


def report_warning_lines(error: BaseException, explained: set[str]) -> list[str]:
    """A report that was not written only warns: the data are complete (D-161)."""
    _raise_interrupt(error)
    line = unexpected_line("report", error, "warning")
    return [line, *advice_lines("report_written", explained)]


def settings_lines(path: Path, error: Exception, explained: set[str]) -> list[str]:
    """The mistakes of a settings file (D-162); an error of another kind is raised again."""
    problems = _settings_problems(error)
    if not problems:
        raise error
    line = f"{path.parent.name}/{path.name} settings fail"
    indented = [f"    {problem}" for problem in problems]
    return [line, *indented, *advice_lines("settings", explained)]


def _settings_problems(error: Exception) -> list[str]:
    """No other typed text than key names and our own loaders' messages (D-162)."""
    if isinstance(error, ValidationError):
        return [_rule(found) for found in error.errors(include_input=False)]
    if isinstance(error, DuplicateKeys):
        return [str(error)]
    if isinstance(error, UnicodeDecodeError):
        return ["the file is not UTF-8 text"]
    # The text of a YAML error quotes the file.
    if isinstance(error, yaml.YAMLError):
        mark = getattr(error, "problem_mark", None)
        line = f"line {mark.line + 1}: " if mark else ""
        return [f"{line}not valid YAML"]
    if isinstance(error, FileNotFoundError):
        return ["the file is missing"]
    return []


def _rule(found: ErrorDetails) -> str:
    """`<key path>: <rule>`; a rule on the whole file has no path."""
    rule = found["msg"].removeprefix("Value error, ")
    path = ".".join(str(key) for key in found["loc"])
    return f"{path}: {rule}" if path else rule
