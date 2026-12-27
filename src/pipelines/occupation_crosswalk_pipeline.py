"""Published occupation files and CPS bronze -> the tables in crosswalks/ (D-121)."""

from pathlib import Path

import polars as pl
import structlog
from pandas.io.stata import StataReader

from src.transforms.occupations.crosswalk import (
    DORN_YEARS,
    LINKED_YEARS,
    build_code_table,
    build_group_table,
    clean_dorn_table,
    extend_code_table,
    weighted_coverage,
)

logger = structlog.get_logger(__name__)

CODE_TABLE = "cps_occ1990dd.csv"
GROUP_TABLE = "occ1990dd_group.csv"
CODE_COLUMNS = ["OCC", "OCCLY", "OCC90LY", "OCC10LY"]


def _read_dorn(raw_dir: Path, census_year: int) -> pl.DataFrame:
    name = f"occ{census_year}_occ1990dd"
    # Value labels would replace the codes by their text.
    # `pd.read_stata` is typed as possibly returning a reader.
    with StataReader(raw_dir / "dorn" / name / f"{name}.dta") as reader:
        return pl.from_pandas(reader.read(convert_categoricals=False))


def _read_bronze(bronze_dir: Path) -> pl.DataFrame:
    """Code combinations by survey year, `worker_weight` over last year's workers."""
    first_year, last_year = DORN_YEARS[1960][0], LINKED_YEARS[1]
    frames = [
        pl.scan_parquet(path)
        .group_by(CODE_COLUMNS)
        .agg(
            pl.col("ASECWT")
            .filter(pl.col("WKSWORK2").is_between(1, 6))
            .sum()
            .alias("worker_weight")
        )
        .with_columns(pl.lit(int(path.stem)).alias("YEAR"))
        .collect()
        for path in sorted(bronze_dir.glob("*.parquet"))
        if path.stem.isdigit() and first_year <= int(path.stem) <= last_year
    ]
    if not frames:
        raise FileNotFoundError(f"no CPS bronze files in {bronze_dir}")
    return pl.concat(frames)


def build_occupation_crosswalk(
    raw_dir: Path, bronze_dir: Path, out_dir: Path
) -> list[Path]:
    """Build both tables from `raw_dir` (data/raw/occupations) and CPS bronze."""
    recode = pl.read_csv(raw_dir / "acemoglu_autor_table5" / "occ1990dd-recode.csv")
    groups = build_group_table(recode)
    valid_codes = set(recode["occ1990dd"])
    dorn = {year: _read_dorn(raw_dir, year) for year in DORN_YEARS}
    data = _read_bronze(bronze_dir)
    codes, left_out = extend_code_table(
        build_code_table(dorn, valid_codes),
        clean_dorn_table(dorn[1990], valid_codes),
        data,
    )

    filled = codes.filter(pl.col("route") == "occ90ly_fill")
    logger.info(
        "occupation_codes_filled",
        rows=filled.select("start_year", "code", "occ1990dd").rows(),
    )
    for (start, end), missing in left_out.items():
        if missing:
            logger.warning(
                "occupation_codes_left_out", years=f"{start}-{end}", codes=missing
            )
    for (start, end), share in weighted_coverage(codes, data).items():
        logger.info(
            "occupation_coverage", years=f"{start}-{end}", share=round(share, 5)
        )

    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for table, name in [(codes, CODE_TABLE), (groups, GROUP_TABLE)]:
        path = out_dir / name
        table.write_csv(path)
        logger.info("occupation_table_written", path=str(path), rows=table.height)
        written.append(path)
    return written
