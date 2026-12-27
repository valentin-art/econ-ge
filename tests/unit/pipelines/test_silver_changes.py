import json
import math
import shutil
from pathlib import Path

import polars as pl
import pytest
import structlog
import yaml
from occupation_stub import CROSSWALKS

from src.pipelines import silver_changes
from src.pipelines.cps_silver_pipeline import run_cps_silver_pipeline
from src.pipelines.silver_changes import changes_from_previous

CONFIG_ROOT = Path(__file__).resolve().parents[3] / "config" / "cleaning"
EVENT = "cps_silver_values_changed"


@pytest.fixture(autouse=True)
def _fresh_logger(monkeypatch: pytest.MonkeyPatch) -> None:
    # An earlier job test may have configured structlog to cache loggers; a cached
    # one blinds capture_logs even after the reset.
    structlog.reset_defaults()
    monkeypatch.setattr(silver_changes, "log", structlog.get_logger())


def _changes(tmp_path: Path, old: pl.DataFrame, new: pl.DataFrame) -> dict:
    path = tmp_path / "old.parquet"
    old.write_parquet(path)
    changes = changes_from_previous(path, new)
    json.dumps(changes, allow_nan=False)
    return changes


OLD = pl.DataFrame(
    {
        "x": [1.0, 3.0, None, 4.0],
        "flag": [True, False, False, False],
        "text": ["a", "b", None, "d"],
    }
)


def test_first_build_and_identical_frame_have_no_changes(tmp_path: Path) -> None:
    assert changes_from_previous(tmp_path / "none.parquet", OLD) == {}
    assert _changes(tmp_path, OLD, OLD.clone()) == {}


def test_changed_null_share_and_boolean_mean(tmp_path: Path) -> None:
    # x keeps the mean of 1, 3, 4 (8/3) but loses its null; flag goes 1/4 -> 2/4;
    # text has a null share only, 1/4 -> 2/4.
    new = pl.DataFrame(
        {
            "x": [1.0, 3.0, 8 / 3, 4.0],
            "flag": [True, True, False, False],
            "text": ["z", None, None, "d"],
        }
    )

    assert _changes(tmp_path, OLD, new) == {
        "columns": {
            "x": {"null_share": {"old": 0.25, "new": 0.0}},
            "flag": {"mean": {"old": 0.25, "new": 0.5}},
            "text": {"null_share": {"old": 0.25, "new": 0.5}},
        }
    }


def test_lost_and_added_columns_and_a_dtype_change(tmp_path: Path) -> None:
    old = pl.DataFrame({"kept": [1, 3], "lost": ["a", "b"]})
    new = pl.DataFrame({"kept": [1.0, 3.0], "added": [True, False]})

    assert _changes(tmp_path, old, new) == {
        "columns": {
            "kept": {"dtype": {"old": "Int64", "new": "Float64"}},
            "lost": {"dtype": {"old": "String", "new": None}},
            "added": {"dtype": {"old": None, "new": "Boolean"}},
        }
    }


def test_changed_row_count_alone(tmp_path: Path) -> None:
    old = pl.DataFrame({"x": [2, 2]})

    assert _changes(tmp_path, old, pl.DataFrame({"x": [2, 2, 2]})) == {
        "rows": {"old": 2, "new": 3}
    }


@pytest.mark.parametrize(
    "old, new, changed",
    [
        (math.nan, math.nan, False),
        (1.0, math.nan, True),
        (math.inf, math.inf, False),
        # Relative 1e-9: 1e6 may move by 1e-3.
        (1e6, 1e6 + 1e-4, False),
        (1e6, 1e6 + 1e-2, True),
        (0.0, 0.0, False),
        # A relative tolerance gives a zero mean no slack.
        (0.0, 1e-12, True),
        (None, 0.0, True),
    ],
)
def test_mean_comparison(
    tmp_path: Path, old: float | None, new: float | None, changed: bool
) -> None:
    frames = [pl.DataFrame({"x": [v]}, schema={"x": pl.Float64}) for v in (old, new)]

    changes = _changes(tmp_path, *frames)

    assert ("mean" in changes.get("columns", {}).get("x", {})) is changed


def _bronze(year: int) -> pl.DataFrame:
    return pl.DataFrame(
        {
            "YEAR": [year] * 2,
            "SERIAL": [1, 2],
            "PERNUM": [1, 1],
            "HFLAG": [0, 1],
            "AGE": [30, 50],
            "POPSTAT": [1, 1],
            "ASECWT": [100.0, 100.0],
            "INCWAGE": [20000, 30000],
            "INCLONGJ": [0.0, 0.0],
            "OINCWAGE": [0.0, 0.0],
            "SRCEARN": [1, 1],
            "SEX": [1, 2],
            "CLASSWLY": [22, 22],
            "EDUC": [73, 111],
            "RACE": [100, 200],
            "UHRSWORKLY": [40, 40],
            "WKSWORK1": [52, 52],
            "WKSWORK2": [6, 6],
            "EMPSTAT": [10, 10],
            "AHRSWORKT": [40, 40],
            "FULLPART": [1, 1],
            "OCC": [1, 1],
            "OCCLY": [1, 1],
        }
    )


def test_rebuild_is_silent_until_a_step_changes_numbers(tmp_path: Path) -> None:
    bronze = tmp_path / "bronze"
    bronze.mkdir()
    for year in (2000, 2014):
        _bronze(year).write_parquet(bronze / f"{year}.parquet")
    config = tmp_path / "cps"
    shutil.copytree(CONFIG_ROOT / "cps", config)
    out = tmp_path / "silver"

    def run() -> tuple[list[dict], dict[str, dict]]:
        with structlog.testing.capture_logs() as logs:
            run_cps_silver_pipeline(
                bronze, config, out, crosswalks_dir=CROSSWALKS, years=[2000, 2014]
            )
        report = json.loads((out / "_RUN_REPORT.json").read_text())
        return [e for e in logs if e["event"] == EVENT], report["years"]

    for _ in ("first build", "identical rebuild"):
        warnings, years = run()
        assert warnings == []
        assert all("changes" not in entry for entry in years.values())

    pipeline = yaml.safe_load((config / "pipeline.yaml").read_text())
    pipeline["steps"] = [
        s for s in pipeline["steps"] if s["name"] != "split_sample_weight"
    ]
    (config / "pipeline.yaml").write_text(yaml.safe_dump(pipeline, sort_keys=False))

    warnings, years = run()

    assert len(warnings) == 1
    assert warnings[0]["log_level"] == "warning"
    assert "weight" in warnings[0]["columns"]
    assert set(map(tuple, warnings[0]["columns"].values())) == {(2014,)}
    assert warnings[0]["rows_changed"] == []
    assert "changes" not in years["2000"]
    # 100 * 0.625 and 100 * 0.375 average 50; without the step both rows weigh 100.
    assert years["2014"]["changes"]["columns"]["weight"] == {
        "mean": {"old": 50.0, "new": 100.0}
    }
    assert pl.read_parquet(out / "2014.parquet")["weight"].to_list() == [100.0, 100.0]
