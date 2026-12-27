"""The dbt models, tests and runs of `inequality` against `cps` (D-110)."""

import re

import duckdb
import pytest
import yaml
from conftest import BASE_ROW, DBT_DIR, STG_COLUMNS, expand_macros, render_model

from src.cleaning.base import Pipeline
from src.cleaning.steps.registry import STEP_BUILDERS
from src.gold.tables import parse_gold_file

CONFIG = DBT_DIR.parent / "config"
SAMPLE = "int_inequality_wage_sample"
# inequality_low_wage = usd_40 reads these two
USD_40 = {"wage_low_wk": "boolean", "wage_low_hr": "boolean"}
COLUMNS = STG_COLUMNS | USD_40
FLAGS = ["in_weekly_sample", "in_hourly_sample"]


def sample(rows, model=SAMPLE, **overrides) -> duckdb.DuckDBPyConnection:
    """`model` over its staging table holding `rows` (changes to BASE_ROW)."""
    staging = "stg_inequality" if model == SAMPLE else "stg_cps_asec"
    con = duckdb.connect()
    ddl = ", ".join(f"{name} {dtype}" for name, dtype in COLUMNS.items())
    con.execute(f"create table {staging} ({ddl})")
    for row in rows:
        values = BASE_ROW | {"wage_low_wk": False, "wage_low_hr": False} | row
        marks = ", ".join("?" * len(COLUMNS))
        con.execute(
            f"insert into {staging} values ({marks})", [values[n] for n in COLUMNS]
        )
    con.execute(f"create view {model} as {render_model(model, **overrides)}")
    return con


def test_default_flags_equal_those_of_cps():
    # wage_low_wk/_hr say the opposite of the `_km` columns: usd_67 reads the latter
    rows = [
        {"age": 20, "wage_low_wk": True, "wage_low_hr": True},
        {"age": 21, "wage_low_wk_km": True},
        {"age": 22, "wage_low_hr_km": True},
        {"age": 23, "full_year": False},
        {"age": 24, "wage_worker": False, "self_employed": True},
    ]
    query = (
        "select age, in_weekly_sample, in_hourly_sample, in_labor_sample, pexp_year,"
        " pexp_bin, weekly_weight, hourly_weight from {} order by age"
    )

    results = [
        sample(rows, model).execute(query.format(model)).fetchall()
        for model in (SAMPLE, "int_cps_wage_sample")
    ]

    assert results[0] == results[1]
    assert [row[1:4] for row in results[0]] == [
        (True, True, True),
        (False, True, True),
        (True, False, True),
        (False, True, True),
        (False, False, True),
    ]


def test_adds_no_column_of_its_own():
    names = [
        [r[0] for r in sample([{}], model).execute(f"describe {model}").fetchall()]
        for model in (SAMPLE, "int_cps_wage_sample")
    ]

    assert names[0] == names[1]


@pytest.mark.parametrize(
    ("setting", "low", "expected"),
    [
        ("usd_67", "wage_low_wk_km", (False, True)),
        ("usd_67", "wage_low_hr_km", (True, False)),
        ("usd_67", "wage_low_wk", (True, True)),
        ("usd_67", "wage_low_hr", (True, True)),
        ("usd_40", "wage_low_wk", (False, True)),
        ("usd_40", "wage_low_hr", (True, False)),
        ("usd_40", "wage_low_wk_km", (True, True)),
        ("usd_40", "wage_low_hr_km", (True, True)),
    ],
)
def test_low_wage_setting_picks_the_columns(setting, low, expected):
    con = sample([{low: True}], inequality_low_wage=setting)

    assert (
        con.execute(f"select {', '.join(FLAGS)} from {SAMPLE}").fetchone() == expected
    )


@pytest.mark.parametrize("rows", [[], [{"sex": None}]], ids=["empty", "row_out"])
@pytest.mark.parametrize("column", FLAGS)
def test_unknown_low_wage_value_raises_on_read(rows, column):
    with pytest.raises(duckdb.ConversionException, match="usd_50"):
        con = sample(rows, inequality_low_wage="usd_50")
        con.execute(f"select {column} from {SAMPLE}").fetchall()


def missing_columns(tmp_path, *year_columns: list[str]) -> list[tuple[str, str]]:
    """The column check over one silver file per list of columns."""
    silver_dir = tmp_path / "silver" / "inequality"
    silver_dir.mkdir(parents=True)
    for year, names in enumerate(year_columns):
        columns = ", ".join(f"null::integer as {name}" for name in names)
        duckdb.execute(f"copy (select {columns}) to '{silver_dir}/{year}.parquet'")
    path = DBT_DIR / "tests" / "singular" / "inequality_silver_columns_every_year.sql"
    sql = expand_macros(path.read_text()).replace("{{ config(severity='error') }}", "")
    sql = sql.replace("{{ env_var('DATA_ROOT') }}", str(tmp_path))
    return duckdb.execute(sql).fetchall()


@pytest.mark.parametrize("column", ["wage_low_wk", "wage_low_hr", "wage_low_wk_km"])
def test_columns_check_names_the_file_and_the_missing_column(tmp_path, column):
    full = [name for name in COLUMNS if name != "nilf"]
    short = [name for name in full if name != column]

    found = missing_columns(tmp_path, full, short)

    path = tmp_path / "silver" / "inequality" / "1.parquet"
    assert found == [(str(path), column)]


def test_columns_check_takes_any_case(tmp_path):
    full = [name for name in COLUMNS if name != "nilf"]

    assert not missing_columns(tmp_path, [name.upper() for name in full])


def test_fixture_columns_come_from_the_inequality_config():
    path = CONFIG / "cleaning" / "inequality" / "pipeline.yaml"
    pipeline = Pipeline.from_config(path, STEP_BUILDERS)
    produced = set().union(*(step.produced_columns for step in pipeline.steps))
    renamed = {c.removesuffix("_SRC") for c in produced if c.endswith("_SRC")}
    inputs = {c.lower() for c in pipeline.known_input_columns - renamed}

    assert set(COLUMNS) - produced - inputs == set()


def gold_tables(name):
    content = yaml.safe_load((CONFIG / "gold" / f"{name}.yaml").read_text())
    return parse_gold_file(content, name).tables


def test_gold_tables_are_those_of_cps_over_the_inequality_sample():
    cps = yaml.safe_load((CONFIG / "gold" / "cps.yaml").read_text())["tables"]
    expected = {
        name.replace("cps", "inequality").removesuffix("_yaml"): table
        | {"source": SAMPLE}
        for name, table in cps.items()
    }
    found = yaml.safe_load((CONFIG / "gold" / "inequality.yaml").read_text())

    assert found == {"silver": "inequality", "tables": expected}
    used = {
        c.lower() for t in gold_tables("inequality").values() for c in t.used_columns()
    }
    path = DBT_DIR / "tests" / "singular" / "inequality_silver_columns_every_year.sql"
    listed = set(re.findall(r"\('(\w+)'\)", expand_macros(path.read_text())))
    flags = {*FLAGS, "in_labor_sample", "weekly_weight", "hourly_weight", "pexp_year"}
    assert used - flags - listed == set()


def test_cover_check_names_the_table_and_the_lost_year():
    con = duckdb.connect()
    # 1961 has wages only and 1962 nothing: the known gaps
    for name, years in [
        ("stg_inequality", [1961, 1962, 1963, 1964]),
        ("inequality_wage_cells", [1961, 1963]),
        ("inequality_labor_supply", [1964]),
    ]:
        rows = ", ".join(f"({year})" for year in years)
        con.execute(f"create table {name} as from (values {rows}) t (income_year)")

    found = con.execute(render_model("inequality_tables_cover_silver_years")).fetchall()

    assert sorted(found) == [
        ("inequality_labor_supply", 1963),
        ("inequality_wage_cells", 1964),
    ]


def test_default_dbt_build_leaves_inequality_out():
    # silver/inequality/ may be absent, and its view would fail the build
    selectors = yaml.safe_load((DBT_DIR / "selectors.yml").read_text())["selectors"]
    (default,) = (s for s in selectors if s.get("default"))
    excluded = {"method": "fqn", "value": "stg_inequality", "children": True}

    # dbt takes one `exclude` per set operator
    (excludes,) = (
        item["exclude"] for item in default["definition"]["union"] if "exclude" in item
    )
    assert excluded in excludes


@pytest.mark.parametrize("name", ["katz_murphy_aa", "katz_murphy_akk", "college_gap"])
def test_runs_equal_those_of_cps_but_for_the_inputs(name):
    cps, inequality = (
        yaml.safe_load((CONFIG / "models" / f"{run}.yaml").read_text())
        for run in (name, f"{name}_inequality")
    )

    assert inequality.pop("inputs") == {
        "wages": "inequality_wage_cells",
        "supply": "inequality_labor_supply",
    }
    assert cps.pop("inputs") == {
        "wages": "cps_wage_cells",
        "supply": "cps_labor_supply",
    }
    assert inequality == cps
