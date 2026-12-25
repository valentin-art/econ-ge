"""The model_outputs.katz_murphy_estimates source and view against D-77 and D-85."""

import duckdb
import yaml
from conftest import DBT_DIR, render_model

COLUMNS = {
    "run_name": "varchar",
    "regression": "varchar",
    "first_year": "bigint",
    "last_year": "bigint",
    "trend": "varchar",
    "term": "varchar",
    "estimate": "double",
    "std_error": "double",
    "published": "double",
    "n_obs": "bigint",
    "r_squared": "double",
}


def _source_location(data_root):
    sources = yaml.safe_load((DBT_DIR / "models" / "sources.yml").read_text())
    (table,) = (
        table
        for source in sources["sources"]
        if source["name"] == "model_outputs"
        for table in source["tables"]
        if table["name"] == "katz_murphy_estimates"
    )
    location = table["meta"]["external_location"]
    return location.replace("{{ env_var('DATA_ROOT') }}", str(data_root))


def test_view_adds_the_difference_to_the_rows_of_every_katz_murphy_run(tmp_path):
    # 0.75 - 0.5 = 0.25; no difference without a published number.
    runs = {
        "katz_murphy_aa": (
            ("linear", 1963, 1987, "linear", "supply", 0.75, 0.125, 0.5, 25, 0.875),
            0.25,
        ),
        "katz_murphy_akk": (
            ("long", 1963, 2024, "linear", "time", 0.5, 0.25, None, 62, 0.75),
            None,
        ),
    }
    con = duckdb.connect()
    columns = ", ".join(f"{name} {dtype}" for name, dtype in COLUMNS.items())
    for run_name, (row, _) in runs.items():
        folder = tmp_path / "outputs" / "models" / run_name
        folder.mkdir(parents=True)
        con.execute(f"create or replace table run ({columns}, unlisted integer)")
        marks = ", ".join("?" * len(COLUMNS))
        con.execute(f"insert into run values ({marks}, 1)", [run_name, *row])
        con.execute(f"copy run to '{folder / 'katz_murphy_estimates.parquet'}'")

    con.execute("create schema model_outputs")
    con.execute(
        "create view model_outputs.katz_murphy_estimates as "
        f"select * from {_source_location(tmp_path)}"
    )
    result = con.execute(render_model("katz_murphy_estimates"))

    assert [column[0] for column in result.description] == [*COLUMNS, "difference"]
    assert sorted(result.fetchall()) == [
        (run_name, *row, difference) for run_name, (row, difference) in runs.items()
    ]
