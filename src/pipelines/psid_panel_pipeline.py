"""PSID silver: the bronze files to one Parquet per wave and a manifest (D-136, D-139).

Nothing here logs or prints: the lines it yields are all a run may show (D-134, D-138).
"""

from collections.abc import Collection, Iterator
from pathlib import Path

import polars as pl
import yaml

from src.cleaning.psid_demographics import unknown_checkpoints
from src.cleaning.psid_panel import build_wave, count_families, count_persons
from src.cleaning.psid_repair import repair_panel
from src.cleaning.psid_reports import (
    count_demographics,
    count_education_zeros,
    count_repairs,
)
from src.config.psid_panel import SURVEY_YEARS, PsidPanelConfig, load_psid_panel
from src.config.settings import PsidRootError
from src.parsers.psid.checks import PsidCheckError
from src.pipelines.psid_bronze_pipeline import (
    MANIFEST_NAME,
    sha256_file,
    unexpected_line,
    write_checked,
)
from src.schemas.silver.psid_silver import validate_psid_silver

_INDIVIDUAL_FILE = "IND2023ER"


def build_psid_panel(
    bronze_dir: Path, silver_dir: Path, reports_dir: Path, config_path: Path
) -> Iterator[tuple[str, bool]]:
    """Check every wave, repair them together, then write all or none, then the report.

    Yields each line.

    Raises:
        PsidRootError: `bronze_dir` is not there; nothing has been made.
    """
    # An unmounted container leaves an ordinary folder, on an unencrypted disk (D-136).
    if not bronze_dir.is_dir():
        raise PsidRootError("PSID_ROOT has no bronze/ folder")
    config = load_psid_panel(config_path)
    hashes: dict[str, str] = {}
    try:
        individual = _read_bronze(
            bronze_dir, _INDIVIDUAL_FILE, _INDIVIDUAL_FILE, hashes
        )
    except BaseException as error:
        yield _failure_line(_INDIVIDUAL_FILE, error), False
        return

    waves = {}
    families = []
    for year in SURVEY_YEARS:
        warnings: list[tuple[str, bool]] = []
        try:
            waves[year], counts, warnings = _build(
                year, individual, bronze_dir, config, hashes
            )
            families.append(counts)
            line = f"{year} pass"
        except BaseException as error:
            line = _failure_line(str(year), error)
        yield line, year in waves
        yield from warnings
    if len(waves) < len(SURVEY_YEARS):
        return

    try:
        waves = _repair(waves, config)
    except BaseException as error:
        yield _failure_line("repair", error), False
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
            "config_sha256": {config_path.name: sha256_file(config_path)},
            "output_sha256": outputs,
        }
        temporary = manifest_path.with_name(f"{MANIFEST_NAME}.tmp")
        temporary.write_text(yaml.safe_dump(manifest, sort_keys=False), "utf-8")
        temporary.replace(manifest_path)
    except BaseException as error:
        yield _failure_line(subject, error), False
        return

    try:
        _write_report(reports_dir, waves.values(), families)
        line, ok = "report written", True
    except BaseException as error:
        line, ok = _failure_line("report", error), False
    yield line, ok


def _build(
    year: int,
    individual: pl.DataFrame,
    bronze_dir: Path,
    config: PsidPanelConfig,
    hashes: dict[str, str],
) -> tuple[pl.DataFrame, pl.DataFrame, list[tuple[str, bool]]]:
    """The silver rows of a wave, its line on families and its warning lines."""
    name = config.waves.family_file[year]
    family = _read_bronze(bronze_dir, name, str(year), hashes)
    rows = build_wave(year, individual, family, config)
    warnings = [
        (
            f"{year} warning {variable}: a code outside the codebook; the education of "
            "these persons counts as an answer only if it is the first or has changed",
            True,
        )
        for variable in unknown_checkpoints(rows, family, year, config)
    ]
    return rows, count_families(rows, family, year, config), warnings


def _repair(
    waves: dict[int, pl.DataFrame], config: PsidPanelConfig
) -> dict[int, pl.DataFrame]:
    """Repair all waves together, then split and validate them again."""
    panel = repair_panel(pl.concat(waves.values()), config)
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
    if not path.is_file():
        raise PsidCheckError(subject, "bronze_present")
    hashes[path.name] = sha256_file(path)
    return pl.read_parquet(path)


def _failure_line(subject: str, error: BaseException) -> str:
    """The line of a failure; an interrupt is raised again."""
    if isinstance(error, (KeyboardInterrupt, SystemExit)):
        raise error
    if isinstance(error, PsidCheckError):
        return str(error)
    # `BaseException`: a Polars panic is not an `Exception` and can quote values.
    return unexpected_line(subject, error)
