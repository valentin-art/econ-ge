import zipfile
from pathlib import Path

import polars as pl
import pytest
from structlog.testing import capture_logs

from src.pipelines.occupation_entry_pipeline import build_occupation_entry

YEARS = range(2020, 2026)
# Optional columns of the real files hold blanks and text among numbers.
EDUCATION = """O*NET-SOC Code,Element ID,Scale ID,Category,Data Value,N
11-1011.00,2.D.1,RL,6,25,
11-1011.00,2.D.1,RL,8,75,n/a
11-1021.00,2.D.1,RQ,4,100,12
11-1021.00,2.D.1.a,RL,12,100,
"""
JOB_ZONES = """O*NET-SOC Code,Title,Job Zone,Date
11-1011.00,A,5,08/2025
11-1021.00,B,3,08/2025
11-1031.00,C,2,08/2025
"""
# Features 2.C.1 and 2.C.2 on IM. 11-1031 (code 30) lacks 2.C.2; LV is not read.
KNOWLEDGE = """O*NET-SOC Code,Element ID,Scale ID,Data Value,N
11-1011.00,2.C.1,IM,5,
11-1011.00,2.C.2,IM,1,n/a
11-1011.00,2.C.1,LV,1,
11-1021.00,2.C.1,IM,1,
11-1021.00,2.C.2,IM,5,
11-1021.00,2.C.2,LV,7,
11-1031.00,2.C.1,IM,3,
"""
SETTINGS = """floor_year: 1980
floor_percentile: 0.05
task_domains: [abilities]
onet_scale: IM
successor_min_share: 0.5
"""
# (weight, OCC10LY, occ1990dd_ly) of the first and the last successor year.
WORKERS = {
    1968: [(1.0, 100, 7), (2.0, 100, 8), (1.0, 200, 4), (1.0, 200, 5)],
    2019: [(1.0, 100, 7), (3.0, 200, 8), (3.0, 300, 8), (1.0, 300, 6)],
}


def _successor_year(path: Path, year: int) -> None:
    rows = WORKERS.get(year, [])
    pl.DataFrame(
        {
            "weight": [weight for weight, _, _ in rows],
            "WKSWORK2": [6] * len(rows),
            "OCC10LY": [occ2010 for _, occ2010, _ in rows],
            "occ1990dd_ly": [code for _, _, code in rows],
        },
        schema={
            "weight": pl.Float64,
            "WKSWORK2": pl.Int64,
            "OCC10LY": pl.Int64,
            "occ1990dd_ly": pl.Int16,
        },
    ).write_parquet(path)


def _inputs(root: Path) -> dict[str, Path]:
    raw, silver, reference = root / "raw", root / "silver", root / "reference"
    recode = raw / "acemoglu_autor_table5"
    for folder in [recode, silver, reference]:
        folder.mkdir(parents=True)
    with zipfile.ZipFile(raw / "db_31_1_csv.zip", "w") as archive:
        archive.writestr("db_31_1_csv/education.csv", EDUCATION)
        archive.writestr("db_31_1_csv/job_zones.csv", JOB_ZONES)
        archive.writestr("db_31_1_csv/knowledge.csv", KNOWLEDGE)
    pl.DataFrame({"occ1990dd": [7, 4, 5, 6, 8]}).write_csv(
        recode / "occ1990dd-recode.csv"
    )
    # No O*NET scores for 11-1041 (code 50); 11-1031 (code 30) has no education.
    pl.DataFrame(
        {
            "occ2018": [10, 20, 30, 50],
            "soc2018": ["11-1011", "11-1021", "11-1031", "11-1041"],
        }
    ).write_csv(reference / "occ2018_soc2018.csv")
    pl.DataFrame(
        {"occ2010": [100, 100, 200, 300], "occ2018": [10, 20, 20, 50]}
    ).write_csv(reference / "occ2010_occ2018.csv")
    for year in range(1968, 2020):
        _successor_year(silver / f"{year}.parquet", year)
    for year in YEARS:
        # Code 10 weighs 1 a year, the others weigh in 2025 only.
        codes = [10, 20, 30, 50] if year == 2025 else [10]
        weights = [1.0, 3.0, 1.0, 1.0] if year == 2025 else [1.0]
        pl.DataFrame(
            {
                "survey_year": [year] * len(codes),
                "weight": weights,
                "EMPSTAT": [10] * len(codes),
                "WKSWORK2": [6] * len(codes),
                "OCC": codes,
                "OCCLY": codes,
                "occ1990dd": [4] * len(codes),
                "occ1990dd_ly": [4] * len(codes),
                "occ_class": ["2020"] * len(codes),
                "occ_group": [1] * len(codes),
                "occ_group_ly": [1] * len(codes),
            }
        ).write_parquet(silver / f"{year}.parquet")
    crosswalk = root / "cps_occ1990dd.csv"
    crosswalk.write_text(
        "start_year,end_year,code,occ1990dd,route\n"
        "2020,2025,10,4,dorn\n2020,2025,20,4,dorn\n2020,2025,30,5,dorn\n"
        "2020,2025,40,,none\n",
        encoding="utf-8",
    )
    config = root / "tasks.yaml"
    config.write_text(SETTINGS, encoding="utf-8")
    return {
        "raw_dir": raw,
        "silver_dir": silver,
        "reference_dir": reference,
        "crosswalk_path": crosswalk,
        "config_path": config,
        "out_dir": root / "out",
    }


def test_entry_table(tmp_path):
    inputs = _inputs(tmp_path)

    with capture_logs() as logs:
        written = build_occupation_entry(**inputs)

    assert written == [
        inputs["out_dir"] / "occ1990dd_entry.parquet",
        inputs["out_dir"] / "occ1990dd_knowledge_distance.parquet",
    ]
    table = pl.read_parquet(written[0])
    assert table.schema == pl.Schema(
        {
            "occ1990dd": pl.Int16,
            "required_education": pl.Float64,
            "job_zone": pl.Float64,
            "required_education_filled": pl.Boolean,
            "job_zone_filled": pl.Boolean,
        }
    )
    # Weights 6 (code 10) and 3 (code 20): education (7.5 * 6 + 4 * 3) / 9,
    # zone (5 * 6 + 3 * 3) / 9.
    split = (pytest.approx(19 / 3), pytest.approx(13 / 3))
    assert table.rows() == [
        # Own scores, though its workers went to code 20.
        (4, *split, False, False),
        # Education from successor 200 (code 20), its own zone kept.
        (5, 4.0, 2.0, True, False),
        # Successor 300 has no scores.
        (6, None, None, False, False),
        # Successor 100 was split into codes 10 and 20.
        (7, *split, True, True),
        # 200 and 300 hold 3 of 8 each.
        (8, None, None, False, False),
    ]
    missing = [
        log
        for log in logs
        if log["event"] == "occupation_onet_missing"
        and log["table"] == "occ1990dd_entry.parquet"
    ]
    assert [(log["measure"], log["codes"]) for log in missing] == [
        ("required_education", [6, 8]),
        ("job_zone", [6, 8]),
    ]
    assert [
        (log["measure"], log["code"], log["successor"], log["share"], log["filled"])
        for log in logs
        if log["event"] == "occupation_successors" and log["measure"] != "knowledge"
    ] == [
        ("required_education", 5, 200, 1.0, True),
        ("required_education", 6, 300, 1.0, False),
        ("required_education", 7, 100, 1.0, True),
        ("required_education", 8, 200, 0.375, False),
        ("job_zone", 6, 300, 1.0, False),
        ("job_zone", 7, 100, 1.0, True),
        ("job_zone", 8, 200, 0.375, False),
    ]


def test_knowledge_distance_table(tmp_path):
    inputs = _inputs(tmp_path)

    with capture_logs() as logs:
        written = build_occupation_entry(**inputs)

    table = pl.read_parquet(written[1])
    assert table.schema == pl.Schema(
        {
            "occ1990dd_from": pl.Int16,
            "occ1990dd_to": pl.Int16,
            "knowledge_distance": pl.Float64,
            "filled": pl.Boolean,
        }
    )
    assert table.height == 25
    pairs = {(a, b): (d, f) for a, b, d, f in table.rows()}
    # Code 4 has weights 6 and 3 on codes 10 and 20: (11/3, 7/3). Code 5 has only
    # half a vector (code 30) and takes that of code 20: (1, 5). Code 7 takes
    # codes 10 and 20, the vector of code 4. 6 and 8 stay null. Over 4, 5, 7 both
    # features have 4 and 7 on one side of the mean and 5 on the other.
    assert pairs[4, 7] == (pytest.approx(0.0), True)
    assert pairs[7, 4] == (pytest.approx(0.0), True)
    assert pairs[4, 5] == (pytest.approx(1.0), True)
    assert pairs[5, 4] == (pytest.approx(1.0), True)
    assert pairs[4, 4] == (0.0, False)
    assert pairs[7, 7] == (0.0, True)
    assert pairs[4, 6] == (None, False)
    assert pairs[6, 6] == (None, False)
    assert pairs[5, 8] == (None, True)
    assert pairs[8, 5] == (None, True)
    assert [
        (log["table"], log["codes"])
        for log in logs
        if log["event"] == "occupation_onet_missing" and "measure" not in log
    ] == [("occ1990dd_knowledge_distance.parquet", [6, 8])]
    assert [
        (log["code"], log["successor"], log["filled"])
        for log in logs
        if log["event"] == "occupation_successors" and log["measure"] == "knowledge"
    ] == [(5, 200, True), (6, 300, False), (7, 100, True), (8, 200, False)]


def test_filled_codes_enter_the_standardization(tmp_path):
    inputs = _inputs(tmp_path)
    # Code 40 (11-1051) goes to occ1990dd 6 with a third vector, (5, 5).
    knowledge = KNOWLEDGE + "11-1051.00,2.C.1,IM,5,\n11-1051.00,2.C.2,IM,5,\n"
    with zipfile.ZipFile(inputs["raw_dir"] / "db_31_1_csv.zip", "w") as archive:
        archive.writestr("db_31_1_csv/education.csv", EDUCATION)
        archive.writestr("db_31_1_csv/job_zones.csv", JOB_ZONES)
        archive.writestr("db_31_1_csv/knowledge.csv", knowledge)
    census = inputs["reference_dir"] / "occ2018_soc2018.csv"
    census.write_text(census.read_text() + "40,11-1051\n")
    crosswalk = inputs["crosswalk_path"]
    crosswalk.write_text(crosswalk.read_text() + "2020,2025,40,6,dorn\n")
    silver = inputs["silver_dir"] / "2025.parquet"
    year = pl.read_parquet(silver)
    pl.concat(
        [
            year,
            year.head(1).with_columns(
                OCC=pl.lit(40, pl.Int64), OCCLY=pl.lit(40, pl.Int64)
            ),
        ]
    ).write_parquet(silver)

    table = pl.read_parquet(build_occupation_entry(**inputs)[1])

    # Codes 4, 5, 6, 7 are (11/3, 7/3), (1, 5), (5, 5), (11/3, 7/3). With the
    # filled 5 and 7 the means are (10/3, 11/3) and sd^2 is (19/9, 16/9), so
    # z4 = (1 / sqrt(19), -1) and z5 = (-7 / sqrt(19), 1).
    cosine = (-7 / 19 - 1) / ((1 / 19 + 1) * (49 / 19 + 1)) ** 0.5
    distance = table.filter(occ1990dd_from=4, occ1990dd_to=5)["knowledge_distance"]
    assert distance.item() == pytest.approx((1 - cosine) / 2)


@pytest.mark.parametrize("year", [1968, 2019, 2020, 2025])
def test_every_silver_year_is_needed(tmp_path, year):
    inputs = _inputs(tmp_path)
    (inputs["silver_dir"] / f"{year}.parquet").unlink()

    with pytest.raises(FileNotFoundError, match=f"{year}.parquet.*clean_cps_silver"):
        build_occupation_entry(**inputs)


@pytest.mark.parametrize(
    ("name", "readme"),
    [
        ("occ2018_soc2018.csv", "occupations/README.md"),
        ("occ2010_occ2018.csv", "crosswalks/README.md"),
    ],
)
def test_missing_census_table_names_the_readme(tmp_path, name, readme):
    inputs = _inputs(tmp_path)
    (inputs["reference_dir"] / name).unlink()

    with pytest.raises(FileNotFoundError, match=readme):
        build_occupation_entry(**inputs)
