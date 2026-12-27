"""Runs dbt model and singular test SQL in in-memory DuckDB, without dbt or Jinja.

Only the macros of `MACROS`, `config`, `ref`, `source` and `var` are replaced, so a model
using more Jinja fails here.
"""

import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import duckdb
import pytest
import yaml

DBT_DIR = Path(__file__).resolve().parents[3] / "dbt"

# The stg_cps_asec columns the CPS models read, and nilf, which no sample may read.
STG_COLUMNS = {
    "survey_year": "integer",
    "income_year": "integer",
    "sex": "integer",
    "age": "integer",
    "weight": "double",
    "educ_group": "integer",
    "educ_scheme": "varchar",
    "race3": "integer",
    "pexp": "double",
    "wage_real_wk": "double",
    "wage_real_hr": "double",
    "wage_low_wk_km": "boolean",
    "wage_low_hr_km": "boolean",
    "wage_worker": "boolean",
    "self_employed": "boolean",
    "classwly": "integer",
    "government_worker": "boolean",
    "full_year": "boolean",
    "full_time": "boolean",
    "full_time_self": "boolean",
    "nilf": "boolean",
    "wgt_wks": "double",
    "wgt_hrs": "double",
    "_prov_wage_allocation_allocated": "boolean",
    "_prov_weeks_allocation_allocated": "boolean",
    "_prov_hours_allocation_allocated": "boolean",
}

# A row inside both wage samples under every setting.
BASE_ROW = {
    "survey_year": 1990,
    "income_year": 1989,
    "sex": 1,
    "age": 40,
    "weight": 100.0,
    "educ_group": 2,
    "educ_scheme": "cps_educ_educ4",
    "race3": 1,
    "pexp": 15.0,
    "wage_real_wk": 500.0,
    "wage_real_hr": 12.5,
    "wage_low_wk_km": False,
    "wage_low_hr_km": False,
    "wage_worker": True,
    "self_employed": False,
    "classwly": 22,
    "government_worker": False,
    "full_year": True,
    "full_time": True,
    "full_time_self": True,
    "nilf": False,
    "wgt_wks": 5000.0,
    "wgt_hrs": 200000.0,
    "_prov_wage_allocation_allocated": False,
    "_prov_weeks_allocation_allocated": False,
    "_prov_hours_allocation_allocated": False,
}


def project_vars() -> dict[str, Any]:
    return yaml.safe_load((DBT_DIR / "dbt_project.yml").read_text())["vars"]


MACROS = ("cps_wage_sample", "silver_columns_every_year")


def expand_macros(sql: str) -> str:
    """Inline the calls of `MACROS`; an argument is a quoted word or a `ref(..)`."""
    for name in MACROS:
        source = (DBT_DIR / "macros" / f"{name}.sql").read_text()
        match = re.search(
            rf"\{{% macro {name}\(([^)]*)\) %\}}\n(.*)\{{% endmacro %\}}",
            source,
            re.DOTALL,
        )
        assert match is not None, f"no macro {name}"
        params, body = match.groups()

        def inline(call: re.Match, params=params, body=body) -> str:
            pairs = zip(params.split(","), call[1].split(","), strict=True)
            for param, arg in pairs:
                arg = arg.strip()
                value = arg.strip("'") if arg[0] == "'" else f"{{{{ {arg} }}}}"
                body = body.replace(f"{{{{ {param.strip()} }}}}", value)
            return body

        sql = re.sub(rf"\{{\{{\s*{name}\((.*?)\)\s*\}}\}}", inline, sql)
    return sql


def render_model(model: str, **overrides: Any) -> str:
    (path,) = (
        path
        for folder in ("models", "tests")
        for path in (DBT_DIR / folder).rglob(f"{model}.sql")
    )
    return render_sql(path.read_text(), **overrides)


def render_sql(sql: str, **overrides: Any) -> str:
    settings = project_vars()
    assert set(overrides) <= set(settings), "override of a var the project lacks"
    settings |= overrides

    sql = expand_macros(sql)
    sql = re.sub(r"\{\{\s*config\(.*?\)\s*\}\}", "", sql, flags=re.DOTALL)
    sql = re.sub(r"\{\{\s*ref\(['\"](\w+)['\"]\)\s*\}\}", r"\1", sql)
    sql = re.sub(
        r"\{\{\s*source\(['\"](\w+)['\"],\s*['\"](\w+)['\"]\)\s*\}\}", r"\1.\2", sql
    )
    sql = re.sub(
        r"\{\{\s*var\(['\"](\w+)['\"]\)\s*\}\}",
        lambda match: str(settings[match[1]]),
        sql,
    )
    assert "{{" not in sql and "{%" not in sql, f"unsupported Jinja in {sql}"
    return sql


@pytest.fixture
def build_models() -> Callable[..., duckdb.DuckDBPyConnection]:
    """Load stg_cps_asec from rows (changes to BASE_ROW) and create the models as views.

    Models are created in the order given, so a referenced one comes first.
    """

    def build(
        rows: list[dict[str, Any]], *models: str, **overrides: Any
    ) -> duckdb.DuckDBPyConnection:
        con = duckdb.connect()
        columns = ", ".join(f"{name} {dtype}" for name, dtype in STG_COLUMNS.items())
        con.execute(f"create table stg_cps_asec ({columns})")
        for row in rows:
            assert set(row) <= set(STG_COLUMNS), "column the fixture table lacks"
            values = list((BASE_ROW | row).values())
            marks = ", ".join("?" * len(values))
            con.execute(f"insert into stg_cps_asec values ({marks})", values)
        for model in models:
            con.execute(f"create view {model} as {render_model(model, **overrides)}")
        return con

    return build
