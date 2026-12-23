"""Spike (EP-78, 78.1): how DuckDB reads a Parquet with columns differing only in case."""

import duckdb
import polars as pl


def _read(tmp_path):
    path = tmp_path / "t.parquet"
    pl.DataFrame(
        {"AGE": [1, 2], "age": [10, 20], "SEX": [1, 2], "sex": [5, 6]}
    ).write_parquet(path)
    return path, duckdb.connect()


def test_polars_keeps_case_colliding_columns(tmp_path):
    path, _ = _read(tmp_path)
    assert pl.read_parquet(path).columns == ["AGE", "age", "SEX", "sex"]


def test_duckdb_star_renames_lowercase_duplicates(tmp_path):
    path, con = _read(tmp_path)
    rel = con.sql(f"select * from read_parquet('{path}')")
    assert rel.columns == ["AGE", "age_1", "SEX", "sex_1"]
    assert rel.fetchall() == [(1, 10, 1, 5), (2, 20, 2, 6)]


def test_duckdb_quoted_lowercase_resolves_to_uppercase_column(tmp_path):
    path, con = _read(tmp_path)
    rel = con.sql(f'select "AGE", "age" from read_parquet(\'{path}\')')
    assert rel.fetchall() == [(1, 1), (2, 2)]  # "age" silently returns AGE, not 10/20
