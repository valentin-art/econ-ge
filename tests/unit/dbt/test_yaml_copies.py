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


SUPPLY = "cps_labor_supply"
SUPPLY_COPY = "cps_labor_supply_yaml"
SUPPLY_EQUALS = "cps_labor_supply_yaml_equals_sql"

# Cell 15 has hours and wages, one weekly wage row being outside the labor
# sample; cell 20 has hours only, cell 30 a wage only; 1961 has no hours (D-73).
NO_WAGE = {"wage_real_wk": None, "wage_real_hr": None}
NO_HOURS = {"wgt_hrs": 0.0, "wage_real_hr": None}
SUPPLY_ROWS = [
    ROWS[0],
    ROWS[1],
    NO_HOURS | {"wage_real_wk": 2000.0, "wgt_wks": 60.0},
    NO_WAGE | {"pexp": 20.0, "wgt_hrs": 5.0},
    NO_HOURS | {"pexp": 30.0},
    {"income_year": 1961},
]

COPIES = [(ROWS, CELLS, COPY), (SUPPLY_ROWS, SUPPLY, SUPPLY_COPY)]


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


def test_labor_supply_copy_equals_the_mart(build_models):
    con = build_models(SUPPLY_ROWS, SAMPLE, SUPPLY, SUPPLY_COPY)

    columns, expected = _rows_of(con, SUPPLY)
    copy_columns, rows = _rows_of(con, SUPPLY_COPY)

    assert sorted(copy_columns) == sorted(set(columns) - {"ftfy_equivalent"})
    named = {
        row["pexp_year"]: row
        for row in (dict(zip(copy_columns, values, strict=True)) for values in rows)
    }
    assert sorted(named) == [15, 20]
    first = named[15]
    assert (first["n_obs_hours"], first["hours_total"]) == (2, pytest.approx(4.0))
    assert (first["n_obs_wk"], first["weight_sum_wk"]) == (3, pytest.approx(100.0))
    assert first["wage_real_wk_mean"] == pytest.approx(
        (10 * 500 + 30 * 1000 + 60 * 2000) / 100
    )
    assert first["wage_real_hr_mean"] == pytest.approx((3 * 10 + 1 * 20) / 4)
    assert (named[20]["n_obs_wk"], named[20]["wage_real_wk_mean"]) == (0, None)
    for row in expected:
        original = dict(zip(columns, row, strict=True))
        del original["ftfy_equivalent"]
        assert named[original["pexp_year"]] == {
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

    assert len(_compare(con, COPY)) == found


# `found` rows: cell 15 has a value in every column, cell 20 only hours.
@pytest.mark.parametrize(
    ("column", "change", "found"),
    [
        (None, None, 0),
        ("n_obs_hours", "n_obs_hours + 1", 2),
        ("n_obs_wk", "n_obs_wk + 1", 2),
        ("n_obs_hr", "n_obs_hr + 1", 2),
        *(
            (column, change, found)
            for column, cells in [
                ("hours_total", 2),
                ("wage_real_wk_mean", 1),
                ("wage_real_hr_mean", 1),
                ("ln_wage_real_wk_mean", 1),
                ("ln_wage_real_hr_mean", 1),
                ("weight_sum_wk", 1),
                ("weight_sum_hr", 1),
            ]
            for change, found in [
                (f"{column} * (1 + 1e-8)", cells),
                (f"{column} * (1 + 1e-11)", 0),
                (f"case pexp_year when 20 then {column} end", 1),
                (f"coalesce({column}, 1)", 2 - cells),
            ]
        ),
    ],
)
def test_supply_comparison_finds_a_changed_value(build_models, column, change, found):
    con = build_models(SUPPLY_ROWS, SAMPLE, SUPPLY, SUPPLY_COPY)
    select = f"select * from {SUPPLY_COPY}"
    if column:
        select = f"select * replace ({change} as {column}) from {SUPPLY_COPY}"
    con.execute(f"create table damaged as {select}")
    con.execute(f"create or replace view {SUPPLY_COPY} as select * from damaged")

    assert len(_compare(con, SUPPLY_COPY)) == found


@pytest.mark.parametrize(("rows", "mart", "copy"), COPIES, ids=[CELLS, SUPPLY])
@pytest.mark.parametrize(
    "select",
    [
        "select * from {copy} where pexp_year != 20",
        "select * from {copy} union all"
        " select * replace (99 as pexp_year) from {copy} where pexp_year = 20",
        "select * replace (case pexp_year when 20 then 'x' else educ_scheme end"
        " as educ_scheme) from {copy}",
    ],
    ids=["missing", "extra", "other_scheme"],
)
def test_comparison_finds_a_cell_on_one_side(build_models, rows, mart, copy, select):
    con = build_models(rows, SAMPLE, mart, copy)
    con.execute(f"create table damaged as {select.format(copy=copy)}")
    con.execute(f"create or replace view {copy} as select * from damaged")

    assert _compare(con, copy)


def _compare(con, copy) -> list:
    return con.execute(render_model(f"{copy}_equals_sql")).fetchall()


@pytest.mark.parametrize("test", [EQUALS, SUPPLY_EQUALS])
def test_comparison_stops_the_build(test):
    # the project default is `warn`
    sql = (DBT_DIR / "tests" / "singular" / f"{test}.sql").read_text()

    assert "{{ config(severity='error') }}" in sql
