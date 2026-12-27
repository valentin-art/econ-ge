"""O*NET 31.1 and CPS silver -> entry and knowledge tables in silver/occupations/.

D-126, D-127.
"""

import io
import zipfile
from collections.abc import Iterable
from pathlib import Path
from typing import NamedTuple

import polars as pl
import structlog

from src.pipelines.occupation_tasks_pipeline import load_task_settings
from src.transforms.occupations.crosswalk import LINKED_YEARS
from src.transforms.occupations.distance import feature_distance, wide_features
from src.transforms.occupations.onet import weighted_feature_mean
from src.transforms.occupations.onet31 import (
    education_scores,
    element_scores,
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
    fill_vectors,
    successor_cells,
    successor_links,
    successors,
)

logger = structlog.get_logger(__name__)

ENTRY_TABLE = "occ1990dd_entry.parquet"
KNOWLEDGE_TABLE = "occ1990dd_knowledge_distance.parquet"
ONET_ZIP = "db_31_1_csv.zip"
ONET_FOLDER = "db_31_1_csv"
CENSUS_SOC = "occ2018_soc2018.csv"
CENSUS_PAIRS = "occ2010_occ2018.csv"
MEASURES = ["required_education", "job_zone"]


def _read_onet(
    path: Path, name: str, schema: dict[str, type[pl.DataType]]
) -> pl.DataFrame:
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


def _log_successors(
    measure: str, lacking: Iterable[tuple[int, bool]], chosen: pl.DataFrame
) -> None:
    # The codes without a score of their own: filled, or still null.
    found = {row["code"]: row for row in chosen.to_dicts()}
    for code, filled in lacking:
        row = found.get(code, {})
        logger.info(
            "occupation_successors",
            measure=measure,
            code=code,
            successor=row.get("successor"),
            share=row.get("share"),
            filled=filled,
        )


def _entry_scores(archive: Path) -> pl.DataFrame:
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
    return pl.concat([education_scores(education), job_zone_scores(zones)])


def read_element_scores(archive: Path, name: str, scale: str) -> pl.DataFrame:
    """One scale of an element file of O*NET 31.1 (`knowledge.csv` and its like) by SOC."""
    scores = _read_onet(
        archive,
        name,
        {
            "O*NET-SOC Code": pl.String,
            "Element ID": pl.String,
            "Scale ID": pl.String,
            "Data Value": pl.Float64,
        },
    )
    return element_scores(scores, scale)


class OccupationLinks(NamedTuple):
    """What carries O*NET 31.1 scores to `occ1990dd`, directly or by a successor."""

    census: pl.DataFrame
    own: pl.DataFrame
    borrowed: pl.DataFrame
    chosen: pl.DataFrame


def load_occupation_links(
    silver_dir: Path, reference_dir: Path, crosswalk_path: Path, min_share: float
) -> OccupationLinks:
    """The Census reference files, and the links from the CPS silver (D-126, D-127).

    Raises:
        FileNotFoundError: a reference file or a silver year is missing.
    """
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
    crosswalk = pl.read_csv(
        crosswalk_path,
        columns=["start_year", "code", "occ1990dd"],
        schema_overrides={"code": pl.Int64, "occ1990dd": pl.Int64},
    )
    chosen = successors(workers)
    borrowed = successor_links(chosen, pairs, employment_by_occ2018(cells), min_share)
    return OccupationLinks(census, employment_links(crosswalk, cells), borrowed, chosen)


def own_and_borrowed(
    scores: pl.DataFrame,
    census_links: pl.DataFrame,
    own_links: pl.DataFrame,
    borrowed_links: pl.DataFrame,
) -> tuple[pl.DataFrame, pl.DataFrame]:
    """SOC scores by `occ1990dd`: the code's own, and its successor's."""
    by_occ2018 = weighted_feature_mean(scores, census_links)
    return (
        weighted_feature_mean(by_occ2018, own_links),
        weighted_feature_mean(by_occ2018, borrowed_links),
    )


def _entry_table(
    own: pl.DataFrame,
    borrowed: pl.DataFrame,
    codes: set[int],
    chosen: pl.DataFrame,
) -> pl.DataFrame:
    by_code = fill_missing(own, borrowed)
    entry = wide_features(by_code.drop("filled"), codes).select("occ1990dd", *MEASURES)
    for measure in MEASURES:
        filled = by_code.filter((pl.col("element") == measure) & pl.col("filled"))
        flag = f"{measure}_filled"
        entry = entry.with_columns(
            pl.col("occ1990dd").is_in(filled["code"].to_list()).alias(flag)
        )
        lacking = entry.filter(pl.col(flag) | pl.col(measure).is_null())
        _log_successors(measure, lacking.select("occ1990dd", flag).iter_rows(), chosen)
        missing = entry.filter(pl.col(measure).is_null())["occ1990dd"].to_list()
        if missing:
            logger.warning(
                "occupation_onet_missing",
                table=ENTRY_TABLE,
                measure=measure,
                codes=missing,
            )
    return entry


def _knowledge_table(
    own: pl.DataFrame,
    borrowed: pl.DataFrame,
    size: int,
    codes: set[int],
    chosen: pl.DataFrame,
) -> pl.DataFrame:
    by_code = fill_vectors(own, borrowed, size)
    filled = set(by_code.filter(pl.col("filled"))["code"])
    missing = sorted(codes - set(by_code["code"]))
    lacking = [(code, code in filled) for code in sorted(filled | set(missing))]
    _log_successors("knowledge", lacking, chosen)
    if missing:
        logger.warning("occupation_onet_missing", table=KNOWLEDGE_TABLE, codes=missing)
    distance = feature_distance(
        wide_features(by_code.drop("filled"), codes), "knowledge_distance"
    )
    return distance.with_columns(
        filled=pl.col("occ1990dd_from").is_in(list(filled))
        | pl.col("occ1990dd_to").is_in(list(filled))
    )


def build_occupation_entry(
    raw_dir: Path,
    silver_dir: Path,
    reference_dir: Path,
    crosswalk_path: Path,
    config_path: Path,
    out_dir: Path,
) -> list[Path]:
    """Build the entry requirement and knowledge distance tables.

    Args:
        raw_dir: data/raw/occupations.
        silver_dir: silver/cps.
        reference_dir: data/reference/occupations.
        crosswalk_path: config/cleaning/crosswalks/cps_occ1990dd.csv.
        config_path: config/cleaning/occupations/tasks.yaml.
        out_dir: silver/occupations.

    Raises:
        FileNotFoundError: an input is missing.
        ValueError: the settings, the scores or the SOC codes are invalid, or a
            knowledge feature is constant.
    """
    settings = load_task_settings(config_path)
    links = load_occupation_links(
        silver_dir, reference_dir, crosswalk_path, settings.successor_min_share
    )
    archive = raw_dir / ONET_ZIP
    entry_scores = _entry_scores(archive)
    knowledge = read_element_scores(archive, "knowledge.csv", settings.onet_scale)
    recode = pl.read_csv(raw_dir / "acemoglu_autor_table5" / "occ1990dd-recode.csv")
    codes = set(recode["occ1990dd"])

    census_links = soc_links([*entry_scores["code"], *knowledge["code"]], links.census)
    carried = (census_links, links.own, links.borrowed)
    entry = _entry_table(*own_and_borrowed(entry_scores, *carried), codes, links.chosen)
    distance = _knowledge_table(
        *own_and_borrowed(knowledge, *carried),
        knowledge["element"].n_unique(),
        codes,
        links.chosen,
    )

    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for table, name in [(entry, ENTRY_TABLE), (distance, KNOWLEDGE_TABLE)]:
        path = out_dir / name
        table.write_parquet(path)
        logger.info("occupation_table_written", path=str(path), rows=table.height)
        written.append(path)
    return written
