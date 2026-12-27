"""Published task scores and CPS silver -> tables in silver/occupations/ (D-128)."""

from pathlib import Path
from typing import Literal

import polars as pl
import structlog
import yaml
from pandas.io.stata import StataReader
from pydantic import BaseModel, ConfigDict, Field

from src.transforms.occupations.crosswalk import clean_dorn_table
from src.transforms.occupations.distance import feature_distance, wide_features
from src.transforms.occupations.onet import (
    archive_scores,
    occ2000_links,
    weighted_feature_mean,
)
from src.transforms.occupations.tasks import (
    check_scores,
    employment_by_code,
    employment_floor,
    routineness,
)

logger = structlog.get_logger(__name__)

TASK_TABLE = "occ1990dd_tasks.parquet"
DISTANCE_TABLE = "occ1990dd_task_distance.parquet"
ARCHIVE_FILES = {
    "abilities": "Abilities.txt",
    "work_activities": "Work Activities.txt",
}


class OccupationTaskSettings(BaseModel):
    """config/cleaning/occupations/tasks.yaml."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    floor_year: int
    floor_percentile: float = Field(gt=0, lt=1)
    task_domains: list[Literal["abilities", "work_activities"]] = Field(min_length=1)
    onet_scale: Literal["IM", "LV"]
    successor_min_share: float = Field(gt=0, le=1)


def load_task_settings(config_path: Path) -> OccupationTaskSettings:
    return OccupationTaskSettings.model_validate(
        yaml.safe_load(config_path.read_text(encoding="utf-8"))
    )


def read_stata(path: Path, columns: list[str] | None = None) -> pl.DataFrame:
    # `pd.read_stata` is typed as possibly returning a reader.
    with StataReader(path) as reader:
        data = reader.read(convert_categoricals=False, columns=columns)
    return pl.from_pandas(data, nan_to_null=True)


def occ2000_features(
    raw_dir: Path, settings: OccupationTaskSettings, valid_codes: set[int]
) -> tuple[pl.DataFrame, pl.DataFrame]:
    """The archive's features by 2000 Census code, and the links to `occ1990dd`."""
    archive = raw_dir / "onet_acemoglu_autor"
    raw = pl.concat(
        pl.read_csv(
            archive / ARCHIVE_FILES[domain],
            separator="\t",
            quote_char=None,
            columns=["O*NET-SOC Code", "Element ID", "Scale ID", "Data Value"],
            schema_overrides={"Data Value": pl.Float64},
        )
        for domain in settings.task_domains
    )
    soc_links = read_stata(
        archive / "soc-census-weights.dta", ["soc2000", "occ2000", "socwt"]
    ).select(
        pl.col("soc2000").cast(pl.Int64).alias("code"),
        pl.col("occ2000").cast(pl.Int64).alias("target"),
        pl.col("socwt").cast(pl.Float64).alias("weight"),
    )
    weights = read_stata(
        archive / "census-2000-1990dd-weights.dta", ["occ2000", "lswt"]
    ).select(pl.col("occ2000").cast(pl.Int64), pl.col("lswt").cast(pl.Float64))
    dorn = clean_dorn_table(
        read_stata(raw_dir / "dorn" / "occ2000_occ1990dd" / "occ2000_occ1990dd.dta"),
        valid_codes,
    )

    scores = archive_scores(raw, settings.onet_scale)
    dropped = sorted(set(scores["code"]) - set(soc_links["code"]))
    if dropped:
        logger.warning("occupation_soc_dropped", codes=dropped)
    by_occ2000 = weighted_feature_mean(scores, soc_links)
    return by_occ2000, occ2000_links(weights, dorn)


def _task_distance(
    raw_dir: Path, settings: OccupationTaskSettings, valid_codes: set[int]
) -> pl.DataFrame:
    by_occ2000, links = occ2000_features(raw_dir, settings, valid_codes)
    dropped = sorted(set(by_occ2000["code"]) - set(links["code"]))
    if dropped:
        logger.warning("occupation_occ2000_dropped", codes=dropped)

    features = wide_features(weighted_feature_mean(by_occ2000, links), valid_codes)
    incomplete = features.filter(pl.any_horizontal(pl.exclude("occ1990dd").is_null()))[
        "occ1990dd"
    ].to_list()
    if incomplete:
        logger.warning(
            "occupation_onet_missing", table=DISTANCE_TABLE, codes=incomplete
        )
    return feature_distance(features, "task_distance")


def build_occupation_tasks(
    raw_dir: Path, silver_dir: Path, config_path: Path, out_dir: Path
) -> list[Path]:
    """Build the task tables.

    Args:
        raw_dir: data/raw/occupations.
        silver_dir: silver/cps.
        config_path: config/cleaning/occupations/tasks.yaml.
        out_dir: silver/occupations.

    Raises:
        FileNotFoundError: an input is missing.
        ValueError: the settings or the scores are invalid.
    """
    settings = load_task_settings(config_path)
    silver_path = silver_dir / f"{settings.floor_year}.parquet"
    if not silver_path.exists():
        raise FileNotFoundError(
            f"{silver_path} is missing: run `uv run python -m src.jobs.clean_cps_silver`"
        )
    recode = pl.read_csv(raw_dir / "acemoglu_autor_table5" / "occ1990dd-recode.csv")
    valid_codes = set(recode["occ1990dd"])
    scores = check_scores(
        read_stata(raw_dir / "dorn" / "occ1990dd_task_alm" / "occ1990dd_task_alm.dta"),
        valid_codes,
    )

    employment = employment_by_code(pl.scan_parquet(silver_path))
    floors = {
        index: employment_floor(
            scores, employment, f"task_{index}", settings.floor_percentile
        )
        for index in ["abstract", "manual"]
    }
    tasks = routineness(scores, floors["abstract"], floors["manual"])
    for index, value in floors.items():
        logger.info(
            "occupation_task_floor",
            index=index,
            value=value,
            codes=int(tasks[f"floored_{index}"].sum()),
        )

    distance = _task_distance(raw_dir, settings, valid_codes)

    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for table, name in [(tasks, TASK_TABLE), (distance, DISTANCE_TABLE)]:
        path = out_dir / name
        table.write_parquet(path)
        logger.info("occupation_table_written", path=str(path), rows=table.height)
        written.append(path)
    return written
