"""PSID bronze: the archives in `raw/` to Parquet and a manifest (D-136, D-137).

Nothing here logs or prints: the lines it yields are all a run may show (D-134, D-138).
"""

import hashlib
import traceback
from collections.abc import Iterator
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

import polars as pl
import yaml

from src.config.psid_parsing import FileVariables
from src.config.settings import PsidRootError
from src.parsers.psid.checks import PsidCheckError
from src.parsers.psid.records import parse_records
from src.parsers.psid.setup_file import SetupLayout, parse_setup

# Raise it when the parser changes what it writes, so that every file is rebuilt.
PARSER_VERSION = 1
MANIFEST_NAME = "_MANIFEST.yaml"

_SRC = Path(__file__).resolve().parents[1]


def unexpected_line(subject: str, error: BaseException) -> str:
    """The class and our own last line, without the message, which can quote values (D-138)."""
    place = "unknown"
    for frame, line_number in traceback.walk_tb(error.__traceback__):
        path = Path(frame.f_code.co_filename).resolve()
        if path.is_relative_to(_SRC):
            module = ".".join(path.relative_to(_SRC.parent).with_suffix("").parts)
            place = f"{module}:{line_number}"
    return f"{subject} unexpected_{type(error).__name__} {place} fail"


def build_psid_bronze(
    raw_dir: Path,
    bronze_dir: Path,
    variables: dict[str, FileVariables],
    force: bool = False,
) -> Iterator[tuple[str, bool]]:
    """Build each file of `variables` and yield its output line and whether it passed.

    Raises:
        PsidRootError: `raw_dir` is not there; nothing has been made.
    """
    # An unmounted container leaves an ordinary folder, on an unencrypted disk (D-136).
    if not raw_dir.is_dir():
        raise PsidRootError("PSID_ROOT has no raw/ folder")
    manifest_path = bronze_dir / MANIFEST_NAME
    manifest = _load_manifest(manifest_path)

    for file, selected in variables.items():
        passed = False
        try:
            entry = _build_file(
                file, selected, raw_dir, bronze_dir, manifest.get(file), force
            )
            if entry is None:
                line = f"{file} unchanged"
            else:
                manifest[file] = entry
                _save_manifest(manifest, manifest_path)
                line = f"{file} pass"
            passed = True
        except PsidCheckError as error:
            line = str(error)
        except (KeyboardInterrupt, SystemExit):
            raise
        # A Polars panic is not an `Exception`, and its message can quote values.
        except BaseException as error:
            line = unexpected_line(file, error)
        yield line, passed


def _build_file(
    file: str,
    selected: FileVariables,
    raw_dir: Path,
    bronze_dir: Path,
    previous: dict | None,
    force: bool,
) -> dict | None:
    """Write the Parquet of `file` and return its manifest entry; None when unchanged."""
    archive_path = raw_dir / f"{file.lower()}.zip"
    if not archive_path.is_file():
        raise PsidCheckError(file, "archive_present")
    target = bronze_dir / f"{file}.parquet"
    source = {
        "archive": archive_path.name,
        "archive_sha256": sha256_file(archive_path),
        "settings_hash": hashlib.sha256(
            selected.model_dump_json().encode()
        ).hexdigest(),
        "parser_version": PARSER_VERSION,
    }
    if not force and previous is not None and target.is_file():
        expected = source | {"parquet_sha256": sha256_file(target)}
        if all(previous.get(key) == value for key, value in expected.items()):
            return None

    with ZipFile(archive_path) as archive:
        setup_member = _find_member(archive, file, f"{file}.do")
        data_member = _find_member(archive, file, f"{file}.txt")
        layout = parse_setup(archive.read(setup_member).decode("cp1252"), file)
        with archive.open(data_member) as lines:
            frame = parse_records(lines, layout, selected)

    parquet_sha256 = write_checked(frame, target, file)
    return source | {
        "ascii_file_date": layout.ascii_file_date,
        "rows": frame.height,
        "columns": _describe_columns(frame, layout),
        "parquet_sha256": parquet_sha256,
    }


def _find_member(archive: ZipFile, file: str, name: str) -> str:
    """The one member with base name `name`, in any folder and letter case."""
    matches = [
        member.filename
        for member in archive.infolist()
        if not member.is_dir()
        and PurePosixPath(member.filename).name.lower() == name.lower()
    ]
    if len(matches) != 1:
        raise PsidCheckError(file, "archive_members")
    return matches[0]


def write_checked(frame: pl.DataFrame, target: Path, file: str) -> str:
    """Replace `target` only by a file that reads back as `frame`; return its sha256."""
    target.parent.mkdir(exist_ok=True)
    temporary = target.with_name(f"{target.name}.tmp")
    try:
        frame.write_parquet(temporary)
        written = pl.read_parquet(temporary)
        if written.schema != frame.schema or not written.equals(frame):
            raise PsidCheckError(file, "written_file")
        digest = sha256_file(temporary)
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)
    return digest


def _describe_columns(frame: pl.DataFrame, layout: SetupLayout) -> dict[str, dict]:
    by_name = {variable.name: variable for variable in layout.variables}
    return {
        name: {
            "type": str(dtype),
            "start": by_name[name].start,
            "end": by_name[name].end,
            "label": by_name[name].label,
        }
        for name, dtype in frame.schema.items()
    }


def sha256_file(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _load_manifest(path: Path) -> dict[str, dict]:
    # A damaged manifest stops the run: rebuilding it would drop the entries of other files.
    if not path.exists():
        return {}
    manifest = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict):
        raise TypeError("the manifest is not a mapping")
    return manifest


def _save_manifest(manifest: dict[str, dict], path: Path) -> None:
    temporary = path.with_name(f"{path.name}.tmp")
    text = yaml.safe_dump(manifest, sort_keys=False, allow_unicode=True)
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)
