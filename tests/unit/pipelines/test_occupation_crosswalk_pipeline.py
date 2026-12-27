from pathlib import Path

import pandas as pd
import polars as pl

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


def test_writes_both_tables(tmp_path):
    _write_raw(tmp_path / "raw")

    written = build_occupation_crosswalk(tmp_path / "raw", tmp_path / "out")

    assert [p.name for p in written] == ["cps_occ1990dd.csv", "occ1990dd_group.csv"]
    codes, groups = (pl.read_csv(p) for p in written)
    assert codes.filter(pl.col("start_year") == 2011).rows() == [
        (2011, 2019, 0, None, "dorn"),
        (2011, 2019, 10, 472, "dorn"),
        (2011, 2019, 9840, None, "dorn"),
    ]
    assert codes.filter(pl.col("start_year") == 2003)["code"].to_list() == [
        0,
        100,
        9840,
    ]
    assert groups.rows() == [(1968, 2025, 4, 1), (1968, 2025, 472, 4)]
