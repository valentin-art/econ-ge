"""CPS silver and the code table -> occupation diagnostics as CSV."""

from pathlib import Path

import polars as pl
import structlog

from src.transforms.occupations import mobility
from src.transforms.occupations.report import (
    SILVER_COLUMNS,
    ambiguity,
    code_jumps,
    coverage,
    group_shares,
    occupation_cells,
)

logger = structlog.get_logger(__name__)


def _scan_year(path: Path) -> pl.LazyFrame:
    silver = pl.scan_parquet(path)
    required = set(SILVER_COLUMNS) | set(mobility.SILVER_COLUMNS)
    missing = sorted(required - set(silver.collect_schema().names()))
    if missing:
        raise ValueError(f"{path} lacks {missing}: rebuild silver")
    return silver


def _mobility(paths: list[Path]) -> pl.DataFrame:
    """Holds two years at a time."""
    rows, classes = [], []
    earlier, earlier_year = None, None
    for path in paths:
        year = int(path.stem)
        silver = _scan_year(path).select(mobility.SILVER_COLUMNS).collect()
        rows.append(mobility.within_interview(silver, year))
        if earlier is not None and earlier_year == year - 1:
            rows.append(mobility.between_surveys(earlier, silver, year))
        classes.append(
            silver.select(
                pl.lit(year).alias("year"), pl.col("occ_class").cast(pl.String)
            ).unique()
        )
        earlier, earlier_year = silver, year
    return mobility.mark_classification_changes(pl.concat(rows), pl.concat(classes))


def build_occupation_report(
    silver_dir: Path, code_table_path: Path, out_dir: Path
) -> list[Path]:
    """Write the reports of one silver folder.

    Args:
        silver_dir: silver/<config>.
        code_table_path: config/cleaning/crosswalks/cps_occ1990dd.csv.
        out_dir: outputs/occupations/<config>.

    Raises:
        FileNotFoundError: no silver years or no code table.
        ValueError: a silver year lacks a column.
    """
    # The folder also holds sidecar files.
    paths = sorted(p for p in silver_dir.glob("*.parquet") if p.stem.isdigit())
    if not paths:
        raise FileNotFoundError(f"no silver years in {silver_dir}")
    code_table = pl.read_csv(code_table_path, infer_schema_length=None)
    cells = pl.concat(occupation_cells(_scan_year(path)).collect() for path in paths)

    reports = {
        "coverage.csv": coverage(cells),
        "group_shares.csv": group_shares(cells),
        "code_jumps.csv": code_jumps(cells),
        "ambiguity.csv": ambiguity(cells, code_table),
        "mobility.csv": _mobility(paths),
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for name, table in reports.items():
        path = out_dir / name
        table.write_csv(path)
        logger.info("occupation_report_written", path=str(path), rows=table.height)
        written.append(path)
    return written
