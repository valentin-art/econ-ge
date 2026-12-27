"""`pdftotext -bbox` words of Technical Paper 59 -> tp59_table1.csv (D-121).

The words come from `pdftotext -bbox -f 15 -l 45 tp59.pdf tp59_table1.bbox.html`.
"""

from pathlib import Path
from typing import NamedTuple

import polars as pl
import structlog

from src.transforms.occupations.tp59 import (
    SCHEMA,
    Failure,
    check_table,
    parse_table,
)

logger = structlog.get_logger(__name__)

TABLE = "tp59_table1.csv"
CORRECTIONS = "tp59_corrections.csv"


class Extraction(NamedTuple):
    path: Path
    passed: int
    failed: list[Failure]


def extract_tp59(bbox_path: Path, out_dir: Path) -> Extraction:
    """Write the categories that pass the checks; corrections are read from `out_dir`."""
    if not bbox_path.exists():
        raise FileNotFoundError(
            f"{bbox_path} not found; make it with "
            f"`pdftotext -bbox -f 15 -l 45 tp59.pdf {bbox_path.name}`"
        )
    parsed, broken, unparsed = parse_table(bbox_path.read_text(encoding="utf-8"))

    corrections_path = out_dir / CORRECTIONS
    corrections = None
    if corrections_path.exists():
        corrections = pl.read_csv(corrections_path, schema_overrides=SCHEMA)
    table, failed = check_table(parsed, broken, corrections)

    for line in unparsed:
        logger.warning("tp59_line_unparsed", pdf_page=line.pdf_page, text=line.text)
    for row in table.filter(pl.col("pct").is_null()).iter_rows(named=True):
        logger.warning(
            "tp59_percent_unreadable",
            occ1970=row["occ1970"],
            occ1980=row["occ1980"],
            sex=row["sex"],
            pdf_page=row["pdf_page"],
        )
    passed = table["occ1970"].n_unique()
    logger.info(
        "tp59_checked", passed=passed, failed=len(failed), unparsed=len(unparsed)
    )

    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / TABLE
    table.write_csv(path)
    return Extraction(path, passed, failed)
