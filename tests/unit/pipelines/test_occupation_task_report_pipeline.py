import math
import zipfile
from pathlib import Path

import pandas as pd
import polars as pl
import pytest
from structlog.testing import capture_logs

from src.pipelines.occupation_task_report_pipeline import build_occupation_task_report

CODES = [4, 7, 873]
SETTINGS = """floor_year: 1980
floor_percentile: 0.05
task_domains: [abilities, work_activities]
onet_scale: IM
successor_min_share: 0.5
"""


def _dta(path: Path, columns: dict[str, list]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(columns).to_stata(path, write_index=False)


def _elements(element: str, values: dict[str, float]) -> pl.DataFrame:
    return pl.DataFrame(
        {
            "O*NET-SOC Code": list(values),
            "Element ID": [element] * len(values),
            "Scale ID": ["IM"] * len(values),
            "Data Value": list(values.values()),
        }
    )


def _composite_inputs(raw: Path) -> None:
    # 2000 codes 10, 20, 30, 40 -> 4, 7, 873, 873; 40 has no Work Activities.
    archive = raw / "onet_acemoglu_autor"
    archive.mkdir(parents=True)
    socs = ["11-1000.00", "12-1000.00", "13-1000.00", "14-1000.00"]
    for name, element, size in [("Abilities", "1.A", 4), ("Work Activities", "4.A", 3)]:
        _elements(element, {soc: 1.0 for soc in socs[:size]}).write_csv(
            archive / f"{name}.txt", separator="\t"
        )
    _dta(
        archive / "soc-census-weights.dta",
        {
            "soc2000": [111000, 121000, 131000, 141000],
            "occ2000": [10, 20, 30, 40],
            "socwt": [1.0] * 4,
        },
    )
    _dta(
        archive / "census-2000-1990dd-weights.dta",
        {"occ2000": [10, 20, 30, 40], "lswt": [1.0] * 4},
    )
    _dta(
        archive / "onet-task-occ2000.dta",
        {
            "occ2000": [10, 20, 30, 40],
            "r_cog": [0.5, 1.0, 1.5, 100.0],
            "r_man": [0.5, 1.0, 1.5, 100.0],
            "nr_cog_anal": [1.5, 0.5, 1.0, 100.0],
            "nr_cog_pers": [1.5, 0.5, 1.0, 100.0],
            "nr_man_phys": [2.0, 2.0, 5.0, 100.0],
            # The file's own mapping is not read.
            "occ1990dd": [873, 4, 7, 7],
        },
    )
    _dta(
        raw / "dorn" / "occ2000_occ1990dd" / "occ2000_occ1990dd.dta",
        {"occ": [10, 20, 30, 40], "occ1990dd": [4, 7, 873, 873]},
    )


def _dot_inputs(raw: Path) -> None:
    # 1 and 2 average to 8 for code 4; 4 goes to 874; 5 has no occupation.
    values = [0.0, 16.0, 1.0, 3.0, 50.0]
    _dta(
        raw / "dot_alm" / "dot77-8090.dta",
        {"occ8090": [1, 2, 3, 4, 5]}
        | {feature: values for feature in ["math", "dcp", "sts", "finger", "ehf"]},
    )
    _dta(
        raw / "dorn" / "occ1990_occ1990dd" / "occ1990_occ1990dd.dta",
        {"occ": [1, 2, 3, 4, 5], "occ1990dd": [4, 4, 7, 874, 999]},
    )


def _onet31_inputs(root: Path) -> None:
    # 873 (2018 code 30) lacks a Work Activity, so its whole vector comes from the
    # successor, 2010 code 100 = 2018 code 40.
    raw, reference, silver = root / "raw", root / "reference", root / "silver"
    reference.mkdir()
    silver.mkdir()
    socs = ["11-1011.00", "11-1021.00", "11-1031.00", "11-1041.00"]
    with zipfile.ZipFile(raw / "db_31_1_csv.zip", "w") as archive:
        archive.writestr(
            "db_31_1_csv/abilities.csv",
            _elements("1.A", dict(zip(socs, [1.0, 5.0, 9.0, 1.0]))).write_csv(),
        )
        archive.writestr(
            "db_31_1_csv/work_activities.csv",
            _elements(
                "4.A", dict(zip([socs[0], socs[1], socs[3]], [1.0, 5.0, 1.0]))
            ).write_csv(),
        )
    pl.DataFrame(
        {"occ2018": [10, 20, 30, 40], "soc2018": [soc[:7] for soc in socs]}
    ).write_csv(reference / "occ2018_soc2018.csv")
    pl.DataFrame({"occ2010": [100], "occ2018": [40]}).write_csv(
        reference / "occ2010_occ2018.csv"
    )
    for year in range(1968, 2020):
        rows = 1 if year == 2019 else 0
        pl.DataFrame(
            {
                "weight": [1.0] * rows,
                "WKSWORK2": [6] * rows,
                "OCC10LY": [100] * rows,
                "occ1990dd_ly": [873] * rows,
            },
            schema={
                "weight": pl.Float64,
                "WKSWORK2": pl.Int64,
                "OCC10LY": pl.Int64,
                "occ1990dd_ly": pl.Int16,
            },
        ).write_parquet(silver / f"{year}.parquet")
    for year in range(2020, 2026):
        pl.DataFrame(
            {
                "survey_year": [year] * 4,
                "weight": [1.0] * 4,
                "EMPSTAT": [10] * 4,
                "WKSWORK2": [6] * 4,
                "OCC": [10, 20, 30, 40],
                "OCCLY": [10, 20, 30, 40],
                "occ1990dd": [4] * 4,
                "occ1990dd_ly": [4] * 4,
                "occ_class": ["2020"] * 4,
                "occ_group": [1] * 4,
                "occ_group_ly": [1] * 4,
            }
        ).write_parquet(silver / f"{year}.parquet")
    (root / "cps_occ1990dd.csv").write_text(
        "start_year,end_year,code,occ1990dd,route\n"
        "2020,2025,10,4,dorn\n2020,2025,20,7,dorn\n2020,2025,30,873,dorn\n"
        "2020,2025,40,,none\n",
        encoding="utf-8",
    )


def _silver_tables(tables: Path) -> None:
    tables.mkdir()
    pl.DataFrame(
        {
            "occ1990dd": CODES,
            "task_abstract": [3.0, 1.0, 2.0],
            "task_routine": [1.0, 2.0, 3.0],
            "task_manual": [2.0, 2.0, 5.0],
            "rti": [1.0, 2.0, 3.0],
        },
        schema_overrides={"occ1990dd": pl.Int16},
    ).write_parquet(tables / "occ1990dd_tasks.parquet")
    pl.DataFrame(
        {
            "occ1990dd_from": [code for code in CODES for _ in CODES],
            "occ1990dd_to": CODES * 3,
            "task_distance": [0.0, 0.1, 0.8, 0.1, 0.0, 0.9, 0.8, 0.9, 0.0],
        },
        schema_overrides={"occ1990dd_from": pl.Int16, "occ1990dd_to": pl.Int16},
    ).write_parquet(tables / "occ1990dd_task_distance.parquet")


def _inputs(root: Path) -> dict[str, Path]:
    raw = root / "raw"
    recode = raw / "acemoglu_autor_table5"
    recode.mkdir(parents=True)
    pl.DataFrame({"occ1990dd": CODES}).write_csv(recode / "occ1990dd-recode.csv")
    _composite_inputs(raw)
    _dot_inputs(raw)
    _onet31_inputs(root)
    _silver_tables(root / "tables")
    (root / "tasks.yaml").write_text(SETTINGS, encoding="utf-8")
    return {
        "raw_dir": raw,
        "silver_dir": root / "silver",
        "tables_dir": root / "tables",
        "reference_dir": root / "reference",
        "crosswalk_path": root / "cps_occ1990dd.csv",
        "config_path": root / "tasks.yaml",
        "out_dir": root / "out",
    }


def test_writes_the_correlations(tmp_path):
    paths = _inputs(tmp_path)

    with capture_logs() as logs:
        table = build_occupation_task_report(**paths)

    # rti_onet over 4, 7, 873: z of 1, 2, 3 less z of 3, 1, 2 less z of 2, 2, 5.
    a, h = math.sqrt(1.5), 1 / math.sqrt(2)
    rti = [-2 * a + h, a + h, a - 2 * h]
    expected_rti = (rti[2] - rti[0]) / math.sqrt(2 * sum(v * v for v in rti))
    # Pairs (4,7), (4,873), (7,873): task 0.1, 0.8, 0.9. DOT features are 8, 1, 3, so
    # its distances are 1, 1, 0; O*NET 31.1 has 1, 5, 1, so 1, 0, 1.
    spread = math.sqrt(0.38 * 2 / 3)
    assert table.drop("measure").rows() == [
        ("rti", "rti_onet", 3, pytest.approx(expected_rti)),
        ("task_routine", "r_cog", 3, pytest.approx(1.0)),
        ("task_routine", "r_man", 3, pytest.approx(1.0)),
        ("task_abstract", "nr_cog_anal", 3, pytest.approx(1.0)),
        ("task_abstract", "nr_cog_pers", 3, pytest.approx(1.0)),
        ("task_manual", "nr_man_phys", 3, pytest.approx(1.0)),
        ("task_distance", "dot_distance", 3, pytest.approx(-0.3 / spread)),
        ("task_distance", "onet31_distance", 3, pytest.approx(-0.2 / spread)),
    ]
    written = pl.read_csv(paths["out_dir"] / "correlations.csv")
    assert written.rows() == table.rows()
    dropped = [log for log in logs if log["event"] == "occupation_occ1990_dropped"]
    assert dropped[0]["codes"] == [5]


@pytest.mark.parametrize(
    "name", ["occ1990dd_tasks.parquet", "occ1990dd_task_distance.parquet"]
)
def test_a_missing_task_table_names_the_job(tmp_path, name):
    paths = _inputs(tmp_path)
    (paths["tables_dir"] / name).unlink()

    with pytest.raises(FileNotFoundError, match="src.jobs.build_occupation_tasks"):
        build_occupation_task_report(**paths)
