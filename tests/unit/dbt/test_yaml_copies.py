"""The YAML copies against the SQL marts, and the dbt test comparing them (D-100)."""

from math import log

import pytest
from conftest import DBT_DIR, render_model

SAMPLE = "int_cps_wage_sample"
CELLS = "cps_wage_cells"
COPY = "cps_wage_cells_yaml"
EQUALS = "cps_wage_cells_yaml_equals_sql"

# Two rows in one cell, a second race, a row in the weekly sample only, one in
# the hourly sample only, and one in neither.
ROWS = [
    {"wage_real_wk": 500.0, "wage_real_hr": 10.0, "wgt_wks": 10.0, "wgt_hrs": 3.0},
    {"wage_real_wk": 1000.0, "wage_real_hr": 20.0, "wgt_wks": 30.0, "wgt_hrs": 1.0},
    {"race3": 2},
    {"pexp": 20.0, "wage_low_hr_km": True},
    {"pexp": 30.0, "wage_low_wk_km": True},
    {"pexp": 40.0, "_prov_wage_allocation_allocated": True},
]


def _rows_of(con, model):
    result = con.execute(f"select * from {model} order by all")
    return [column[0] for column in result.description], result.fetchall()


def test_wage_cells_copy_equals_the_mart(build_models):
    con = build_models(ROWS, SAMPLE, CELLS, COPY)

    columns, expected = _rows_of(con, CELLS)
    copy_columns, rows = _rows_of(con, COPY)

    assert sorted(copy_columns) == sorted(columns)
    assert len(rows) == len(expected) == 4
    named = {
        (row["race3"], row["pexp_year"]): row
        for row in (dict(zip(copy_columns, values, strict=True)) for values in rows)
    }
    first = named[1, 15]
    assert first["ln_wage_real_wk_mean"] == pytest.approx(
        (10 * log(500) + 30 * log(1000)) / 40
    )
    assert (first["n_obs_hr"], first["weight_sum_hr"]) == (2, pytest.approx(4.0))
    assert (named[1, 20]["n_obs_wk"], named[1, 20]["n_obs_hr"]) == (1, 0)
    assert (named[1, 30]["n_obs_wk"], named[1, 30]["n_obs_hr"]) == (0, 1)
    for row in expected:
        original = dict(zip(columns, row, strict=True))
        assert named[original["race3"], original["pexp_year"]] == {
            name: pytest.approx(value, rel=1e-9) if isinstance(value, float) else value
            for name, value in original.items()
        }


@pytest.mark.parametrize(
    ("damage", "found"),
    [
        (None, 0),
        ("set n_obs_wk = n_obs_wk + 1 where race3 = 2", 1),
        ("set n_obs_hr = n_obs_hr + 1 where race3 = 2", 1),
        ("set ln_wage_real_wk_mean = ln_wage_real_wk_mean * (1 + 1e-8)", 3),
        ("set ln_wage_real_hr_mean = ln_wage_real_hr_mean * (1 + 1e-8)", 3),
        ("set weight_sum_wk = weight_sum_wk * (1 + 1e-8)", 3),
        ("set weight_sum_hr = weight_sum_hr * (1 + 1e-8)", 3),
        ("set ln_wage_real_wk_mean = ln_wage_real_wk_mean * (1 + 1e-11)", 0),
        ("set ln_wage_real_wk_mean = null where race3 = 2", 1),
        ("set ln_wage_real_hr_mean = 1 where pexp_year = 20", 1),
        ("set weight_sum_wk = null where race3 = 2", 1),
        ("set weight_sum_hr = 1 where pexp_year = 20", 1),
    ],
)
def test_comparison_finds_a_changed_value(build_models, damage, found):
    con = build_models(ROWS, SAMPLE, CELLS, COPY)
    con.execute(f"create table damaged as select * from {COPY}")
    if damage:
        con.execute(f"update damaged {damage}")
    con.execute(f"create or replace view {COPY} as select * from damaged")

    assert len(_compare(con)) == found


@pytest.mark.parametrize(
    "select",
    [
        f"select * from {COPY} where race3 != 2",
        f"select * from {COPY} union all"
        f" select * replace (3 as race3) from {COPY} where race3 = 2",
        f"select * replace (case race3 when 2 then 'x' else educ_scheme end"
        f" as educ_scheme) from {COPY}",
    ],
    ids=["missing", "extra", "other_scheme"],
)
def test_comparison_finds_a_cell_on_one_side(build_models, select):
    con = build_models(ROWS, SAMPLE, CELLS, COPY)
    con.execute(f"create table damaged as {select}")
    con.execute(f"create or replace view {COPY} as select * from damaged")

    assert _compare(con)


def _compare(con) -> list:
    return con.execute(render_model(EQUALS)).fetchall()


def test_comparison_stops_the_build():
    # the project default is `warn`
    sql = (DBT_DIR / "tests" / "singular" / f"{EQUALS}.sql").read_text()

    assert "{{ config(severity='error') }}" in sql
