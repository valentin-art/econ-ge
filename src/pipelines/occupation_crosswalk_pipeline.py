"""Published occupation files and CPS bronze -> the tables in crosswalks/ (D-121)."""

from pathlib import Path

import polars as pl
import structlog
import yaml
from pandas.io.stata import StataReader

from src.transforms.occupations.crosswalk import (
    DORN_YEARS,
    LINKED_YEARS,
    add_ambiguity_criteria,
    build_code_table,
    build_group_table,
    clean_dorn_table,
    extend_code_table,
    weighted_coverage,
)
from src.transforms.occupations.tp59 import SCHEMA as TP59_SCHEMA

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


def _read_min_share(config_path: Path) -> float:
    config = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    share = config.get("tp59_min_share")
    if not isinstance(share, int | float) or not 0 < share <= 1:
        raise ValueError(
            f"{config_path}: tp59_min_share must be in (0, 1], got {share!r}"
        )
    return share


def _read_reference(path: Path, schema: pl.Schema, made_by: str) -> pl.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"{path} is missing: {made_by}")
    return pl.read_csv(path, schema_overrides=schema)


def build_occupation_crosswalk(
    raw_dir: Path,
    bronze_dir: Path,
    reference_dir: Path,
    config_path: Path,
    out_dir: Path,
) -> list[Path]:
    """Build both tables from the published files and CPS bronze.

    Args:
        raw_dir: data/raw/occupations.
        bronze_dir: CPS bronze.
        reference_dir: data/reference/occupations.
        config_path: config/cleaning/occupations/crosswalk.yaml.
        out_dir: config/cleaning/crosswalks.

    Raises:
        FileNotFoundError: an input is missing.
        ValueError: `tp59_min_share` is not in (0, 1]; see the transforms.
    """
    min_share = _read_min_share(config_path)
    pairs = _read_reference(
        reference_dir / "occ2010_occ2018.csv",
        pl.Schema({"occ2010": pl.Int64, "occ2018": pl.Int64}),
        "export it by hand as config/cleaning/crosswalks/README.md says",
    )
    tp59 = _read_reference(
        reference_dir / "tp59_table1.csv",
        TP59_SCHEMA,
        "run `uv run python -m src.jobs.extract_tp59`",
    )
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
    for column, census_year in [("occ1970", 1970), ("occ1980", 1980)]:
        known = codes.filter(pl.col("start_year") == DORN_YEARS[census_year][0])
        unknown = set(tp59[column].drop_nulls()) - set(known["code"])
        if unknown:
            logger.warning("tp59_codes_unknown", column=column, codes=sorted(unknown))
    codes = add_ambiguity_criteria(codes, pairs, tp59, min_share)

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
