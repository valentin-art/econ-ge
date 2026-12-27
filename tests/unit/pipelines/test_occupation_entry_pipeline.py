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
"""


def _inputs(root: Path) -> dict[str, Path]:
    raw, silver, reference = root / "raw", root / "silver", root / "reference"
    recode = raw / "acemoglu_autor_table5"
    for folder in [recode, silver, reference]:
        folder.mkdir(parents=True)
    with zipfile.ZipFile(raw / "db_31_1_csv.zip", "w") as archive:
        archive.writestr("db_31_1_csv/education.csv", EDUCATION)
        archive.writestr("db_31_1_csv/job_zones.csv", JOB_ZONES)
    pl.DataFrame({"occ1990dd": [7, 4]}).write_csv(recode / "occ1990dd-recode.csv")
    pl.DataFrame({"occ2018": [10, 20], "soc2018": ["11-1011", "11-1021"]}).write_csv(
        reference / "occ2018_soc2018.csv"
    )
    for year in YEARS:
        # Code 10 weighs 1 a year, code 20 weighs 3 in 2025 only.
        codes = [10, 20] if year == 2025 else [10]
        weights = [1.0, 3.0] if year == 2025 else [1.0]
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
        "2020,2025,10,4,dorn\n2020,2025,20,4,dorn\n2020,2025,30,,none\n",
        encoding="utf-8",
    )
    return {
        "raw_dir": raw,
        "silver_dir": silver,
        "reference_dir": reference,
        "crosswalk_path": crosswalk,
        "out_dir": root / "out",
    }


def test_entry_table(tmp_path):
    inputs = _inputs(tmp_path)

    with capture_logs() as logs:
        written = build_occupation_entry(**inputs)

    assert written == [inputs["out_dir"] / "occ1990dd_entry.parquet"]
    table = pl.read_parquet(written[0])
    assert table.schema == pl.Schema(
        {
            "occ1990dd": pl.Int16,
            "required_education": pl.Float64,
            "job_zone": pl.Float64,
        }
    )
    # Weights 6 (code 10) and 3 (code 20): education (7.5 * 6 + 4 * 3) / 9,
    # zone (5 * 6 + 3 * 3) / 9.
    assert table.row(0) == (4, pytest.approx(19 / 3), pytest.approx(13 / 3))
    assert table.row(1) == (7, None, None)
    missing = [log for log in logs if log["event"] == "occupation_onet_missing"]
    assert [(log["measure"], log["codes"]) for log in missing] == [
        ("required_education", [7]),
        ("job_zone", [7]),
    ]


@pytest.mark.parametrize("year", [2020, 2025])
def test_every_year_of_the_2018_codes_is_needed(tmp_path, year):
    inputs = _inputs(tmp_path)
    (inputs["silver_dir"] / f"{year}.parquet").unlink()

    with pytest.raises(FileNotFoundError, match=f"{year}.parquet.*clean_cps_silver"):
        build_occupation_entry(**inputs)


def test_missing_census_soc_table_names_the_readme(tmp_path):
    inputs = _inputs(tmp_path)
    (inputs["reference_dir"] / "occ2018_soc2018.csv").unlink()

    with pytest.raises(FileNotFoundError, match="occupations/README.md"):
        build_occupation_entry(**inputs)
