"""Bronze -> silver for IPUMS CPS ASEC: one Pipeline.apply per survey-year file (D-34).

Every bronze year is cleaned; the year window is applied in gold. Years are
processed one at a time to stay within memory (D-7). Writes
`{survey_year}.parquet`, `_RUN_REPORT.json` and `cps_silver_columns.json`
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
from src.cleaning.context import CleaningContext
from src.cleaning.steps.registry import STEP_BUILDERS
from src.input_output.parquet import write_polars_parquet
from src.schemas.silver.cps_silver import column_descriptions, validate_cps_silver

log = structlog.get_logger(__name__)

RUN_REPORT_NAME = "_RUN_REPORT.json"
COLUMNS_NAME = "cps_silver_columns.json"


@dataclass(frozen=True)
class CpsSilverResult:
    """What a run wrote: parquet paths, rows per year and the hashes."""

    paths: dict[int, Path]
    rows: dict[int, int]
    bronze_sha256: dict[int, str]
    context_hash: str
    pipeline_hash: str


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def _bronze_files(bronze_dir: Path, years: Sequence[int] | None) -> dict[int, Path]:
    if years is None:
        files = {
            int(p.stem): p for p in bronze_dir.glob("[0-9][0-9][0-9][0-9].parquet")
        }
        return dict(sorted(files.items()))
    files = {year: bronze_dir / f"{year}.parquet" for year in sorted(set(years))}
    missing = [year for year, path in files.items() if not path.exists()]
    if missing:
        raise FileNotFoundError(f"no bronze file for years {missing} in {bronze_dir}")
    return files


def run_cps_silver_pipeline(
    bronze_dir: Path,
    config_dir: Path,
    out_dir: Path,
    years: Sequence[int] | None = None,
) -> CpsSilverResult:
    """Clean every bronze CPS year (or only `years`) into `out_dir`.

    Raises:
        ValueError: The pipeline is inconsistent with itself or the context, or
            a bronze file's YEAR values differ from its file name.
        FileNotFoundError: A requested year has no bronze file.
    """
    context = CleaningContext.from_config(
        config_dir=config_dir, source="ipums_cps_asec"
    )
    pipeline = Pipeline.from_config(config_dir / "pipeline.yaml", STEP_BUILDERS)
    issues = pipeline.validate_compatibility() + pipeline.validate_against_context(
        context
    )
    if issues:
        raise ValueError(f"pipeline.yaml is not internally consistent: {issues}")
    files = _bronze_files(bronze_dir, years)

    context_hash = context.compute_hash()
    pipeline_hash = pipeline.compute_hash()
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

    for year, bronze_file in files.items():
        bronze = pl.read_parquet(bronze_file)
        found = bronze["YEAR"].unique().to_list()
        if found != [year]:
            raise ValueError(
                f"{bronze_file.name}: YEAR values {found} differ from the file name"
            )
        silver, run_report = pipeline.apply(bronze, context)
        del bronze
        validate_cps_silver(silver)
        paths[year] = write_polars_parquet(silver, out_dir / f"{year}.parquet")
        rows[year] = silver.height
        hashes[year] = _sha256(bronze_file)
        per_year[str(year)] = {
            "context_hash": context_hash,
            "pipeline_hash": pipeline_hash,
            "bronze_sha256": hashes[year],
            "rows_out": silver.height,
            "steps": [asdict(step) for step in run_report.steps],
        }
        report = {
            "pipeline_name": pipeline.name,
            "context_hash": context_hash,
            "pipeline_hash": pipeline_hash,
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
    return CpsSilverResult(paths, rows, hashes, context_hash, pipeline_hash)
