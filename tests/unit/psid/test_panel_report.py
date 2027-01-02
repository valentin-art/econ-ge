"""The reports of persons, weights, families, demographics and repairs, on synthetic bronze (D-134, D-139, D-141, D-146)."""

from pathlib import Path

import polars as pl
import pytest
from click.testing import CliRunner

from src.cleaning.psid_panel import count_families
from src.cleaning.psid_reports import (
    count_education_zeros,
    count_labor,
    count_labor_provenance,
    count_repairs,
)
from src.config.psid_panel import load_psid_panel
from src.jobs.build_psid_panel import main
from src.pipelines import psid_panel_pipeline
from tests.unit.psid.conftest import with_advice
from tests.unit.psid.test_panel_job import family_frame

PANEL = Path(__file__).resolve().parents[3] / "config" / "parsing" / "psid"
CONFIG = load_psid_panel(PANEL / "panel.yaml")
pytestmark = pytest.mark.usefixtures("options_root")
# The last wave without a cross-section weight and the first with one.
YEARS = (1996, 1997)
# ER30001, interview, sequence number, relation, longitudinal and cross-section weight.
PEOPLE = [
    (17, 500, 1, 10, 1.5, 2),
    (17, 500, 2, 20, 0.0, 3),
    (17, 500, 3, 88, 2.0, 0),
    (17, 500, 4, 30, 1.0, 1),
    (17, 500, 51, 30, 0.5, 0),  # institution, with a record
    (17, 999, 71, 10, 4.0, 5),  # moved out, no record
    (17, 0, 81, 10, 0.0, 0),  # died, no record
    (17, 600, 1, 30, 3.0, 4),  # a family without a reference person
    (3001, 700, 1, 10, 1.25, 6),
]
# 800 has no persons.
FAMILIES = [500, 600, 700, 800]

PERSONS_HEADER = (
    "survey_year,sample,fu_status,persons,reference_persons,spouses,"
    "weight_long_positive,weight_long_sum,weight_cross_positive,weight_cross_sum\n"
)
PERSONS = PERSONS_HEADER + (
    "1996,immigrant_1997,in_fu,1,1,0,1,1.25,,\n"
    "1996,src,died,1,0,0,0,0.0,,\n"
    "1996,src,in_fu,5,1,2,4,7.5,,\n"
    "1996,src,institution,1,0,0,1,0.5,,\n"
    "1996,src,moved_out,1,0,0,1,4.0,,\n"
    "1997,immigrant_1997,in_fu,1,1,0,1,1.25,1,6.0\n"
    "1997,src,died,1,0,0,0,0.0,0,0.0\n"
    "1997,src,in_fu,5,1,2,4,7.5,4,10.0\n"
    "1997,src,institution,1,0,0,1,0.5,0,0.0\n"
    "1997,src,moved_out,1,0,0,1,4.0,1,5.0\n"
)
FAMILY_HEADER = (
    "survey_year,families,families_without_persons,"
    "families_without_reference_person,families_with_two_spouses,"
    "persons_without_family_record\n"
)
FAMILY_LINES = FAMILY_HEADER + "1996,4,1,1,1,2\n1997,4,1,1,1,2\n"


# Everyone reports 40 and 12 years, so the repaired age is 40 in 1996 and 41 in 1997;
# only the immigrant, the last person, has sex 1.
# 1997, immigrant in: persons 1 of 6, long 1.25 of 8.75, cross 6 of 16.
# Polars writes 5/6 one unit of the last digit below Python.
DEMOGRAPHICS = (
    "survey_year,variable,value,persons,share,share_long,share_cross\n"
    "1996,sex,2,5,1.0,1.0,\n"
    "1996,age_band,35-44,5,1.0,1.0,\n"
    "1996,educ_group,2,5,1.0,1.0,\n"
    "1997,sex,1,1,0.16666666666666666,0.14285714285714285,0.375\n"
    "1997,sex,2,5,0.8333333333333333,0.8571428571428571,0.625\n"
    "1997,age_band,35-44,6,1.0,1.0,1.0\n"
    "1997,educ_group,2,6,1.0,1.0,1.0\n"
)
# Birth year 1956 for all, so no age is corrected. Race is of reference persons and
# spouses only: two of them in 1996, and the immigrant too from 1997.
REPAIRS = (
    "survey_year,variable,status,persons,share\n"
    "1996,age,reported,5,1.0\n"
    "1996,race3,reported,2,0.4\n"
    "1996,race3,missing,3,0.6000000000000001\n"  # 3/5, as Polars writes it
    "1996,educ_years,reported,5,1.0\n"
    "1997,age,reported,6,1.0\n"
    "1997,race3,reported,3,0.5\n"
    "1997,race3,missing,3,0.5\n"
    "1997,educ_years,reported,6,1.0\n"
)


LABOR_COLUMNS = (
    "survey_year",
    "income_year",
    "sex",
    "persons",
    "persons_with_status",
    "mean_hours",
    "mean_hours_workers",
    "share_worked",
    "share_employed",
    "share_hours_missing",
    "mean_hours_long",
    "mean_hours_workers_long",
    "share_worked_long",
    "share_employed_long",
)


def individual_frame() -> pl.DataFrame:
    """The same people in both waves."""
    er30001, family_id, sequence, relation, long, cross = zip(*PEOPLE, strict=True)
    columns = {
        variable: pl.Series([3] * len(PEOPLE), dtype=pl.Int64)
        for variable in CONFIG.person.values()
    }
    columns["ER30001"] = pl.Series(er30001, dtype=pl.Int64)
    columns["ER30002"] = pl.Series(range(1, len(PEOPLE) + 1), dtype=pl.Int64)
    sex = [2] * (len(PEOPLE) - 1) + [1]
    columns[CONFIG.person["sex"]] = pl.Series(sex, dtype=pl.Int64)
    for year in YEARS:
        values = {
            "family_id": family_id,
            "sequence_number": sequence,
            "relation_code": relation,
            "weight_long": long,
            "weight_cross": cross,
        }
        for name, value in values.items():
            variable = getattr(CONFIG.waves, name).get(year)
            if variable is not None:
                dtype = pl.Float64 if name == "weight_long" else pl.Int64
                columns[variable] = pl.Series(value, dtype=dtype)
    for variable in CONFIG.by_wave.individual.age.values():
        columns[variable] = pl.Series([40] * len(PEOPLE), dtype=pl.Int64)
    for variable in CONFIG.by_wave.individual.birth_year.values():
        columns[variable] = pl.Series([0] * len(PEOPLE), dtype=pl.Int64)
    for variable in CONFIG.by_wave.individual.educ_code.values():
        columns[variable] = pl.Series([12] * len(PEOPLE), dtype=pl.Int64)
    for variable in CONFIG.by_wave.individual.employment_code.values():
        columns[variable] = pl.Series([1] * len(PEOPLE), dtype=pl.Int64)
    return pl.DataFrame(columns)


@pytest.fixture
def bronze(psid_root, monkeypatch):
    monkeypatch.setattr(psid_panel_pipeline, "SURVEY_YEARS", YEARS)
    folder = psid_root / "bronze"
    folder.mkdir()
    individual_frame().write_parquet(folder / "IND2023ER.parquet")
    for year in YEARS:
        number = pl.Series(CONFIG.waves.family_number[year], FAMILIES, dtype=pl.Int64)
        name = CONFIG.waves.family_file[year]
        family_frame(number).write_parquet(folder / f"{name}.parquet")
    return folder


def invoke():
    result = CliRunner().invoke(main, [])
    return result.exit_code, result.stdout, result.stderr


def test_report_of_persons_and_families(psid_root, bronze):
    passed = "1996 pass\n1997 pass\nsilver written\nreport written\n"
    assert invoke() == (0, passed, "")

    reports = psid_root / "reports" / "psid"
    assert sorted(path.name for path in reports.iterdir()) == [
        "demographics.csv",
        "education_zeros.csv",
        "labor_provenance.csv",
        "labor_supply.csv",
        "panel.csv",
        "panel_families.csv",
        "repairs.csv",
    ]
    zeros = (reports / "education_zeros.csv").read_text("utf-8")
    assert zeros == "birth_decade,sample,persons\n"
    assert (reports / "panel.csv").read_text("utf-8") == PERSONS
    assert (reports / "panel_families.csv").read_text("utf-8") == FAMILY_LINES
    assert (reports / "demographics.csv").read_text("utf-8") == DEMOGRAPHICS
    assert (reports / "repairs.csv").read_text("utf-8") == REPAIRS
    supply = (reports / "labor_supply.csv").read_text("utf-8").splitlines()
    assert supply[0] == ",".join(LABOR_COLUMNS)
    # Reference person, spouse and partner of interview 500; the immigrant from 1997.
    assert [line.split(",")[:4] for line in supply[1:]] == [
        ["1996", "1995", "2", "3"],
        ["1997", "1996", "1", "1"],
        ["1997", "1996", "2", "3"],
    ]
    provenance = (reports / "labor_provenance.csv").read_text("utf-8")
    assert provenance.startswith("survey_year,variable,status,persons,share\n")
    assert "1996,annual_hours," in provenance


def test_person_of_the_family_unit_is_never_without_a_record():
    """`build_wave` rejects such a row; the count is of the other statuses only."""
    rows = pl.DataFrame(
        {
            "family_id": [1, 2, None],
            "fu_status": ["in_fu", "moved_out", "died"],
            "role": ["reference_person", None, None],
        }
    )
    family = pl.DataFrame({CONFIG.waves.family_number[1997]: [3]})

    counts = count_families(rows, family, 1997, CONFIG)

    assert counts["persons_without_family_record"].to_list() == [2]


def test_failed_wave_leaves_the_old_report(psid_root, bronze):
    reports = psid_root / "reports" / "psid"
    reports.mkdir(parents=True)
    for name in ("panel.csv", "demographics.csv"):
        (reports / name).write_text("old", encoding="utf-8")
    (bronze / f"{CONFIG.waves.family_file[1997]}.parquet").unlink()

    line = f"1997 bronze_present {CONFIG.waves.family_file[1997]} fail"
    expected = (
        f"1996 pass\n{with_advice(line, 'bronze_present')}\n"
        "silver not written; an earlier version, if any, is unchanged\n"
    )
    assert invoke() == (1, expected, "")
    assert {p.name: p.read_text("utf-8") for p in reports.iterdir()} == {
        "panel.csv": "old",
        "demographics.csv": "old",
    }


def test_failed_report_keeps_silver(psid_root, bronze, monkeypatch):
    def explode(*args, **kwargs):
        raise OSError("QZJXK")

    monkeypatch.setattr(pl.DataFrame, "write_csv", explode)

    code, out, err = invoke()

    failed = out.splitlines()[3]
    assert failed.startswith("report unexpected_OSError src.pipelines.")
    assert failed.endswith(" warning")
    expected = (
        "1996 pass\n1997 pass\nsilver written\n"
        + with_advice(failed, "report_written")
        + "\n"
    )
    assert (code, out, err) == (0, expected, "")
    assert "QZJXK" not in out
    silver = psid_root / "silver" / "psid"
    assert sorted(path.name for path in silver.iterdir()) == [
        "1996.parquet",
        "1997.parquet",
        "_MANIFEST.yaml",
    ]
    assert list((psid_root / "reports" / "psid").iterdir()) == []


def test_repairs_of_education_are_of_ages_25_to_64():
    rows = pl.DataFrame(
        {
            "age": [24, 25, 64, 65, None],
            "_prov_educ_years": ["corrected", "filled", None, "corrected", "reported"],
        }
    ).with_columns(
        survey_year=pl.lit(1985),
        fu_status=pl.lit("in_fu"),
        sample=pl.lit("src"),
        _prov_age=pl.lit("reported"),
        _prov_race3=pl.lit("reported"),
    )

    result = count_repairs(rows).filter(pl.col("variable") == "educ_years")

    # Ages 25 and 64 of the five persons.
    assert result.select("status", "persons", "share").rows() == [
        ("filled", 1, 0.5),
        ("missing", 1, 0.5),
    ]


def test_each_person_with_zero_years_is_counted_once():
    # person_id, wave, fu_status, sample, birth_year, educ_years
    records = [
        (1, 1975, "in_fu", "src", 1940, 0.0),
        (1, 1985, "in_fu", "src", 1940, 0.0),
        (2, 1985, "in_fu", "src", 1949, 0.0),
        (3, 1985, "in_fu", "seo", None, 0.0),
        (4, 1985, "in_fu", "src", 1952, 12.0),
        (5, 1997, "in_fu", "immigrant_1997", 1905, 0.0),
        (6, 1985, "moved_out", "src", 1940, 0.0),
    ]
    names = ["person_id", "survey_year", "fu_status", "sample", "birth_year"]
    rows = pl.DataFrame(records, schema=[*names, "educ_years"], orient="row")

    assert count_education_zeros(rows).rows() == [
        ("1900", "immigrant_1997", 1),
        ("1940", "src", 2),
        ("missing", "seo", 1),
    ]


def test_interrupt_during_the_report_is_not_a_warning(bronze, monkeypatch):
    def interrupt(*args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(pl.DataFrame, "write_csv", interrupt)

    code, out, err = invoke()

    assert (code, err) == (1, "\nAborted!\n")
    assert "report" not in out


def labor_rows(records: list[tuple]) -> pl.DataFrame:
    """(sex, role, age, weight_long, annual_hours, employment_status, provenance)."""
    names = ["sex", "role", "age", "weight_long", "annual_hours", "employment_status"]
    schema = {name: pl.Int64 for name in names} | {
        "role": pl.String,
        "weight_long": pl.Float64,
        "_prov_annual_hours": pl.String,
    }
    rows = pl.DataFrame(records, schema=schema, orient="row")
    return rows.with_columns(
        survey_year=pl.lit(1997),
        income_year=pl.lit(1996),
        fu_status=pl.lit("in_fu"),
        sample=pl.lit("src"),
        _prov_annual_hours_missing=pl.col("annual_hours").is_null(),
    )


HEAD, SPOUSE = "reference_person", "spouse"
LABOR_ROWS = [
    (1, HEAD, 25, 1.0, 2000, 1, "reported"),
    (1, SPOUSE, 64, 3.0, 0, 4, "reported"),
    (1, HEAD, 40, 0.0, 1000, 1, "assigned"),
    (1, HEAD, 40, None, 3000, 1, "reported"),
    (1, HEAD, 40, 2.0, None, None, None),
    (2, SPOUSE, 40, 1.0, 0, None, "reported"),
    # Left out: both ages and another role.
    (1, HEAD, 24, 1.0, 5000, 2, "unknown"),
    (1, HEAD, 65, 1.0, 5000, 2, "unknown"),
    (1, "other", 40, 1.0, 5000, 2, "unknown"),
]


def test_hours_and_employment_by_sex():
    rows = labor_rows(LABOR_ROWS)
    # Left out too: not in the family unit, and a sample without weights.
    outside = rows.head(1).with_columns(fu_status=pl.lit("moved_out"))
    latino = rows.head(1).with_columns(sample=pl.lit("latino"))

    result = count_labor(pl.concat([rows, outside, latino]))

    assert result.columns == list(LABOR_COLUMNS)
    assert result.rows() == [
        # Sex 1. Hours 2000, 0, 1000, 3000: 6000 / 4; workers 6000 / 3; 3 of 4
        # worked and 3 of 4 employed; 1 of 5 persons without hours and 4 of 5
        # with a status.
        # Weighted, only the weights 1 and 3: 2000 / 4, 2000 / 1, 1 / 4, 1 / 4.
        (1997, 1996, 1, 5, 4, 1500, 2000, 0.75, 0.75, 0.2, 500, 2000, 0.25, 0.25),
        # Sex 2: no worker and no status give empty cells.
        (1997, 1996, 2, 1, 0, 0, None, 0, None, 0, 0, None, 0, None),
    ]


@pytest.mark.parametrize("weight", [0.0, None])
def test_labor_without_a_weight_has_no_weighted_cells(weight):
    result = count_labor(labor_rows([(1, HEAD, 40, weight, 2000, 1, "reported")]))

    assert result.row(0) == (1997, 1996, 1, 1, 1, 2000, 2000, 1, 1, 0, *[None] * 4)


def test_provenance_of_hours_of_the_same_persons():
    result = count_labor_provenance(labor_rows(LABOR_ROWS))

    assert result.rows() == [
        (1997, "annual_hours", "assigned", 1, 1 / 6),
        (1997, "annual_hours", "reported", 4, 4 / 6),
        (1997, "annual_hours", "missing", 1, 1 / 6),
    ]
