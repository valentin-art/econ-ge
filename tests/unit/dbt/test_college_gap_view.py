"""The model_outputs.college_gap view against D-77."""

import duckdb
from conftest import render_model


def test_view_returns_the_listed_columns_of_every_source_row():
    rows = [
        ("base", 1989, 0.5, 0.25, 0),
        ("base", 1990, 0.75, 0.5, 2),
    ]
    con = duckdb.connect()
    con.execute("create schema model_outputs")
    con.execute(
        "create table model_outputs.college_gap (run_name varchar, "
        "income_year bigint, gap double, gap_raw double, n_missing_cells bigint, "
        "unlisted integer)"
    )
    con.executemany(
        "insert into model_outputs.college_gap values (?, ?, ?, ?, ?, 1)", rows
    )

    result = con.execute(render_model("college_gap"))

    assert [column[0] for column in result.description] == [
        "run_name",
        "income_year",
        "gap",
        "gap_raw",
        "n_missing_cells",
    ]
    assert sorted(result.fetchall()) == rows
