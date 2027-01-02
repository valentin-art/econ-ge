"""PSID silver: the bronze files to one Parquet per wave and a manifest (D-136, D-139).

Nothing here logs or prints: the lines it yields are all a run may show (D-134, D-138).
"""

from collections.abc import Collection, Iterator
from pathlib import Path

import polars as pl
import yaml

from src.cleaning.psid_demographics import unknown_checkpoints
from src.cleaning.psid_labor import (
    hours_without_spouse,
    unknown_labor_codes,
    unmatched_hours_totals,
)
from src.cleaning.psid_panel import build_wave, count_families, count_persons
from src.cleaning.psid_repair import repair_panel
from src.cleaning.psid_reports import (
    count_demographics,
    count_education_zeros,
    count_labor,
    count_labor_provenance,
    count_repairs,
)
from src.config.psid_options import PsidOptions, load_psid_options
from src.config.psid_panel import SURVEY_YEARS, PsidPanelConfig, load_psid_panel
from src.config.settings import PsidRootError
from src.parsers.psid.checks import PsidCheckError
from src.parsers.psid.messages import (
    advice_lines,
    failure_lines,
    report_warning_lines,
    settings_lines,
)
from src.pipelines.psid_bronze_pipeline import (
    MANIFEST_NAME,
    sha256_file,
    write_checked,
)
from src.schemas.silver.psid_silver import validate_psid_silver

_INDIVIDUAL_FILE = "IND2023ER"
NOT_WRITTEN = "silver not written; an earlier version, if any, is unchanged"
_INCOMPLETE = (
    'silver may be incomplete: use it only after a run that prints "silver written"'
)


def build_psid_panel(
    bronze_dir: Path,
    silver_dir: Path,
    reports_dir: Path,
    panel_path: Path,
    options_path: Path,
) -> Iterator[tuple[str, bool]]:
    """Check every wave, repair them together, then write all or none, then the report.

    Yields each line.

    Raises:
        PsidRootError: `bronze_dir` is not there; nothing has been made.
    """
    # An unmounted container leaves an ordinary folder, on an unencrypted disk (D-136).
    if not bronze_dir.is_dir():
        raise PsidRootError(
            "PSID_ROOT has no bronze/ folder",
            "Open the PSID container. If it is open, run "
            "`uv run python -m src.jobs.parse_psid_bronze` first.",
        )
    explained: set[str] = set()
    path = panel_path
    try:
        config = load_psid_panel(path)
        path = options_path
        options = load_psid_options(path)
    except Exception as error:
        yield "\n".join(settings_lines(path, error, explained)), False
        yield NOT_WRITTEN, False
        return

    hashes: dict[str, str] = {}
    try:
        individual = _read_bronze(
            bronze_dir, _INDIVIDUAL_FILE, _INDIVIDUAL_FILE, hashes
        )
    except BaseException as error:
        yield _failure(_INDIVIDUAL_FILE, error, explained), False
        yield NOT_WRITTEN, False
        return

    waves = {}
    families = []
    for year in SURVEY_YEARS:
        checkpoints: list[str] = []
        labor_codes: list[str] = []
        unmatched: list[str] = []
        unowned: list[str] = []
        try:
            waves[year], counts, checkpoints, labor_codes, unmatched, unowned = _build(
                year, individual, bronze_dir, config, options, hashes
            )
            families.append(counts)
            line = f"{year} pass"
        except BaseException as error:
            line = _failure(str(year), error, explained)
        yield line, year in waves
        yield from _warnings(year, "unknown_checkpoint", checkpoints, explained)
        yield from _warnings(year, "unknown_labor_code", labor_codes, explained)
        yield from _warnings(year, "hours_identity", unmatched, explained)
        yield from _warnings(year, "hours_without_spouse", unowned, explained)
    if len(waves) < len(SURVEY_YEARS):
        yield NOT_WRITTEN, False
        return

    try:
        waves = _repair(waves, config, options)
    except BaseException as error:
        yield _failure("repair", error, explained), False
        yield NOT_WRITTEN, False
        return

    subject = "psid"
    try:
        silver_dir.mkdir(parents=True, exist_ok=True)
        manifest_path = silver_dir / MANIFEST_NAME
        # Gone first, so that an interrupted write leaves none that vouches for it.
        manifest_path.unlink(missing_ok=True)
        outputs = {}
        for year, frame in waves.items():
            subject = str(year)
            target = silver_dir / f"{year}.parquet"
            outputs[target.name] = write_checked(frame, target, subject)
        subject = "psid"
        manifest = {
            "bronze_sha256": hashes,
            "config_sha256": {
                p.name: sha256_file(p) for p in (panel_path, options_path)
            },
            "options": options.model_dump(),
            "output_sha256": outputs,
        }
        temporary = manifest_path.with_name(f"{MANIFEST_NAME}.tmp")
        temporary.write_text(yaml.safe_dump(manifest, sort_keys=False), "utf-8")
        temporary.replace(manifest_path)
    except BaseException as error:
        yield _failure(subject, error, explained), False
        yield _INCOMPLETE, False
        return

    yield "silver written", True
    yield _report(reports_dir, waves.values(), families, explained), True


def _report(
    reports_dir: Path,
    waves: Collection[pl.DataFrame],
    families: list[pl.DataFrame],
    explained: set[str],
) -> str:
    try:
        _write_report(reports_dir, waves, families)
    except BaseException as error:
        return "\n".join(report_warning_lines(error, explained))
    return "report written"


def _build(
    year: int,
    individual: pl.DataFrame,
    bronze_dir: Path,
    config: PsidPanelConfig,
    options: PsidOptions,
    hashes: dict[str, str],
) -> tuple[pl.DataFrame, pl.DataFrame, list[str], list[str], list[str], list[str]]:
    """A wave's silver rows, its line on families, and the variables to warn of:
    checkpoints, labor codes, hour totals, spouse hours without a spouse."""
    name = config.waves.family_file[year]
    family = _read_bronze(bronze_dir, name, str(year), hashes)
    rows = build_wave(year, individual, family, config, options)
    checkpoints = unknown_checkpoints(rows, family, year, config)
    labor_codes = unknown_labor_codes(rows, family, year, config)
    min_share = options.labor.hours_match_share
    unmatched = unmatched_hours_totals(rows, family, year, config, min_share)
    max_hours = options.labor.max_annual_hours
    unowned = hours_without_spouse(rows, family, year, config, max_hours)
    counts = count_families(rows, family, year, config)
    return rows, counts, checkpoints, labor_codes, unmatched, unowned


def _warnings(
    year: int, check: str, variables: list[str], explained: set[str]
) -> Iterator[tuple[str, bool]]:
    for variable in variables:
        warning = f"{year} {check} {variable} warning"
        yield "\n".join([warning, *advice_lines(check, explained)]), True


def _repair(
    waves: dict[int, pl.DataFrame], config: PsidPanelConfig, options: PsidOptions
) -> dict[int, pl.DataFrame]:
    """Repair all waves together, then split and validate them again."""
    panel = repair_panel(pl.concat(waves.values()), config, options)
    return {
        year: validate_psid_silver(
            panel.filter(pl.col("survey_year") == year), "repair"
        )
        for year in waves
    }


def _write_report(
    reports_dir: Path, waves: Collection[pl.DataFrame], families: list[pl.DataFrame]
) -> None:
    reports_dir.mkdir(parents=True, exist_ok=True)
    tables = {
        "panel.csv": pl.concat(count_persons(rows) for rows in waves),
        "panel_families.csv": pl.concat(families),
        "demographics.csv": pl.concat(count_demographics(rows) for rows in waves),
        "repairs.csv": pl.concat(count_repairs(rows) for rows in waves),
        "education_zeros.csv": count_education_zeros(pl.concat(waves)),
        "labor_supply.csv": pl.concat(count_labor(rows) for rows in waves),
        "labor_provenance.csv": pl.concat(
            count_labor_provenance(rows) for rows in waves
        ),
    }
    for name, table in tables.items():
        temporary = reports_dir / f"{name}.tmp"
        try:
            table.write_csv(temporary)
            temporary.replace(reports_dir / name)
        finally:
            temporary.unlink(missing_ok=True)


def _read_bronze(
    bronze_dir: Path, name: str, subject: str, hashes: dict[str, str]
) -> pl.DataFrame:
    """Read `<name>.parquet` and record its sha256 in `hashes`."""
    path = bronze_dir / f"{name}.parquet"
    # The line names the file once.
    variable = None if name == subject else name
    if not path.is_file():
        raise PsidCheckError(subject, "bronze_present", variable)
    hashes[path.name] = sha256_file(path)
    try:
        return pl.read_parquet(path)
    # A panic is not an `Exception`, and its message can quote values.
    except (pl.exceptions.PolarsError, pl.exceptions.PanicException):
        raise PsidCheckError(subject, "bronze_readable", variable) from None


def _failure(subject: str, error: BaseException, explained: set[str]) -> str:
    return "\n".join(failure_lines(subject, error, explained))
