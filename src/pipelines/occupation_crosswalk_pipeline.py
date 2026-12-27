"""Published occupation files -> the code and group tables in crosswalks/ (D-121)."""

from pathlib import Path

import polars as pl
import structlog
from pandas.io.stata import StataReader

from src.transforms.occupations.crosswalk import (
    DORN_YEARS,
    build_code_table,
    build_group_table,
)

logger = structlog.get_logger(__name__)

CODE_TABLE = "cps_occ1990dd.csv"
GROUP_TABLE = "occ1990dd_group.csv"


def _read_dorn(raw_dir: Path, census_year: int) -> pl.DataFrame:
    name = f"occ{census_year}_occ1990dd"
    # Value labels would replace the codes by their text.
    # `pd.read_stata` is typed as possibly returning a reader.
    with StataReader(raw_dir / "dorn" / name / f"{name}.dta") as reader:
        return pl.from_pandas(reader.read(convert_categoricals=False))


def build_occupation_crosswalk(raw_dir: Path, out_dir: Path) -> list[Path]:
    """Build both tables from `raw_dir` (data/raw/occupations) into `out_dir`."""
    recode = pl.read_csv(raw_dir / "acemoglu_autor_table5" / "occ1990dd-recode.csv")
    groups = build_group_table(recode)
    codes = build_code_table(
        {year: _read_dorn(raw_dir, year) for year in DORN_YEARS},
        valid_codes=set(recode["occ1990dd"]),
    )

    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for table, name in [(codes, CODE_TABLE), (groups, GROUP_TABLE)]:
        path = out_dir / name
        table.write_csv(path)
        logger.info("occupation_table_written", path=str(path), rows=table.height)
        written.append(path)
    return written
