from pathlib import Path

import pandas as pd
import polars as pl
import pytest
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


def _write_inputs(tmp_path: Path, min_share: str = "tp59_min_share: 0.3") -> None:
    reference = tmp_path / "reference"
    reference.mkdir()
    (reference / "occ2010_occ2018.csv").write_text("occ2010,occ2018\n0010,1005\n")
    # 1970 code 10: 3 of 4 go to 1980 code 10, 1 to a code that is not in Dorn's file.
    (reference / "tp59_table1.csv").write_text(
        "occ1970,occ1980,sex,count,pct,pdf_page\n"
        "10,,total,4,100.0,15\n"
        "10,10,total,3,75.0,15\n"
        "10,999,total,1,25.0,15\n"
    )
    (tmp_path / "crosswalk.yaml").write_text(min_share)


def _build(tmp_path: Path) -> list[Path]:
    return build_occupation_crosswalk(
        tmp_path / "raw",
        tmp_path / "bronze",
        tmp_path / "reference",
        tmp_path / "crosswalk.yaml",
        tmp_path / "out",
    )


@pytest.mark.parametrize("value", ["0", "-0.1", "1.5", "'0.2'", "null"])
def test_threshold_outside_0_1_is_refused(tmp_path, value):
    _write_inputs(tmp_path, f"tp59_min_share: {value}")

    with pytest.raises(ValueError, match="tp59_min_share"):
        _build(tmp_path)


@pytest.mark.parametrize(
    ("name", "made_by"),
    [("tp59_table1.csv", "src.jobs.extract_tp59"), ("occ2010_occ2018.csv", "README")],
)
def test_missing_input_is_named(tmp_path, name, made_by):
    _write_inputs(tmp_path)
    (tmp_path / "reference" / name).unlink()

    with pytest.raises(FileNotFoundError, match=f"{name} is missing.*{made_by}"):
        _build(tmp_path)


def test_tp59_codes_absent_from_the_code_table_are_logged(tmp_path):
    _write_inputs(tmp_path)
    _write_raw(tmp_path / "raw")
    # 1980 code 20 is in the 1980 codes only.
    pd.DataFrame({"occ": [10.0, 20.0], "occ1990dd": [472, 472]}).to_stata(
        tmp_path / "raw" / "dorn" / "occ1980_occ1990dd" / "occ1980_occ1990dd.dta",
        write_index=False,
    )
    (tmp_path / "reference" / "tp59_table1.csv").write_text(
        "occ1970,occ1980,sex,count,pct,pdf_page\n"
        "10,,total,4,100.0,15\n"
        "10,20,total,3,75.0,15\n"
        "10,999,total,1,25.0,15\n"
        "11,,total,1,100.0,15\n"
    )
    _write_bronze(tmp_path / "bronze", 2003, [(100, 100, 10, None, 6, 3.0)])

    with capture_logs() as logs:
        _build(tmp_path)

    unknown = [e for e in logs if e["event"] == "tp59_codes_unknown"]
    assert [(e["column"], e["codes"]) for e in unknown] == [
        ("occ1970", [11]),
        ("occ1980", [999]),
    ]


def test_writes_both_tables(tmp_path):
    _write_inputs(tmp_path)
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
        written = _build(tmp_path)

    assert [p.name for p in written] == ["cps_occ1990dd.csv", "occ1990dd_group.csv"]
    codes, groups = (pl.read_csv(p) for p in written)
    # 1/4 of 1970 code 10 goes elsewhere, under the threshold of 0.3 in the YAML.
    split = codes.filter(pl.col("start_year") == 1971, pl.col("code") == 10)
    assert split.select("ambiguous_tp59", "tp59_other_share").rows() == [(False, 0.25)]
    linked = codes.filter(pl.col("code") == 1005)
    assert linked["ambiguous_census2018"].to_list() == [False]
    codes = codes.select(codes.columns[:6])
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
