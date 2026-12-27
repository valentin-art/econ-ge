from pathlib import Path

import polars as pl
import pytest

from src.pipelines.occupation_report_pipeline import build_occupation_report


def _write_year(silver: Path, year: int, occ_class: str) -> None:
    pl.DataFrame(
        {
            "survey_year": [year],
            "CPSIDP": [7],
            "sex": [1],
            "age": [30],
            "weight": [2.0],
            "EMPSTAT": [10],
            "WKSWORK2": [None],
            "OCC": [4],
            "OCCLY": [None],
            "occ1990dd": [4],
            "occ1990dd_ly": [None],
            "occ_class": [occ_class],
            "occ_group": [1],
            "occ_group_ly": [None],
        }
    ).write_parquet(silver / f"{year}.parquet")


def _code_table(tmp_path: Path) -> Path:
    path = tmp_path / "codes.csv"
    path.write_text(
        "start_year,end_year,code,ambiguous_routes,ambiguous_census2018,"
        "ambiguous_tp59,ambiguous_any\n"
        "1971,1982,4,true,,,true\n"
        "1983,1991,4,false,,,false\n"
    )
    return path


def test_the_reports_are_written_from_the_year_files(tmp_path: Path) -> None:
    silver = tmp_path / "silver"
    silver.mkdir()
    _write_year(silver, 1982, "1970")
    _write_year(silver, 1983, "1980")
    pl.DataFrame({"other": [1]}).write_parquet(silver / "changes.parquet")

    written = build_occupation_report(silver, _code_table(tmp_path), tmp_path / "out")

    assert [p.name for p in written] == [
        "coverage.csv",
        "group_shares.csv",
        "code_jumps.csv",
        "ambiguity.csv",
        "mobility.csv",
    ]
    flagged = pl.read_csv(tmp_path / "out" / "ambiguity.csv")
    routes = flagged.filter(pl.col("criterion") == "routes")
    assert routes["share_true"].to_list() == [1.0, 0.0]
    # One person with the same CPSIDP in both years; no last year's occupation.
    mobility = pl.read_csv(tmp_path / "out" / "mobility.csv")
    assert mobility.columns == [
        "measure",
        "year",
        "previous_year",
        "variable",
        "n",
        "share_moved",
        "classification_change",
    ]
    between = mobility.filter(pl.col("measure") == "between_surveys")
    assert between.select("year", "previous_year", "n", "share_moved").rows() == [
        (1983, 1982, 1, 0.0),
        (1983, 1982, 1, 0.0),
    ]
    assert mobility["classification_change"].to_list() == [
        False,
        False,
        True,
        True,
        True,
        True,
    ]


def test_silver_without_the_new_columns_stops(tmp_path: Path) -> None:
    pl.DataFrame({"survey_year": [1990], "weight": [1.0]}).write_parquet(
        tmp_path / "1990.parquet"
    )

    with pytest.raises(ValueError, match="rebuild silver"):
        build_occupation_report(tmp_path, _code_table(tmp_path), tmp_path / "out")


def test_a_folder_without_years_stops(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="no silver years"):
        build_occupation_report(tmp_path, _code_table(tmp_path), tmp_path / "out")


def test_a_missing_year_is_not_paired_across(tmp_path: Path) -> None:
    silver = tmp_path / "silver"
    silver.mkdir()
    _write_year(silver, 1982, "1970")
    _write_year(silver, 1984, "1980")

    build_occupation_report(silver, _code_table(tmp_path), tmp_path / "out")

    mobility = pl.read_csv(tmp_path / "out" / "mobility.csv")
    assert set(mobility["measure"]) == {"within_interview"}
