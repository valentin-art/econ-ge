import math
from pathlib import Path

import pandas as pd
import polars as pl
import pytest
from structlog.testing import capture_logs

from src.pipelines.occupation_tasks_pipeline import build_occupation_tasks

SETTINGS = "floor_year: 1980\nfloor_percentile: 0.05\n"


def _inputs(root: Path, settings: str = SETTINGS) -> dict[str, Path]:
    raw, silver = root / "raw", root / "silver"
    dorn = raw / "dorn" / "occ1990dd_task_alm"
    recode = raw / "acemoglu_autor_table5"
    for folder in [dorn, recode, silver]:
        folder.mkdir(parents=True)
    pd.DataFrame(
        {
            "occ1990dd": [4.0, 7.0, 8.0],
            "task_abstract": [2.0, 1.0, 4.0],
            "task_routine": [3.0, 3.0, 3.0],
            "task_manual": [0.0, 0.5, 2.0],
        }
    ).to_stata(dorn / "occ1990dd_task_alm.dta", write_index=False)
    pl.DataFrame({"occ1990dd": [4, 7, 8]}).write_csv(recode / "occ1990dd-recode.csv")
    # Shares by code: 4 -> 0.02, 7 -> 0.08, 8 -> 0.90.
    pl.DataFrame(
        {
            "survey_year": [1980] * 3,
            "weight": [2.0, 8.0, 90.0],
            "EMPSTAT": [10] * 3,
            "WKSWORK2": [6] * 3,
            "OCC": [1, 2, 3],
            "OCCLY": [1, 2, 3],
            "occ1990dd": [4, 7, 8],
            "occ1990dd_ly": [4, 7, 8],
            "occ_class": ["1970"] * 3,
            "occ_group": [1] * 3,
            "occ_group_ly": [1] * 3,
        }
    ).write_parquet(silver / "1980.parquet")
    config = root / "tasks.yaml"
    config.write_text(settings, encoding="utf-8")
    return {
        "raw_dir": raw,
        "silver_dir": silver,
        "config_path": config,
        "out_dir": root / "out",
    }


def test_builds_the_task_table(tmp_path):
    paths = _inputs(tmp_path)

    with capture_logs() as logs:
        written = build_occupation_tasks(**paths)

    assert written == [paths["out_dir"] / "occ1990dd_tasks.parquet"]
    tasks = pl.read_parquet(written[0])
    assert tasks.schema == pl.Schema(
        {
            "occ1990dd": pl.Int16,
            "task_abstract": pl.Float64,
            "task_routine": pl.Float64,
            "task_manual": pl.Float64,
            "floored_abstract": pl.Boolean,
            "floored_manual": pl.Boolean,
            "rti": pl.Float64,
        }
    )
    # Abstract sorted 1 (code 7, 0.08): floor 1. Manual sorted 0 (0.02), 0.5 (0.10):
    # floor 0.5.
    assert tasks["floored_abstract"].to_list() == [False, False, False]
    assert tasks["floored_manual"].to_list() == [True, False, False]
    assert tasks["rti"].to_list() == pytest.approx(
        [
            math.log(3.0 / (0.5 * 2.0)),
            math.log(3.0 / (0.5 * 1.0)),
            math.log(3.0 / (2.0 * 4.0)),
        ]
    )
    floors = [
        (log["index"], log["value"], log["codes"])
        for log in logs
        if log["event"] == "occupation_task_floor"
    ]
    assert floors == [("abstract", 1.0, 0), ("manual", 0.5, 1)]


def test_a_missing_silver_year_names_the_job(tmp_path):
    paths = _inputs(tmp_path, "floor_year: 1981\nfloor_percentile: 0.05\n")

    with pytest.raises(FileNotFoundError, match="src.jobs.clean_cps_silver"):
        build_occupation_tasks(**paths)


@pytest.mark.parametrize(
    "settings",
    [
        SETTINGS + "floor_index: manual\n",
        "floor_year: 1980\nfloor_percentile: 0\n",
        "floor_year: 1980\nfloor_percentile: 1\n",
    ],
)
def test_invalid_settings_are_refused(tmp_path, settings):
    with pytest.raises(ValueError, match="floor_"):
        build_occupation_tasks(**_inputs(tmp_path, settings))
