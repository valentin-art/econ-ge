"""Task tables in silver/occupations/ against other sources -> correlations.csv."""

from pathlib import Path

import polars as pl
import structlog

from src.pipelines.occupation_entry_pipeline import (
    ONET_ZIP,
    load_occupation_links,
    own_and_borrowed,
    read_element_scores,
)
from src.pipelines.occupation_tasks_pipeline import (
    DISTANCE_TABLE,
    TASK_TABLE,
    OccupationTaskSettings,
    load_task_settings,
    occ2000_features,
    read_stata,
)
from src.transforms.occupations.crosswalk import clean_dorn_table
from src.transforms.occupations.distance import feature_distance, wide_features
from src.transforms.occupations.onet import weighted_feature_mean
from src.transforms.occupations.onet31 import soc_links
from src.transforms.occupations.successors import fill_vectors
from src.transforms.occupations.task_checks import (
    COMPOSITES,
    complete_units,
    correlations,
    rti_onet,
)

logger = structlog.get_logger(__name__)

CORRELATION_TABLE = "correlations.csv"
DOT_FEATURES = ["math", "dcp", "sts", "finger", "ehf"]


def _composites(
    raw_dir: Path, settings: OccupationTaskSettings, codes: set[int]
) -> pl.DataFrame:
    by_occ2000, links = occ2000_features(raw_dir, settings, codes)
    scored = complete_units(by_occ2000)["code"].unique()
    # Not the file's own `occ1990dd`, which is wrong for several codes.
    values = (
        read_stata(
            raw_dir / "onet_acemoglu_autor" / "onet-task-occ2000.dta",
            ["occ2000", *COMPOSITES],
        )
        .select(
            pl.col("occ2000").cast(pl.Int64).alias("code"),
            pl.col(COMPOSITES).cast(pl.Float64),
        )
        .filter(pl.col("code").is_in(scored.implode()))
        .unpivot(index="code", variable_name="element")
    )
    return rti_onet(wide_features(weighted_feature_mean(values, links), codes))


def _dot_distance(raw_dir: Path, codes: set[int]) -> pl.DataFrame:
    name = "occ1990_occ1990dd"
    dorn = clean_dorn_table(read_stata(raw_dir / "dorn" / name / f"{name}.dta"), codes)
    links = dorn.drop_nulls("occ1990dd").select(
        "code", pl.col("occ1990dd").alias("target"), weight=pl.lit(1.0)
    )
    values = (
        read_stata(raw_dir / "dot_alm" / "dot77-8090.dta", ["occ8090", *DOT_FEATURES])
        .select(
            pl.col("occ8090").cast(pl.Int64).alias("code"),
            pl.col(DOT_FEATURES).cast(pl.Float64),
        )
        .unpivot(index="code", variable_name="element")
    )
    dropped = sorted(set(values["code"]) - set(links["code"]))
    if dropped:
        logger.warning("occupation_occ1990_dropped", codes=dropped)
    features = wide_features(weighted_feature_mean(values, links), codes)
    return feature_distance(features, "dot_distance")


def _onet31_distance(
    raw_dir: Path,
    silver_dir: Path,
    reference_dir: Path,
    crosswalk_path: Path,
    settings: OccupationTaskSettings,
    codes: set[int],
) -> pl.DataFrame:
    links = load_occupation_links(
        silver_dir, reference_dir, crosswalk_path, settings.successor_min_share
    )
    scores = pl.concat(
        read_element_scores(raw_dir / ONET_ZIP, f"{domain}.csv", settings.onet_scale)
        for domain in settings.task_domains
    )
    census_links = soc_links(scores["code"].to_list(), links.census)
    own, borrowed = own_and_borrowed(scores, census_links, links.own, links.borrowed)
    filled = fill_vectors(own, borrowed, scores["element"].n_unique())
    features = wide_features(filled.drop("filled"), codes)
    return feature_distance(features, "onet31_distance")


def build_occupation_task_report(
    raw_dir: Path,
    silver_dir: Path,
    tables_dir: Path,
    reference_dir: Path,
    crosswalk_path: Path,
    config_path: Path,
    out_dir: Path,
) -> pl.DataFrame:
    """Write and return the correlations of the task measures with the other sources.

    Args:
        raw_dir: data/raw/occupations.
        silver_dir: silver/cps.
        tables_dir: silver/occupations.
        reference_dir: data/reference/occupations.
        crosswalk_path: config/cleaning/crosswalks/cps_occ1990dd.csv.
        config_path: config/cleaning/occupations/tasks.yaml.
        out_dir: outputs/occupations/tasks.

    Raises:
        FileNotFoundError: an input is missing.
        ValueError: the settings or a source are invalid, or a feature is constant.
    """
    settings = load_task_settings(config_path)
    paths = [tables_dir / TASK_TABLE, tables_dir / DISTANCE_TABLE]
    missing = [str(path) for path in paths if not path.exists()]
    if missing:
        raise FileNotFoundError(
            f"{', '.join(missing)} missing: run `uv run python -m src.jobs.build_occupation_tasks`"
        )
    tasks, distance = (pl.read_parquet(path) for path in paths)
    recode = pl.read_csv(raw_dir / "acemoglu_autor_table5" / "occ1990dd-recode.csv")
    codes = set(recode["occ1990dd"])

    by_code = tasks.join(
        _composites(raw_dir, settings, codes), on="occ1990dd", how="left"
    )
    pair = ["occ1990dd_from", "occ1990dd_to"]
    onet31 = _onet31_distance(
        raw_dir, silver_dir, reference_dir, crosswalk_path, settings, codes
    )
    by_pair = distance.join(_dot_distance(raw_dir, codes), on=pair, how="left").join(
        onet31, on=pair, how="left"
    )
    table = correlations(by_code, by_pair)

    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / CORRELATION_TABLE
    table.write_csv(path)
    logger.info("occupation_table_written", path=str(path), rows=table.height)
    return table
