"""stg_cps_asec passes every silver column through (D-99)."""

import re

import duckdb
import pytest
import yaml
from conftest import (
    BASE_ROW,
    DBT_DIR,
    STG_COLUMNS,
    expand_macros,
    render_model,
    render_sql,
)

from src.cleaning.base import Pipeline
from src.cleaning.steps.registry import STEP_BUILDERS
from src.gold.tables import parse_gold_file

# Source codes are UPPERCASE in silver; the models read them in lowercase.
SILVER_NAMES = {name: name for name in STG_COLUMNS} | {"classwly": "CLASSWLY"}

# Inside both samples, out of the weekly one, self-employed and unpaid family.
ROWS = [
    {},
    {"wage_low_wk_km": True},
    {"wage_worker": False, "self_employed": True, "classwly": 13},
    {"wage_worker": False, "classwly": 29},
]


def silver(rows, without=()) -> duckdb.DuckDBPyConnection:
    """silver.cps_asec holding the columns the models read, minus `without`."""
    con = duckdb.connect()
    con.execute("create schema silver")
    names = [name for name in STG_COLUMNS if name not in without]
    columns = ", ".join(f"{SILVER_NAMES[n]} {STG_COLUMNS[n]}" for n in names)
    con.execute(f"create table silver.cps_asec ({columns})")
    marks = ", ".join("?" * len(names))
    for row in rows:
        values = [(BASE_ROW | row)[name] for name in names]
        con.execute(f"insert into silver.cps_asec values ({marks})", values)
    return con


def create(con, model, sql=None):
    con.execute(f"create view {model} as {sql or render_model(model)}")


@pytest.mark.parametrize("labor_sample", ["wage_and_self_employed", "all_workers"])
def test_int_model_matches_the_explicit_column_list(labor_sample):
    int_sql = render_model("int_cps_wage_sample", cps_labor_sample=labor_sample)
    explicit = f"select {', '.join(STG_COLUMNS)} from silver.cps_asec"

    results = []
    for staging_sql in (explicit, render_model("stg_cps_asec")):
        con = silver(ROWS)
        create(con, "stg_cps_asec", staging_sql)
        create(con, "int_cps_wage_sample", int_sql)
        columns = [*STG_COLUMNS, "pexp_year", "pexp_bin", "in_weekly_sample"]
        columns += ["in_hourly_sample", "in_labor_sample"]
        columns += ["weekly_weight", "hourly_weight"]
        query = f"select {', '.join(columns)} from int_cps_wage_sample order by all"
        results.append(con.execute(query).fetchall())

    assert results[0] == results[1]
    assert len(results[1]) == len(ROWS)


def test_view_passes_every_column_and_adds_transformed_at():
    con = silver([{}])
    con.execute("alter table silver.cps_asec add column OCC integer")
    create(con, "stg_cps_asec")

    names = [r[0] for r in con.execute("describe stg_cps_asec").fetchall()]

    silver_names = [SILVER_NAMES[n] for n in STG_COLUMNS]
    assert names == [*silver_names, "OCC", "transformed_at"]


def test_view_needs_no_column_that_no_model_reads():
    # the fixture silver has no wage_low_wk
    con = silver([{}])
    create(con, "stg_cps_asec")

    assert con.execute("select count(*) from stg_cps_asec").fetchone() == (1,)


def test_int_model_names_a_missing_column_it_reads():
    con = silver([{}], without=("wage_low_wk_km",))
    create(con, "stg_cps_asec")

    with pytest.raises(duckdb.BinderException, match="wage_low_wk_km"):
        create(con, "int_cps_wage_sample")


def test_fixture_columns_come_from_the_km_config():
    path = DBT_DIR.parent / "config" / "cleaning" / "cps" / "pipeline.yaml"
    pipeline = Pipeline.from_config(path, STEP_BUILDERS)
    produced = set().union(*(step.produced_columns for step in pipeline.steps))
    # AGE and SEX leave silver as AGE_SRC and SEX_SRC: the input is no `age`, `sex`
    renamed = {c.removesuffix("_SRC") for c in produced if c.endswith("_SRC")}
    inputs = {c.lower() for c in pipeline.known_input_columns - renamed}

    assert set(STG_COLUMNS) - produced - inputs == set()


def columns_test_file() -> str:
    return (DBT_DIR / "tests" / "singular" / f"{COLUMNS_TEST}.sql").read_text()


def write_silver(tmp_path, folder: str, *year_columns: list[str]) -> None:
    """One silver file of `folder` per list of columns."""
    silver_dir = tmp_path / "silver" / folder
    silver_dir.mkdir(parents=True)
    for year, names in enumerate(year_columns):
        columns = ", ".join(f"null::integer as {name}" for name in names)
        duckdb.execute(f"copy (select {columns}) to '{silver_dir}/{year}.parquet'")


def run_columns_check(tmp_path, sql: str) -> list[tuple[str, str]]:
    sql = expand_macros(sql).replace("{{ config(severity='error') }}", "")
    sql = sql.replace("{{ env_var('DATA_ROOT') }}", str(tmp_path))
    return duckdb.execute(sql).fetchall()


def missing_columns(tmp_path, *year_columns: list[str]) -> list[tuple[str, str]]:
    """Run the hand-written check over one silver file per list of columns."""
    write_silver(tmp_path, "cps", *year_columns)
    return run_columns_check(tmp_path, columns_test_file())


COLUMNS_TEST = "cps_silver_columns_every_year"


def test_columns_check_names_the_file_and_the_missing_column(tmp_path):
    full = list(SILVER_NAMES.values())
    short = [name for name in full if name != "race3"]

    found = missing_columns(tmp_path, full, short)

    assert found == [(str(tmp_path / "silver" / "cps" / "1.parquet"), "race3")]


def test_columns_check_takes_null_columns_and_any_case(tmp_path):
    # every value is null; CLASSWLY is uppercase in silver
    full = list(SILVER_NAMES.values())

    assert not missing_columns(tmp_path, full, [name.upper() for name in full])


# What int_cps_wage_sample computes: no silver file needs to hold these.
SAMPLE_COLUMNS = {
    "pexp_year",
    "pexp_bin",
    "in_weekly_sample",
    "in_hourly_sample",
    "in_labor_sample",
    "weekly_weight",
    "hourly_weight",
}


def test_columns_check_covers_the_gold_tables_of_cps():
    path = DBT_DIR.parent / "config" / "gold" / "cps.yaml"
    gold = parse_gold_file(yaml.safe_load(path.read_text()), "config/gold/cps.yaml")
    sql = expand_macros(columns_test_file())
    listed = set(re.findall(r"(?m)^ +\('(\w+)'\),?$", sql))

    used = {c.lower() for t in gold.tables.values() for c in t.used_columns()}

    assert used - SAMPLE_COLUMNS - listed == set()


def test_columns_check_lists_the_fixture_columns():
    sql = columns_test_file()

    # no gold model reads nilf, so a year without it loses nothing (D-99)
    listed = [name for name in STG_COLUMNS if name != "nilf"]
    assert re.findall(r"(?m)^ +\('(\w+)'\),?$", expand_macros(sql)) == listed
    assert "-- depends_on: {{ ref('stg_cps_asec') }}" in sql
    assert "{{ config(severity='error') }}" in sql


def test_columns_check_reads_the_folder_it_is_given(tmp_path):
    full = list(SILVER_NAMES.values())
    write_silver(tmp_path, "inequality", [n for n in full if n != "race3"])
    sql = "{{ silver_columns_every_year('inequality') }}"

    found = run_columns_check(tmp_path, sql)

    path = tmp_path / "silver" / "inequality" / "0.parquet"
    assert found == [(str(path), "race3")]


def test_sample_macro_reads_the_relation_and_the_low_wage_columns_given():
    con = duckdb.connect()
    columns = STG_COLUMNS | {"wage_low_wk": "boolean", "wage_low_hr": "boolean"}
    ddl = ", ".join(f"{name} {dtype}" for name, dtype in columns.items())
    con.execute(f"create table other ({ddl})")
    # low only by the weekly column of the call; low only by the `_km` columns
    for low_wk, km in [(True, False), (False, True)]:
        row = BASE_ROW | {"wage_low_wk_km": km, "wage_low_hr_km": km}
        row |= {"wage_low_wk": low_wk, "wage_low_hr": False}
        marks = ", ".join("?" * len(columns))
        con.execute(f"insert into other values ({marks})", [row[n] for n in columns])

    call = "{{ cps_wage_sample(ref('other'), 'wage_low_wk', 'wage_low_hr') }}"
    query = f"""
        select wage_low_wk, in_weekly_sample, in_hourly_sample
        from ({render_sql(call)}) order by wage_low_wk
    """

    assert con.execute(query).fetchall() == [(False, True, True), (True, False, True)]
