"""O*NET 31.1 and CPS silver -> entry requirements in silver/occupations/ (D-126, D-127)."""

import io
import zipfile
from pathlib import Path

import polars as pl
import structlog

from src.pipelines.occupation_tasks_pipeline import load_task_settings
from src.transforms.occupations.crosswalk import LINKED_YEARS
from src.transforms.occupations.distance import wide_features
from src.transforms.occupations.onet import weighted_feature_mean
from src.transforms.occupations.onet31 import (
    education_scores,
    employment_by_occ2018,
    employment_links,
    job_zone_scores,
    soc_links,
)
from src.transforms.occupations.report import SILVER_COLUMNS, occupation_cells
from src.transforms.occupations.successors import (
    SILVER_COLUMNS as SUCCESSOR_COLUMNS,
)
from src.transforms.occupations.successors import (
    SUCCESSOR_YEARS,
    fill_missing,
    successor_cells,
    successor_links,
    successors,
)

logger = structlog.get_logger(__name__)

ENTRY_TABLE = "occ1990dd_entry.parquet"
ONET_ZIP = "db_31_1_csv.zip"
ONET_FOLDER = "db_31_1_csv"
CENSUS_SOC = "occ2018_soc2018.csv"
CENSUS_PAIRS = "occ2010_occ2018.csv"
MEASURES = ["required_education", "job_zone"]


def _read_onet(path: Path, name: str, schema: dict[str, type[pl.DataType]]):
    # Only the columns of `schema`: others hold blanks among numbers.
    with zipfile.ZipFile(path) as archive:
        data = archive.read(f"{ONET_FOLDER}/{name}")
    return pl.read_csv(io.BytesIO(data), columns=list(schema), schema_overrides=schema)


def _silver_years(silver_dir: Path, years: tuple[int, int]) -> list[pl.LazyFrame]:
    paths = [silver_dir / f"{year}.parquet" for year in range(years[0], years[1] + 1)]
    missing = [str(path) for path in paths if not path.exists()]
    if missing:
        raise FileNotFoundError(
            f"{', '.join(missing)} missing: run `uv run python -m src.jobs.clean_cps_silver`"
        )
    return [pl.scan_parquet(path) for path in paths]


def _log_successors(entry: pl.DataFrame, measure: str, chosen: pl.DataFrame) -> None:
    # The codes without a score of their own: filled, or still null.
    flag = f"{measure}_filled"
    lacking = entry.filter(pl.col(flag) | pl.col(measure).is_null())
    found = {row["code"]: row for row in chosen.to_dicts()}
    for code, filled in lacking.select("occ1990dd", flag).iter_rows():
        row = found.get(code, {})
        logger.info(
            "occupation_successors",
            measure=measure,
            code=code,
            successor=row.get("successor"),
            share=row.get("share"),
            filled=filled,
        )


def build_occupation_entry(
    raw_dir: Path,
    silver_dir: Path,
    reference_dir: Path,
    crosswalk_path: Path,
    config_path: Path,
    out_dir: Path,
) -> list[Path]:
    """Build the entry requirement table.

    Args:
        raw_dir: data/raw/occupations.
        silver_dir: silver/cps.
        reference_dir: data/reference/occupations.
        crosswalk_path: config/cleaning/crosswalks/cps_occ1990dd.csv.
        config_path: config/cleaning/occupations/tasks.yaml.
        out_dir: silver/occupations.

    Raises:
        FileNotFoundError: an input is missing.
        ValueError: the settings, the scores or the SOC codes are invalid.
    """
    settings = load_task_settings(config_path)
    census_path = reference_dir / CENSUS_SOC
    if not census_path.exists():
        raise FileNotFoundError(
            f"{census_path} is missing: see config/cleaning/occupations/README.md"
        )
    census = pl.read_csv(
        census_path, schema={"occ2018": pl.Int64, "soc2018": pl.String}
    )
    pairs_path = reference_dir / CENSUS_PAIRS
    if not pairs_path.exists():
        raise FileNotFoundError(
            f"{pairs_path} is missing: see config/cleaning/crosswalks/README.md"
        )
    pairs = pl.read_csv(pairs_path, schema={"occ2010": pl.Int64, "occ2018": pl.Int64})
    cells = pl.concat(
        occupation_cells(silver.select(SILVER_COLUMNS))
        for silver in _silver_years(silver_dir, LINKED_YEARS)
    ).collect()
    workers = pl.concat(
        successor_cells(silver.select(SUCCESSOR_COLUMNS))
        for silver in _silver_years(silver_dir, SUCCESSOR_YEARS)
    ).collect()
    archive = raw_dir / ONET_ZIP
    education = _read_onet(
        archive,
        "education.csv",
        {
            "O*NET-SOC Code": pl.String,
            "Element ID": pl.String,
            "Scale ID": pl.String,
            "Category": pl.Int64,
            "Data Value": pl.Float64,
        },
    )
    zones = _read_onet(
        archive,
        "job_zones.csv",
        {"O*NET-SOC Code": pl.String, "Job Zone": pl.Int64},
    )
    scores = pl.concat([education_scores(education), job_zone_scores(zones)])
    crosswalk = pl.read_csv(
        crosswalk_path,
        columns=["start_year", "code", "occ1990dd"],
        schema_overrides={"code": pl.Int64, "occ1990dd": pl.Int64},
    )
    recode = pl.read_csv(raw_dir / "acemoglu_autor_table5" / "occ1990dd-recode.csv")

    by_occ2018 = weighted_feature_mean(scores, soc_links(scores["code"], census))
    own = weighted_feature_mean(by_occ2018, employment_links(crosswalk, cells))
    chosen = successors(workers)
    links = successor_links(
        chosen, pairs, employment_by_occ2018(cells), settings.successor_min_share
    )
    by_code = fill_missing(own, weighted_feature_mean(by_occ2018, links))
    entry = wide_features(by_code.drop("filled"), set(recode["occ1990dd"])).select(
        "occ1990dd", *MEASURES
    )
    for measure in MEASURES:
        filled = by_code.filter((pl.col("element") == measure) & pl.col("filled"))
        entry = entry.with_columns(
            pl.col("occ1990dd")
            .is_in(filled["code"].to_list())
            .alias(f"{measure}_filled")
        )
        _log_successors(entry, measure, chosen)
        missing = entry.filter(pl.col(measure).is_null())["occ1990dd"].to_list()
        if missing:
            logger.warning(
                "occupation_onet_missing",
                table=ENTRY_TABLE,
                measure=measure,
                codes=missing,
            )

    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / ENTRY_TABLE
    entry.write_parquet(path)
    logger.info("occupation_table_written", path=str(path), rows=entry.height)
    return [path]
