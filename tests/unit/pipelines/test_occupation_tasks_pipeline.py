import math
from pathlib import Path

import pandas as pd
import polars as pl
import pytest
from structlog.testing import capture_logs

from src.pipelines.occupation_tasks_pipeline import (
    build_occupation_tasks,
    load_task_settings,
    occ2000_features,
)

FLOOR = "floor_year: 1980\nfloor_percentile: 0.05\n"
FEATURES = "task_domains: [abilities, work_activities]\nonet_scale: IM\n"
SHARE = "successor_min_share: 0.5\n"
SETTINGS = FLOOR + FEATURES + SHARE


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
    _distance_inputs(raw)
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


def _onet_text(path: Path, element: str, values: dict[str, float]) -> None:
    pl.DataFrame(
        {
            "O*NET-SOC Code": list(values),
            "Element ID": [element] * len(values),
            "Element Name": ['An "element"'] * len(values),
            "Scale ID": ["IM"] * len(values),
            "Data Value": list(values.values()),
            "Recommend Suppress": ["Y"] * len(values),
        }
    ).write_csv(path, separator="\t", quote_style="never")


def _distance_inputs(raw: Path) -> None:
    archive = raw / "onet_acemoglu_autor"
    dorn = raw / "dorn" / "occ2000_occ1990dd"
    for folder in [archive, dorn]:
        folder.mkdir(parents=True)
    codes = ["11-1000.00", "12-1000.00", "13-1000.00"]
    _onet_text(archive / "Abilities.txt", "1.A", dict(zip(codes, [2.0, 4.0, 3.0])))
    _onet_text(
        archive / "Work Activities.txt", "4.A", dict(zip(codes, [4.0, 2.0, 3.0]))
    )
    pd.DataFrame(
        {
            "soc2000": [111000, 121000, 131000, 131000],
            "occ2000": [10, 20, 30, 40],
            "socwt": [1.0, 1.0, 1.0, 1.0],
        }
    ).to_stata(archive / "soc-census-weights.dta", write_index=False)
    # The archive's own target would send 10 to 8; 40 has no target in Dorn's table.
    pd.DataFrame(
        {
            "occ2000": [10, 20, 30, 40],
            "occ1990dd": [8.0, 7.0, 4.0, 4.0],
            "lswt": [1.0, 1.0, 1.0, 1.0],
        }
    ).to_stata(archive / "census-2000-1990dd-weights.dta", write_index=False)
    pd.DataFrame({"occ": [10, 20, 30, 40], "occ1990dd": [4, 7, 7, 999]}).to_stata(
        dorn / "occ2000_occ1990dd.dta", write_index=False
    )


def test_builds_the_task_table(tmp_path):
    paths = _inputs(tmp_path)

    with capture_logs() as logs:
        written = build_occupation_tasks(**paths)

    assert written == [
        paths["out_dir"] / "occ1990dd_tasks.parquet",
        paths["out_dir"] / "occ1990dd_task_distance.parquet",
    ]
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


def test_builds_the_distance_table(tmp_path):
    paths = _inputs(tmp_path)

    with capture_logs() as logs:
        written = build_occupation_tasks(**paths)

    distance = pl.read_parquet(written[1])
    assert distance.schema == pl.Schema(
        {
            "occ1990dd_from": pl.Int16,
            "occ1990dd_to": pl.Int16,
            "task_distance": pl.Float64,
        }
    )
    # 4 takes 10 (2, 4); 7 the mean of 20 (4, 2) and 30 (3, 3), so (3.5, 2.5); 8 has
    # no occupation. Two codes standardize to opposite vectors.
    assert distance.rows() == [
        (4, 4, 0.0),
        (4, 7, pytest.approx(1.0)),
        (4, 8, None),
        (7, 4, pytest.approx(1.0)),
        (7, 7, 0.0),
        (7, 8, None),
        (8, 4, None),
        (8, 7, None),
        (8, 8, None),
    ]
    warnings = {log["event"]: log for log in logs if log["log_level"] == "warning"}
    assert warnings["occupation_occ2000_dropped"]["codes"] == [40]
    missing = warnings["occupation_onet_missing"]
    assert (missing["table"], missing["codes"]) == (
        "occ1990dd_task_distance.parquet",
        [8],
    )


def _soc_weights(
    raw: Path, soc: list[int], occ2000: list[int], socwt: list[float]
) -> None:
    pd.DataFrame({"soc2000": soc, "occ2000": occ2000, "socwt": socwt}).to_stata(
        raw / "onet_acemoglu_autor" / "soc-census-weights.dta", write_index=False
    )


def test_soc_scores_reach_the_census_code_by_socwt(tmp_path):
    paths = _inputs(tmp_path)
    _soc_weights(
        paths["raw_dir"], [111000, 121000, 131000], [10, 20, 20], [1.0, 1.0, 3.0]
    )
    settings = load_task_settings(paths["config_path"])

    features, _ = occ2000_features(paths["raw_dir"], settings, {4, 7, 8})

    # 1.A: (4 * 1 + 3 * 3) / 4; 4.A: (2 * 1 + 3 * 3) / 4.
    assert sorted(features.filter(code=20).select("element", "value").rows()) == [
        ("1.A", 3.25),
        ("4.A", 2.75),
    ]


def test_an_soc_without_a_census_code_is_logged(tmp_path):
    paths = _inputs(tmp_path)
    _soc_weights(paths["raw_dir"], [111000, 121000], [10, 20], [1.0, 1.0])
    settings = load_task_settings(paths["config_path"])

    with capture_logs() as logs:
        occ2000_features(paths["raw_dir"], settings, {4, 7, 8})

    assert [(log["event"], log["log_level"], log["codes"]) for log in logs] == [
        ("occupation_soc_dropped", "warning", [131000])
    ]


def test_a_missing_silver_year_names_the_job(tmp_path):
    paths = _inputs(
        tmp_path, "floor_year: 1981\nfloor_percentile: 0.05\n" + FEATURES + SHARE
    )

    with pytest.raises(FileNotFoundError, match="src.jobs.clean_cps_silver"):
        build_occupation_tasks(**paths)


@pytest.mark.parametrize(
    ("settings", "key"),
    [
        (SETTINGS + "floor_index: manual\n", "floor_index"),
        (
            "floor_year: 1980\nfloor_percentile: 0\n" + FEATURES + SHARE,
            "floor_percentile",
        ),
        (
            "floor_year: 1980\nfloor_percentile: 1\n" + FEATURES + SHARE,
            "floor_percentile",
        ),
        (FLOOR + "task_domains: [skills]\nonet_scale: IM\n" + SHARE, "task_domains"),
        (FLOOR + "task_domains: []\nonet_scale: IM\n" + SHARE, "task_domains"),
        (FLOOR + "task_domains: [abilities]\nonet_scale: im\n" + SHARE, "onet_scale"),
        (FLOOR + FEATURES + "successor_min_share: 0\n", "successor_min_share"),
        (FLOOR + FEATURES + "successor_min_share: 1.5\n", "successor_min_share"),
    ],
)
def test_invalid_settings_are_refused(tmp_path, settings, key):
    with pytest.raises(ValueError, match=key):
        build_occupation_tasks(**_inputs(tmp_path, settings))
