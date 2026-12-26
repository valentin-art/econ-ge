"""Bronze -> silver for IPUMS CPS ASEC: one Pipeline.apply per survey-year file (D-34).

The years of the config's extract.yaml are cleaned (D-96); the year window is
applied in gold. Years are processed one at a time to stay within memory (D-7). Writes
`{survey_year}.parquet`, `_RUN_REPORT.json`, `_PRE1976_FITS.json` and `cps_silver_columns.json`
into `out_dir`.
"""

import hashlib
import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

import polars as pl
import structlog

from src.cleaning.base import Pipeline
from src.cleaning.context import CleaningContext, DonorFrame
from src.cleaning.steps.crosswalk_map import CrosswalkMap
from src.cleaning.steps.function_step import FunctionStep
from src.cleaning.steps.registry import STEP_BUILDERS
from src.extractors.ipums.ipums_coverage import parse_sample_year
from src.extractors.ipums.ipums_request import load_extract_request
from src.input_output.parquet import write_polars_parquet
from src.schemas.silver.cps_silver import column_descriptions, validate_cps_silver

log = structlog.get_logger(__name__)

RUN_REPORT_NAME = "_RUN_REPORT.json"
COLUMNS_NAME = "cps_silver_columns.json"
FITS_NAME = "_PRE1976_FITS.json"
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
    samples = load_extract_request(path).samples
    return [year for s in samples if (year := parse_sample_year(s)) is not None]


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


def _check_donors(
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
            "--with-donors"
        )


def run_cps_silver_pipeline(
    bronze_dir: Path,
    config_dir: Path,
    out_dir: Path,
    *,
    crosswalks_dir: Path,
    years: Sequence[int] | None = None,
    with_donors: bool = False,
) -> CpsSilverResult:
    """Clean `years` into `out_dir`; without them, the bronze years of the
    config's extract.yaml, or every bronze year if it has none (D-96).

    Years from 1976 go first. If a step has a `donor_key`, earlier years follow
    with the 1976-78 silver files as donors (D-53), and `with_donors` adds
    1976-78 to the requested years.

    Raises:
        ValueError: The pipeline is inconsistent with itself or the context, a
            bronze file's YEAR values differ from its file name, or a pre-1976
            year has missing or stale donors.
        FileNotFoundError: A year in `years` has no bronze file.
    """
    pipeline = Pipeline.from_config(config_dir / "pipeline.yaml", STEP_BUILDERS)
    crosswalk_names = {
        s.crosswalk_key for s in pipeline.steps if isinstance(s, CrosswalkMap)
    }
    context = CleaningContext.from_config(
        config_dir=config_dir,
        source="ipums_cps_asec",
        crosswalks_dir=crosswalks_dir,
        crosswalk_names=crosswalk_names,
    )
    issues = pipeline.validate_compatibility() + pipeline.validate_against_context(
        context
    )
    if issues:
        raise ValueError(f"pipeline.yaml is not internally consistent: {issues}")
    donor_columns = _donor_columns(pipeline)
    strict = years is not None
    if years is None:
        years = _sample_years(config_dir)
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

    for year in ordered:
        bronze_file = files[year]
        pre1976 = bool(donor_columns) and year < DONOR_YEARS[0]
        if pre1976 and donors is None:
            _check_donors(
                out_dir,
                bronze_dir,
                per_year,
                {"pipeline_hash": pipeline_hash, "context_hash": context_hash},
                [y for y in ordered if y < DONOR_YEARS[0]],
            )
            donors = _donor_frame(out_dir, donor_columns)
            pre1976_context = CleaningContext.from_config(
                config_dir=config_dir,
                source="ipums_cps_asec",
                crosswalks_dir=crosswalks_dir,
                crosswalk_names=crosswalk_names,
                donors={DONOR_KEY: donors},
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
        paths[year] = write_polars_parquet(silver, out_dir / f"{year}.parquet")
        rows[year] = silver.height
        steps = [asdict(step) for step in run_report.steps]
        step_fits = {s["step_name"]: s.pop("fits") for s in steps}
        if pre1976:
            assert donors is not None
            fits_years[str(year)] = {
                "context_hash": year_hash,
                "pipeline_hash": pipeline_hash,
                "donors_sha256": {str(y): h for y, h in donors.sha256.items()},
                "steps": {name: fits for name, fits in step_fits.items() if fits},
            }
            fits_path.write_text(
                json.dumps({"years": dict(sorted(fits_years.items()))}, indent=2) + "\n"
            )
        per_year[str(year)] = {
            "context_hash": year_hash,
            "pipeline_hash": pipeline_hash,
            "bronze_sha256": hashes[year],
            "rows_out": silver.height,
            "steps": steps,
        }
        report = {
            "pipeline_name": pipeline.name,
            "started_at": started_at.isoformat(),
            "finished_at": datetime.now(tz=UTC).isoformat(),
            "years": dict(sorted(per_year.items())),
        }
        report_path.write_text(json.dumps(report, indent=2) + "\n")
        log.info("cps_silver_year_written", year=year, rows=silver.height)

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / COLUMNS_NAME).write_text(
        json.dumps(column_descriptions(), indent=2) + "\n"
    )
    return CpsSilverResult(
        paths, rows, hashes, context_hash, pipeline_hash, pre1976_context_hash
    )
