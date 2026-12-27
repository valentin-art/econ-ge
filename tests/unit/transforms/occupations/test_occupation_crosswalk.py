import polars as pl
import pytest

from src.transforms.occupations.crosswalk import (
    add_ambiguity_criteria,
    build_code_table,
    build_group_table,
    clean_dorn_table,
    extend_code_table,
    weighted_coverage,
)

VALID = {4, 23, 68, 159, 230, 387, 873}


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
    # 1960 code 0 is a real occupation; NIU is 999 until 1975 and 0 from 1976 (D-116).
    assert _range(table, 1968) == {0: 23, 999: None}
    assert _range(table, 1971) == {0: None, 999: None}
    assert _range(table, 1983) == {0: None, 1: 4, 905: None}
    assert _range(table, 1992) == {0: None, 1: 4, 905: None}
    assert _range(table, 2003) == {0: None, 230: 230, 9840: None}
    assert _range(table, 2011) == {0: None, 1: 4, 9840: None}


def test_niu_row_is_added_from_1971():
    table = build_code_table(_files(y1970=[(1.0, 4.0)]), VALID)

    assert _range(table, 1971) == {0: None, 1: 4, 999: None}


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


# `OCC90LY` route: 1990 code -> occ1990dd. 905 is military, without an occupation.
OCC1990 = pl.DataFrame(
    {"code": [5, 67, 159, 905], "occ1990dd": [387, 68, 159, None]},
)


def _data(rows: list[tuple]) -> pl.DataFrame:
    """Rows of YEAR, OCC, OCCLY, OCC90LY, OCC10LY."""
    return pl.DataFrame(
        rows,
        schema=dict.fromkeys(["YEAR", "OCC", "OCCLY", "OCC90LY", "OCC10LY"], pl.Int64),
        orient="row",
    )


def _extend(rows: list[tuple]):
    codes = build_code_table(
        _files(
            y1960=[(0.0, 23.0)],
            y2000=[(23.0, 230.0)],
            y2010=[("2000", 387.0), ("2010", 4.0)],
        ),
        VALID,
    )
    return extend_code_table(codes, OCC1990, _data(rows))


def _row(table: pl.DataFrame, start_year: int, code: int) -> tuple | None:
    part = table.filter(pl.col("start_year") == start_year, pl.col("code") == code)
    if not part.height:
        return None
    return part.select("occ1990dd", "route", "ambiguous_routes").row(0)


@pytest.mark.parametrize("start_year", [2003, 2011])
def test_gap_code_is_filled_through_occ90ly(start_year):
    table, _ = _extend([(start_year, 1230, 1230, 67, None)])

    assert _row(table, start_year, 1230) == (68, "occ90ly_fill", None)


def test_gaps_are_not_filled_before_2003():
    table, left_out = _extend([(1985, 77, 77, 67, None)])

    assert _row(table, 1983, 77) is None
    assert left_out[1983, 1991] == [77]


def test_codes_without_a_fill_are_left_out():
    # 4440 is seen only in `OCC`; the route of 5550 is military; 6660 has only NIU.
    table, left_out = _extend(
        [
            (2003, 4440, 1230, 67, None),
            (2004, None, 5550, 905, None),
            (2005, None, 6660, 999, None),
        ]
    )

    assert [_row(table, 2003, c) for c in (4440, 5550, 6660)] == [None] * 3
    assert left_out[2003, 2010] == [4440, 5550, 6660]


def test_niu_and_null_occ90ly_are_not_a_conflict():
    table, _ = _extend(
        [(2003 + i, None, 1230, occ90ly, None) for i, occ90ly in enumerate([67, 999])]
        + [(2005, None, 1230, 0, None), (2006, None, 1230, None, None)]
    )

    assert _row(table, 2003, 1230) == (68, "occ90ly_fill", None)


@pytest.mark.parametrize("year", [1968, 1985, 2003, 2020])
def test_two_occ90ly_of_one_code_raise(year):
    with pytest.raises(ValueError, match="two OCC90LY"):
        _extend([(year, None, 1, 67, 2000), (year, None, 1, 159, 2000)])


def test_routes_flag():
    table, _ = _extend(
        [
            (1968, 0, 0, 5, None),  # 0 is a real code here: 23 against 387
            (1985, 1, 1, 159, None),  # 4 against 159
            (1985, 905, 905, 159, None),  # military, null target
            (2003, 230, 230, 905, None),  # the route gives nothing
        ]
    )

    assert _row(table, 1968, 0) == (23, "dorn", True)
    assert _row(table, 1983, 1) == (4, "dorn", True)
    assert _row(table, 1983, 905) == (None, "dorn", None)
    assert _row(table, 2003, 230) == (230, "dorn", False)
    assert _row(table, 1971, 1) == (4, "dorn", None)  # never seen with `OCC90LY`


def test_2018_codes_go_through_occ10ly():
    table, left_out = _extend(
        [
            (2012, None, 3000, 67, None),  # a filled row of 2011-19
            (2020, None, 1000, 159, 2000),
            (2021, None, 1001, 5, 2000),
            (2022, None, 1002, 159, 3000),
            (2023, None, 1003, None, 2000),
            (2024, 4440, 1004, 159, 7777),  # 2010 code without a target
            (2025, None, 0, 999, 9999),
            (2025, None, 9840, 905, 2000),
        ]
    )

    assert _row(table, 2020, 1000) == (387, "occ10ly", True)
    assert _row(table, 2020, 1001) == (387, "occ10ly", False)
    assert _row(table, 2020, 1002) == (68, "occ10ly", None)
    assert _row(table, 2020, 1003) == (387, "occ10ly", None)
    assert _row(table, 2020, 0) == (None, "occ10ly", None)
    assert _row(table, 2020, 9840) == (None, "occ10ly", None)
    assert left_out[2020, 2025] == [1004, 4440]
    assert table.filter(pl.col("start_year") == 2020)[
        "end_year"
    ].unique().to_list() == [2025]


def test_two_occ10ly_of_one_code_raise():
    with pytest.raises(ValueError, match="two OCC10LY"):
        _extend([(2020, None, 1000, 159, 2000), (2025, None, 1000, 159, 2010)])


def test_niu_and_null_occ10ly_are_not_a_conflict():
    table, _ = _extend(
        [(2020, None, 1000, 159, occ10ly) for occ10ly in [2000, 9999, 0, None]]
    )

    assert _row(table, 2020, 1000) == (387, "occ10ly", True)


def test_weighted_coverage_by_range():
    table, _ = _extend([])
    data = pl.DataFrame(
        {
            "YEAR": [2003, 2003, 2003],
            "OCCLY": [230, 9840, 5550],  # mapped, military, not in the table
            "worker_weight": [3.0, 1.0, 1.0],
        }
    )

    assert weighted_coverage(table, data) == {(2003, 2010): 0.6}


def test_both_niu_codes_of_1971_82_are_not_pairs():
    table, left_out = _extend(
        [(year, 999, 999, occ90ly, None) for year, occ90ly in [(1971, 67), (1975, 159)]]
        + [(1976, 0, 0, 67, None), (1982, 0, 0, 159, None)]
    )

    assert _row(table, 1971, 999) == (None, "dorn", None)
    assert _row(table, 1971, 0) == (None, "dorn", None)
    assert left_out[1971, 1982] == []


def _codes(rows: list[tuple]) -> pl.DataFrame:
    """Rows of start_year, code, occ1990dd, ambiguous_routes."""
    return pl.DataFrame(
        [(start, start, code, occ, "dorn", flag) for start, code, occ, flag in rows],
        schema={
            "start_year": pl.Int32,
            "end_year": pl.Int32,
            "code": pl.Int64,
            "occ1990dd": pl.Int64,
            "route": pl.String,
            "ambiguous_routes": pl.Boolean,
        },
        orient="row",
    )


def _pairs(rows: list[tuple]) -> pl.DataFrame:
    schema = {"occ2010": pl.Int64, "occ2018": pl.Int64}
    return pl.DataFrame(rows, schema=schema, orient="row")


def _tp59(rows: list[tuple]) -> pl.DataFrame:
    """Rows of occ1970, occ1980, sex, count."""
    schema = {"occ1970": pl.Int64, "occ1980": pl.Int64, "sex": pl.String}
    return pl.DataFrame(rows, schema=schema | {"count": pl.Int64}, orient="row")


# The 1983-91 rows are Dorn's 1980 file; 905 has no target.
CODES_1980 = [(1983, 100, 4, None), (1983, 101, 23, None), (1983, 102, 4, None)]
CODES_1980 += [(1983, 905, None, None)]


def _criterion(table: pl.DataFrame, start_year: int, column: str) -> dict:
    part = table.filter(pl.col("start_year") == start_year)
    return dict(part.select("code", column).iter_rows())


def test_census2018_by_the_targets_of_the_2010_origins():
    codes = _codes(
        # 2003-10 gives 220 another target: only the 2011-19 rows count.
        [(2003, 220, 68, None), (2011, 200, 23, None), (2011, 210, 68, None)]
        + [(2011, 220, 23, None), (2011, 230, None, None), (2011, 300, 4, False)]
        + [(2020, code, 4, False) for code in range(300, 305)]
    )
    pairs = _pairs(
        [(200, 300), (210, 300), (200, 301), (220, 301), (200, 302), (230, 302)]
        + [(230, 303), (999, 303)]
    )

    table = add_ambiguity_criteria(codes, pairs, _tp59([]), 0.2)

    # 302: the origin without a target is ignored. 303: no valid origin. 304: none.
    assert _criterion(table, 2020, "ambiguous_census2018") == {
        300: True,
        301: False,
        302: False,
        303: None,
        304: None,
    }
    assert _criterion(table, 2011, "ambiguous_census2018")[300] is None


def test_tp59_share_of_workers_who_get_another_target():
    codes = _codes(
        CODES_1980
        + [(1971, code, 4, None) for code in (10, 11, 16, 17, 18)]
        + [(1971, 12, None, None), (1992, 10, 4, None)]
    )
    tp59 = _tp59(
        [
            (10, None, "total", 100),  # the printed total is not a component
            (10, 100, "total", 70),
            (10, 101, "total", 30),
            (10, 101, "female", 25),
            (11, 100, "total", 50),
            (11, 102, "total", 30),
            (11, 101, "total", 20),
            (12, 100, "total", 5),
            (16, 100, "total", 9),
            (16, 905, "total", 1),  # no target
            (17, 100, "total", 3),
            (17, 777, "total", 1),  # not a 1980 code of the table
            (513, 100, "total", 5),  # not a 1970 code
        ]
    )

    table = add_ambiguity_criteria(codes, _pairs([]), tp59, 0.2)

    # 30/100; 20/100, the threshold itself; 1/10; 1/4; not extracted; null target.
    assert _criterion(table, 1971, "tp59_other_share") == {
        10: 0.3,
        11: 0.2,
        16: 0.1,
        17: 0.25,
        18: None,
        12: None,
    }
    assert _criterion(table, 1971, "ambiguous_tp59") == {
        10: True,
        11: True,
        16: False,
        17: True,
        18: None,
        12: None,
    }
    assert _criterion(table, 1992, "tp59_other_share") == {10: None}


def test_any_criterion():
    codes = _codes(
        CODES_1980
        + [(1971, 10, 4, True), (1971, 11, 4, None), (1971, 14, 4, False)]
        + [(1971, 15, 4, None), (2011, 200, 23, None), (2011, 210, 68, None)]
        + [(2020, 300, 4, False), (2020, 303, 4, False)]
    )
    tp59 = _tp59([(11, 101, "total", 1)])

    table = add_ambiguity_criteria(codes, _pairs([(200, 300), (210, 300)]), tp59, 0.2)

    assert _criterion(table, 1971, "ambiguous_any") == {
        10: True,
        11: True,
        14: False,
        15: None,
    }
    assert _criterion(table, 2020, "ambiguous_any") == {300: True, 303: False}
    new = ["ambiguous_census2018", "ambiguous_tp59", "ambiguous_any"]
    assert table.columns == [*codes.columns, *new, "tp59_other_share"]
    assert table.select(codes.columns).equals(codes)
