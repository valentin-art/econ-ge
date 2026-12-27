from pathlib import Path

import pandas as pd
import polars as pl
from structlog.testing import capture_logs

from src.pipelines.occupation_crosswalk_pipeline import build_occupation_crosswalk

RECODE = """occ1990dd,occ1990dd_desc,Recode,Recode_desc
4,"Chief executives, public administrators",11,Managers
472,"Animal caretakers, except farm",40,Agriculture
"""


def _write_raw(raw_dir: Path) -> None:
    recode_dir = raw_dir / "acemoglu_autor_table5"
    recode_dir.mkdir(parents=True)
    (recode_dir / "occ1990dd-recode.csv").write_text(RECODE)
    for year in (1960, 1970, 1980, 1990, 2000, 2010):
        name = f"occ{year}_occ1990dd"
        folder = raw_dir / "dorn" / name
        folder.mkdir(parents=True)
        occ = ["0010"] if year == 2010 else [10.0]
        # Value labels, to check that the codes are read and not their text.
        pd.DataFrame({"occ": occ, "occ1990dd": pd.array([472], "int16")}).to_stata(
            folder / f"{name}.dta",
            write_index=False,
            value_labels={"occ1990dd": {472: "Animal caretakers"}},
        )


def _write_bronze(bronze_dir: Path, year: int, rows: list[tuple]) -> None:
    columns = ["OCC", "OCCLY", "OCC90LY", "OCC10LY", "WKSWORK2"]
    schema = dict.fromkeys(columns, pl.Int64) | {"ASECWT": pl.Float64}
    bronze_dir.mkdir(exist_ok=True)
    pl.DataFrame(rows, schema=schema, orient="row").write_parquet(
        bronze_dir / f"{year}.parquet"
    )


def test_writes_both_tables(tmp_path):
    _write_raw(tmp_path / "raw")
    _write_bronze(
        tmp_path / "bronze",
        2003,
        [
            (100, 100, 10, None, 6, 3.0),
            (4440, 1230, 10, None, 1, 1.0),
            (100, 5550, 999, None, 2, 4.0),
            (0, 5550, 999, None, 0, 100.0),  # did not work last year
        ],
    )
    _write_bronze(tmp_path / "bronze", 2021, [(1005, 1005, 10, 10, 3, 2.0)])
    # Before the detailed codes: not read.
    pl.DataFrame({"OCC": [1]}).write_parquet(tmp_path / "bronze" / "1967.parquet")

    with capture_logs() as logs:
        written = build_occupation_crosswalk(
            tmp_path / "raw", tmp_path / "bronze", tmp_path / "out"
        )

    assert [p.name for p in written] == ["cps_occ1990dd.csv", "occ1990dd_group.csv"]
    codes, groups = (pl.read_csv(p) for p in written)
    assert codes.filter(pl.col("start_year") == 2011).rows() == [
        (2011, 2019, 0, None, "dorn", None),
        (2011, 2019, 10, 472, "dorn", None),
        (2011, 2019, 9840, None, "dorn", None),
    ]
    assert codes.filter(pl.col("start_year") == 2003).rows() == [
        (2003, 2010, 0, None, "dorn", None),
        (2003, 2010, 100, 472, "dorn", False),
        (2003, 2010, 1230, 472, "occ90ly_fill", None),
        (2003, 2010, 9840, None, "dorn", None),
    ]
    assert codes.filter(pl.col("code") == 1005).rows() == [
        (2020, 2025, 1005, 472, "occ10ly", False)
    ]
    events = {(e["event"], e.get("years")): e for e in logs}
    assert events["occupation_codes_filled", None]["rows"] == [(2003, 1230, 472)]
    assert events["occupation_codes_left_out", "2003-2010"]["codes"] == [4440, 5550]
    # 2003: (3 + 1) of 3 + 1 + 4 by ASECWT of last year's workers.
    assert events["occupation_coverage", "2003-2010"]["share"] == 0.5
    assert events["occupation_coverage", "2020-2025"]["share"] == 1.0
    assert groups.rows() == [(1968, 2025, 4, 1), (1968, 2025, 472, 4)]
