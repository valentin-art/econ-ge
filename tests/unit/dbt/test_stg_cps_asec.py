"""stg_cps_asec passes every silver column through (D-99)."""

import duckdb
import pytest
from conftest import BASE_ROW, DBT_DIR, STG_COLUMNS, render_model

from src.cleaning.base import Pipeline
from src.cleaning.steps.registry import STEP_BUILDERS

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
