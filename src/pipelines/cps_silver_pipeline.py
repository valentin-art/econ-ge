"""Bronze -> silver for IPUMS CPS ASEC: one Pipeline.apply per survey-year file (D-34).

The years of the config's extract.yaml are cleaned (D-96); the year window is
applied in gold. Years are processed one at a time to stay within memory (D-7). Writes
`{survey_year}.parquet`, `_RUN_REPORT.json`, `_PRE1976_FITS.json`, `cps_silver_columns.json`
and a copy of the config folder, `_config/<hashes>/` (D-94), into `out_dir`.
"""

import hashlib
import json
import shutil
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

import polars as pl
import structlog

from src.cleaning.base import Pipeline, RunReport
from src.cleaning.context import CleaningContext, DonorFrame
from src.cleaning.steps.crosswalk_map import CrosswalkMap
from src.cleaning.steps.function_step import FunctionStep
from src.cleaning.steps.registry import STEP_BUILDERS
from src.extractors.ipums.ipums_coverage import parse_sample_year
from src.extractors.ipums.ipums_request import load_extract_request
from src.input_output.parquet import write_polars_parquet
from src.pipelines.cps_swap_pipeline import SWAP_YEARS
from src.pipelines.silver_changes import changes_from_previous, warn_changes
from src.schemas.silver.cps_silver import column_descriptions, validate_cps_silver

log = structlog.get_logger(__name__)

RUN_REPORT_NAME = "_RUN_REPORT.json"
COLUMNS_NAME = "cps_silver_columns.json"
FITS_NAME = "_PRE1976_FITS.json"
CONFIG_COPIES_NAME = "_config"
DONOR_KEY = "cps_1976_78"
DONOR_YEARS = (1976, 1977, 1978)


@dataclass(frozen=True)
class CpsSilverResult:
    """What a run wrote: parquet paths, rows per year and the hashes."""

    paths: dict[int, Path]
    rows: dict[int, int]
    bronze_sha256: dict[int, str]
    context_hash: str
    pipeline_hash: str
    pre1976_context_hash: str | None = None


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def _sample_years(config_dir: Path) -> list[int] | None:
    """The years of the samples in extract.yaml, or None without the file (D-96)."""
    path = config_dir / "extract.yaml"
    if not path.exists():
        return None
    request = load_extract_request(path)
    if request.collection != "cps":
        raise ValueError(
            f"{path}: collection {request.collection!r}, but only 'cps' is cleaned"
        )
    return [y for s in request.samples if (y := parse_sample_year(s)) is not None]


def _bronze_files(
    bronze_dir: Path, years: Sequence[int] | None, *, strict: bool
) -> dict[int, Path]:
    """Bronze files of `years`, or of every bronze year if None. A missing year
    raises if `strict`, else it is logged and left out.
    """
    if years is None:
        files = {
            int(p.stem): p for p in bronze_dir.glob("[0-9][0-9][0-9][0-9].parquet")
        }
        return dict(sorted(files.items()))
    files = {year: bronze_dir / f"{year}.parquet" for year in sorted(set(years))}
    missing = [year for year, path in files.items() if not path.exists()]
    if missing and strict:
        raise FileNotFoundError(f"no bronze file for years {missing} in {bronze_dir}")
    if missing:
        log.warning(
            "cps_silver_years_without_bronze",
            years=missing,
            bronze_dir=str(bronze_dir),
        )
    return {year: path for year, path in files.items() if year not in missing}


def _donor_columns(pipeline: Pipeline) -> list[str]:
    """What the steps with a `donor_key` require; empty if there are none (D-97)."""
    columns: set[str] = set()
    for step in pipeline.steps:
        if isinstance(step, FunctionStep) and step.donor_key:
            columns |= step.required_columns
    return sorted(columns)


def _donor_frame(out_dir: Path, columns: list[str]) -> DonorFrame:
    """The 1976-78 silver files reduced to `columns` (D-53)."""
    paths = [out_dir / f"{year}.parquet" for year in DONOR_YEARS]
    frames = [pl.read_parquet(path, columns=columns) for path in paths]
    return DonorFrame(
        frame=pl.concat(frames),
        sha256={y: _sha256(p) for y, p in zip(DONOR_YEARS, paths, strict=True)},
    )


def _swap_donors(pipeline: Pipeline, swap_dir: Path | None) -> dict[str, DonorFrame]:
    """The swap bronze, all its years, under each `swap_key`; empty without one (D-107).

    Raises:
        FileNotFoundError: A step has a `swap_key` and a swap year is missing.
    """
    keys = {
        step.swap_key
        for step in pipeline.steps
        if isinstance(step, FunctionStep) and step.swap_key
    }
    if not keys:
        return {}
    paths = {y: swap_dir / f"{y}.parquet" for y in SWAP_YEARS} if swap_dir else {}
    if not paths or not all(path.exists() for path in paths.values()):
        raise FileNotFoundError(
            f"swap bronze of {SWAP_YEARS[0]}-{SWAP_YEARS[-1]} is missing in "
            f"{swap_dir}; run: uv run python -m src.jobs.parse_cps_swap"
        )
    donor = DonorFrame(
        frame=pl.concat([pl.read_parquet(path) for path in paths.values()]),
        sha256={year: _sha256(path) for year, path in paths.items()},
    )
    return dict.fromkeys(keys, donor)


def _copy_config(
    config_dir: Path, out_dir: Path, pipeline_hash: str, context_hash: str
) -> str:
    """Copy the config folder beside silver; returns the copy's folder name (D-94)."""
    name = f"{pipeline_hash[:12]}_{context_hash[:12]}"
    # An existing copy is overwritten: the hashes do not cover comments or extract.yaml.
    shutil.copytree(config_dir, out_dir / CONFIG_COPIES_NAME / name, dirs_exist_ok=True)
    return name


def _step_records(report: RunReport, pre1976: bool) -> tuple[list[dict], dict]:
    """The step records and the non-empty fits by step name. A record keeps its
    fits from 1976 on; earlier ones go to their own file.
    """
    steps = [asdict(step) for step in report.steps]
    fits = {s["step_name"]: s["fits"] for s in steps if s["fits"]}
    for s in steps:
        if pre1976 or not s["fits"]:
            del s["fits"]
    return steps, fits


def _warn_year_changed(year: int, changes: dict) -> None:
    """One warning naming the changed columns; the statistics are in the report."""
    if changes:
        log.warning(
            "cps_silver_year_changed",
            year=year,
            columns=list(changes.get("columns", {})),
            rows=changes.get("rows"),
        )


def _warn_mixed_versions(per_year: dict[str, dict], config: str) -> None:
    years = sorted(int(y) for y, e in per_year.items() if e.get("config") != config)
    if years:
        log.warning("cps_silver_mixed_versions", years=years, config=config)


def _written_columns(out_dir: Path) -> dict[str, str]:
    """Descriptions of the schema columns that any year file in `out_dir` holds."""
    written: set[str] = set()
    for path in out_dir.glob("[0-9][0-9][0-9][0-9].parquet"):
        written.update(pl.read_parquet_schema(path))
    return {
        name: text for name, text in column_descriptions().items() if name in written
    }


def _check_donors(
    config_name: str,
    out_dir: Path,
    bronze_dir: Path,
    per_year: dict[str, dict],
    current: dict[str, str],
    pre1976_years: Sequence[int],
) -> None:
    """Raise unless each of 1976-78 is recorded with the current hashes (D-56).

    Donors built earlier in the same run are already recorded. The suggested
    command rebuilds the donors and `pre1976_years` in one run.
    """
    problems = []
    for year in DONOR_YEARS:
        entry = per_year.get(str(year))
        if not (out_dir / f"{year}.parquet").exists() or entry is None:
            problems.append((year, "missing"))
            continue
        bronze = bronze_dir / f"{year}.parquet"
        now = {**current, "bronze_sha256": _sha256(bronze) if bronze.exists() else None}
        differs = [k for k, v in now.items() if entry.get(k) != v]
        if differs:
            problems.append((year, f"stale ({', '.join(differs)} differ)"))
    if problems:
        lines = [f"  {year}: {reason}" for year, reason in problems]
        flags = " ".join(f"--year {year}" for year in pre1976_years)
        raise ValueError(
            "pre-1976 years need current 1976-78 donors:\n"
            + "\n".join(lines)
            + f"\nrun: uv run python -m src.jobs.clean_cps_silver {flags} "
            f"--with-donors --config {config_name}"
        )


def _check_built_tables(names: set[str], crosswalks_dir: Path) -> None:
    """Git ignores the built tables, so a fresh clone has to build them (D-121)."""
    for built in ("cps_occ1990dd", "occ1990dd_group"):
        if built in names and not (crosswalks_dir / f"{built}.csv").exists():
            raise ValueError(
                f"{built}.csv is not in {crosswalks_dir}; run: "
                "uv run python -m src.jobs.build_occupation_crosswalk"
            )


def run_cps_silver_pipeline(
    bronze_dir: Path,
    config_dir: Path,
    out_dir: Path,
    *,
    crosswalks_dir: Path,
    years: Sequence[int] | None = None,
    with_donors: bool = False,
    swap_dir: Path | None = None,
) -> CpsSilverResult:
    """Clean `years` into `out_dir`; without them, the bronze years of the
    config's extract.yaml, or every bronze year if it has none (D-96).

    Years from 1976 go first. If a step has a `donor_key`, earlier years follow
    with the 1976-78 silver files as donors (D-53), and `with_donors` adds
    1976-78 to the requested years. The name of `config_dir` is the research name.
    If a step has a `swap_key`, the swap bronze in `swap_dir` joins the context of
    every year (D-107).

    Raises:
        ValueError: The pipeline is inconsistent with itself or the context, a
            bronze file's YEAR values differ from its file name, or a pre-1976
            year has missing or stale donors, or extract.yaml is not for `cps`.
        FileNotFoundError: A year in `years` has no bronze file, or a swap year
            a step needs has none.
    """
    pipeline = Pipeline.from_config(config_dir / "pipeline.yaml", STEP_BUILDERS)
    crosswalk_names = {
        s.crosswalk_key for s in pipeline.steps if isinstance(s, CrosswalkMap)
    }
    _check_built_tables(crosswalk_names, crosswalks_dir)
    context = CleaningContext.from_config(
        config_dir=config_dir,
        source="ipums_cps_asec",
        crosswalks_dir=crosswalks_dir,
        crosswalk_names=crosswalk_names,
        donors=_swap_donors(pipeline, swap_dir),
    )
    issues = pipeline.validate_compatibility() + pipeline.validate_against_context(
        context
    )
    if issues:
        raise ValueError(f"pipeline.yaml is not internally consistent: {issues}")
    donor_columns = _donor_columns(pipeline)
    strict = years is not None
    # Read even with explicit `years`, so another collection is always rejected.
    sample_years = _sample_years(config_dir)
    if years is None:
        years = sample_years
    if with_donors and donor_columns and years is not None:
        years = [*years, *DONOR_YEARS]
    files = _bronze_files(bronze_dir, years, strict=strict)
    ordered = sorted(files, key=lambda y: (y < DONOR_YEARS[0], y))

    context_hash = context.compute_hash()
    pipeline_hash = pipeline.compute_hash()
    pre1976_context: CleaningContext | None = None
    pre1976_context_hash: str | None = None
    donors: DonorFrame | None = None
    started_at = datetime.now(tz=UTC)
    paths: dict[int, Path] = {}
    rows: dict[int, int] = {}
    hashes: dict[int, str] = {}
    report_path = out_dir / RUN_REPORT_NAME
    # D-38: per-year hashes, merged with earlier runs, written after every file.
    per_year: dict[str, dict] = (
        json.loads(report_path.read_text()).get("years", {})
        if report_path.exists()
        else {}
    )
    fits_path = out_dir / FITS_NAME
    fits_years: dict[str, dict] = (
        json.loads(fits_path.read_text()).get("years", {}) if fits_path.exists() else {}
    )
    # Context hash without 1976-78 donors: one run has one copy for all its years.
    config_copy = _copy_config(config_dir, out_dir, pipeline_hash, context_hash)

    written: list[int] = []
    try:
        for year in ordered:
            bronze_file = files[year]
            pre1976 = bool(donor_columns) and year < DONOR_YEARS[0]
            if pre1976 and donors is None:
                _check_donors(
                    config_dir.name,
                    out_dir,
                    bronze_dir,
                    per_year,
                    {"pipeline_hash": pipeline_hash, "context_hash": context_hash},
                    [y for y in ordered if y < DONOR_YEARS[0]],
                )
                donors = _donor_frame(out_dir, donor_columns)
                # Not re-read from disk: the folder may be edited during a long run.
                # model_copy takes the field name, not the `donors` alias.
                pre1976_context = context.model_copy(
                    update={"donors_": {**context.donors, DONOR_KEY: donors}}
                )
                pre1976_context_hash = pre1976_context.compute_hash()
            year_context = context
            year_hash: str | None = context_hash
            if pre1976:
                assert pre1976_context is not None
                year_context, year_hash = pre1976_context, pre1976_context_hash

            bronze = pl.read_parquet(bronze_file)
            found = bronze["YEAR"].unique().to_list()
            if found != [year]:
                raise ValueError(
                    f"{bronze_file.name}: YEAR values {found} differ from the file name"
                )
            silver, run_report = pipeline.apply(bronze, year_context)
            del bronze
            validate_cps_silver(silver)
            hashes[year] = _sha256(bronze_file)
            changes = changes_from_previous(out_dir / f"{year}.parquet", silver)
            # Before the replacement: a killed run cannot warn later.
            _warn_year_changed(year, changes)
            paths[year] = write_polars_parquet(silver, out_dir / f"{year}.parquet")
            rows[year] = silver.height
            steps, step_fits = _step_records(run_report, pre1976)
            if pre1976:
                assert donors is not None
                fits_years[str(year)] = {
                    "context_hash": year_hash,
                    "pipeline_hash": pipeline_hash,
                    "donors_sha256": {str(y): h for y, h in donors.sha256.items()},
                    "steps": step_fits,
                }
                fits_path.write_text(
                    json.dumps({"years": dict(sorted(fits_years.items()))}, indent=2)
                    + "\n"
                )
            per_year[str(year)] = {
                "context_hash": year_hash,
                "pipeline_hash": pipeline_hash,
                "config": config_copy,
                "bronze_sha256": hashes[year],
                "rows_out": silver.height,
                "steps": steps,
                **({"changes": changes} if changes else {}),
            }
            written.append(year)
            report = {
                "pipeline_name": pipeline.name,
                "started_at": started_at.isoformat(),
                "finished_at": datetime.now(tz=UTC).isoformat(),
                "years": dict(sorted(per_year.items())),
            }
            report_path.write_text(json.dumps(report, indent=2) + "\n")
            log.info("cps_silver_year_written", year=year, rows=silver.height)
    finally:
        # A failed run has already replaced files, and a rerun would not see it.
        warn_changes(per_year, written)
        if written:  # a run that replaced nothing has mixed nothing
            _warn_mixed_versions(per_year, config_copy)
    (out_dir / COLUMNS_NAME).write_text(
        json.dumps(_written_columns(out_dir), indent=2) + "\n"
    )
    return CpsSilverResult(
        paths, rows, hashes, context_hash, pipeline_hash, pre1976_context_hash
    )
