import polars as pl
import pytest

from src.transforms.occupations.crosswalk import (
    build_code_table,
    build_group_table,
    clean_dorn_table,
)

VALID = {4, 23, 230, 873}


def _dorn(rows: list[tuple]) -> pl.DataFrame:
    return pl.DataFrame(
        {"occ": [r[0] for r in rows], "occ1990dd": [r[1] for r in rows]},
        strict=False,
    )


def _files(**by_year: list[tuple]) -> dict[int, pl.DataFrame]:
    files = {y: _dorn([(1.0, 4.0)]) for y in (1960, 1970, 1980, 1990, 2000, 2010)}
    return files | {int(k[1:]): _dorn(v) for k, v in by_year.items()}


def _range(table: pl.DataFrame, start_year: int) -> dict[int, int | None]:
    part = table.filter(pl.col("start_year") == start_year)
    return dict(part.select("code", "occ1990dd").iter_rows())


def test_string_codes_and_no_occupation_targets():
    raw = _dorn([("0000", 4.0), ("0010", 23.0), ("9920", 991.0), ("30", 905.0)])

    table = clean_dorn_table(raw, VALID)

    assert table.rows() == [(0, 4), (10, 23), (9920, None), (30, None)]


def test_874_is_read_as_873():
    raw = _dorn([(873.0, 874.0), (874.0, 873.0), (999.0, 999.0)])

    assert clean_dorn_table(raw, VALID).rows() == [
        (873, 873),
        (874, 873),
        (999, None),
    ]


def test_unknown_target_is_named():
    with pytest.raises(ValueError, match="877"):
        clean_dorn_table(_dorn([(1.0, 877.0)]), VALID)


def test_duplicate_code_after_the_cast_raises():
    with pytest.raises(ValueError, match="twice"):
        clean_dorn_table(_dorn([("0010", 4.0), ("10", 23.0)]), VALID)


def test_code_table_by_range():
    table = build_code_table(
        _files(
            y1960=[(0.0, 23.0)],
            y1970=[(0.0, 999.0)],
            y2000=[(23.0, 230.0)],
        ),
        VALID,
    )

    assert table.columns == ["start_year", "end_year", "code", "occ1990dd", "route"]
    assert table["route"].unique().to_list() == ["dorn"]
    assert table.select("start_year", "end_year").unique().sort(
        "start_year"
    ).rows() == [
        (1968, 1970),
        (1971, 1982),
        (1983, 1991),
        (1992, 2002),
        (2003, 2010),
        (2011, 2019),
    ]
    # 1960 code 0 is a real occupation; NIU is 999 there and 0 later (D-116).
    assert _range(table, 1968) == {0: 23, 999: None}
    assert _range(table, 1971) == {0: None}
    assert _range(table, 1983) == {0: None, 1: 4, 905: None}
    assert _range(table, 1992) == {0: None, 1: 4, 905: None}
    assert _range(table, 2003) == {0: None, 230: 230, 9840: None}
    assert _range(table, 2011) == {0: None, 1: 4, 9840: None}


def test_niu_row_is_added_from_1971():
    table = build_code_table(_files(y1970=[(1.0, 4.0)]), VALID)

    assert _range(table, 1971) == {0: None, 1: 4}


@pytest.mark.parametrize(
    "files",
    [
        {"y1960": [(999.0, 4.0)]},
        {"y1970": [(0.0, 4.0)]},
        {"y1980": [(905.0, 4.0)]},
        {"y1990": [(905.0, 4.0)]},
        {"y2000": [(984.0, 4.0)]},
        {"y2010": [("9840", 4.0)]},
    ],
)
def test_real_target_for_a_code_without_occupation_raises(files):
    with pytest.raises(ValueError, match="without an occupation"):
        build_code_table(_files(**files), VALID)


def _recode(rows: list[tuple]) -> pl.DataFrame:
    return pl.DataFrame(rows, schema=["occ1990dd", "Recode"], orient="row")


def test_groups_by_recode_and_the_exception():
    recodes = [11, 12, 13, 21, 22, 23, 31, 32, 33, 34, 40]
    recode = _recode([(i, r) for i, r in enumerate(recodes)] + [(472, 40), (473, 40)])

    table = build_group_table(recode)

    assert table.columns == ["start_year", "end_year", "occ1990dd", "occ_group"]
    assert table["occ_group"].to_list() == [1, 1, 1, 2, 2, 3, 3, 4, 4, 4, 5, 4, 5]
    assert table.select("start_year", "end_year").unique().rows() == [(1968, 2025)]


def test_unknown_recode_raises():
    with pytest.raises(ValueError, match="50"):
        build_group_table(_recode([(4, 11), (5, 50)]))
