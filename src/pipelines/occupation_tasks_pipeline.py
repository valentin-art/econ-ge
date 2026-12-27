"""Published task scores and CPS silver -> tables in silver/occupations/ (D-128)."""

from pathlib import Path

import polars as pl
import structlog
import yaml
from pandas.io.stata import StataReader
from pydantic import BaseModel, ConfigDict, Field

from src.transforms.occupations.tasks import (
    check_scores,
    employment_by_code,
    employment_floor,
    routineness,
)

logger = structlog.get_logger(__name__)

TASK_TABLE = "occ1990dd_tasks.parquet"


class OccupationTaskSettings(BaseModel):
    """config/cleaning/occupations/tasks.yaml."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    floor_year: int
    floor_percentile: float = Field(gt=0, lt=1)


def _read_scores(path: Path) -> pl.DataFrame:
    # `pd.read_stata` is typed as possibly returning a reader.
    with StataReader(path) as reader:
        scores = reader.read(convert_categoricals=False)
    return pl.from_pandas(scores, nan_to_null=True)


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
    settings = OccupationTaskSettings.model_validate(
        yaml.safe_load(config_path.read_text(encoding="utf-8"))
    )
    silver_path = silver_dir / f"{settings.floor_year}.parquet"
    if not silver_path.exists():
        raise FileNotFoundError(
            f"{silver_path} is missing: run `uv run python -m src.jobs.clean_cps_silver`"
        )
    recode = pl.read_csv(raw_dir / "acemoglu_autor_table5" / "occ1990dd-recode.csv")
    scores = check_scores(
        _read_scores(
            raw_dir / "dorn" / "occ1990dd_task_alm" / "occ1990dd_task_alm.dta"
        ),
        set(recode["occ1990dd"]),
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

    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / TASK_TABLE
    tasks.write_parquet(path)
    logger.info("occupation_table_written", path=str(path), rows=tasks.height)
    return [path]
