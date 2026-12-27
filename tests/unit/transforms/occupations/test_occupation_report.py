import polars as pl
import pytest
from polars.testing import assert_frame_equal

from src.transforms.occupations.report import (
    SILVER_COLUMNS,
    ambiguity,
    code_jumps,
    coverage,
    group_shares,
    occupation_cells,
)

SCHEMA = {
    "survey_year": pl.Int16,
    "weight": pl.Float64,
    "EMPSTAT": pl.Int8,
    "WKSWORK2": pl.Int8,
    "OCC": pl.Int16,
    "OCCLY": pl.Int16,
    "occ1990dd": pl.Int16,
    "occ1990dd_ly": pl.Int16,
    "occ_class": pl.String,
    "occ_group": pl.Int8,
    "occ_group_ly": pl.Int8,
}


def _person(**values) -> dict:
    """An employed person who also worked last year, all columns mapped."""
    person = {
        "survey_year": 1990,
        "weight": 1.0,
        "EMPSTAT": 10,
        "WKSWORK2": 6,
        "OCC": 4,
        "OCCLY": 4,
        "occ1990dd": 4,
        "occ1990dd_ly": 4,
        "occ_class": "1980",
        "occ_group": 1,
        "occ_group_ly": 1,
    }
    return person | values


def _cells(*people: dict) -> pl.DataFrame:
    silver = pl.LazyFrame(list(people), schema=SCHEMA)
    return occupation_cells(silver).collect()


def test_the_silver_columns_are_those_the_cells_read() -> None:
    assert sorted(SILVER_COLUMNS) == sorted(SCHEMA)


def test_coverage_is_weighted() -> None:
    cells = _cells(
        _person(weight=1.0, occ1990dd=None, occ_group=None, WKSWORK2=None),
        _person(weight=3.0, occ_group=None, WKSWORK2=None),
    )

    out = coverage(cells)

    assert out.rows() == [(1990, "OCC", "1980", 2, 0.75, 0.0)]


@pytest.mark.parametrize(
    ("empstat", "weeks", "expected"),
    [
        (10, None, ["OCC"]),
        (12, 0, ["OCC"]),
        (21, None, []),
        (36, 1, ["OCCLY"]),
        (21, 6, ["OCCLY"]),
    ],
)
def test_worker_universes(empstat, weeks, expected) -> None:
    out = coverage(_cells(_person(EMPSTAT=empstat, WKSWORK2=weeks)))

    assert out["variable"].to_list() == expected


def test_group_shares_change_and_classification_mark() -> None:
    people = [
        _person(survey_year=1982, occ_class="1970", occ_group=1),
        _person(survey_year=1982, occ_class="1970", occ_group=2),
        _person(survey_year=1983, occ_group=1, weight=3.0),
        _person(survey_year=1983, occ_group=2),
        # Without a group: not in the denominator.
        _person(survey_year=1983, occ_group=None, weight=10.0),
        _person(survey_year=1984, occ_group=1),
    ]
    out = group_shares(_cells(*people)).filter(pl.col("variable") == "OCC")

    totals = out.group_by("year").agg(pl.col("share").sum())["share"]
    assert totals.to_list() == [1.0, 1.0, 1.0]
    two = out.filter(pl.col("occ_group") == 2)
    assert two.select("year", "share", "change", "classification_change").rows() == [
        (1982, 0.5, None, False),
        (1983, 0.25, -0.25, True),
        # Absent in 1984: a row with share 0.
        (1984, 0.0, -0.25, False),
    ]
    assert out["occ_group"].unique().sort().to_list() == [1, 2, 3, 4, 5]


def test_last_years_shares_start_where_it_has_groups() -> None:
    people = [
        _person(
            survey_year=1962,
            occ_class=None,
            OCCLY=None,
            occ1990dd_ly=None,
            occ_group_ly=None,
        ),
        _person(survey_year=1963, occ_class=None),
    ]
    out = group_shares(_cells(*people)).filter(
        pl.col("variable") == "OCCLY", pl.col("occ_group") == 1
    )

    assert out.select("year", "share", "change").rows() == [(1963, 1.0, None)]
    empty = coverage(_cells(*people)).filter(
        pl.col("year") == 1962, pl.col("variable") == "OCCLY"
    )
    assert empty.select("n", "share_occ1990dd").rows() == [(1, 0.0)]


def test_code_jumps_only_at_classification_changes_from_1971() -> None:
    def year(survey_year, occ_class, codes):
        return [
            _person(
                survey_year=survey_year,
                occ_class=occ_class,
                occ1990dd=code,
                WKSWORK2=None,
            )
            for code in codes
        ]

    people = (
        year(1967, None, [None])
        + year(1968, "1960", [4, 7])
        + year(1970, "1960", [4, 7])
        + year(1971, "1970", [4, 4, 4, 8])
        + year(1972, "1970", [8])
    )

    out = code_jumps(_cells(*people))

    assert_frame_equal(
        out,
        pl.DataFrame(
            {
                "year": [1971, 1971, 1971],
                "variable": ["OCC", "OCC", "OCC"],
                "occ1990dd": [7, 4, 8],
                "share_before": [0.5, 0.5, 0.0],
                "share_after": [0.0, 0.75, 0.25],
                "change": [-0.5, 0.25, 0.25],
            }
        ),
    )


def test_code_jumps_keep_the_twenty_largest() -> None:
    before = [_person(survey_year=1982, occ_class="1970", occ1990dd=900, WKSWORK2=None)]
    # Code c has weight c of 325 = 1 + ... + 25, so the smallest five drop out.
    after = [
        _person(occ1990dd=c, survey_year=1983, weight=float(c), WKSWORK2=None)
        for c in range(1, 26)
    ]

    out = code_jumps(_cells(*before, *after))

    assert out["occ1990dd"].to_list() == [900, *range(25, 6, -1)]


def _code_table(rows: list[tuple]) -> pl.DataFrame:
    columns = ["start_year", "end_year", "code"]
    columns += [f"ambiguous_{c}" for c in ("routes", "census2018", "tp59", "any")]
    return pl.DataFrame(rows, schema=columns, orient="row")


def test_ambiguity_by_year_range_and_source_code() -> None:
    table = _code_table(
        [
            (1983, 1991, 4, True, None, None, True),
            (1983, 1991, 7, False, None, None, False),
            (1992, 2002, 4, False, None, None, False),
        ]
    )
    cells = _cells(
        _person(OCC=4, weight=1.0, OCCLY=7),
        _person(OCC=7, weight=2.0, OCCLY=7),
        # No row for the code, and no occ1990dd (outside the denominator).
        _person(OCC=999, weight=5.0, OCCLY=7),
        _person(OCC=4, weight=8.0, OCCLY=7, occ1990dd=None),
    )

    out = ambiguity(cells, table)

    shares = {
        (variable, criterion): (true, false, null)
        for _, variable, criterion, true, false, null in out.rows()
    }
    assert shares[("OCC", "routes")] == (0.125, 0.25, 0.625)
    assert shares[("OCC", "tp59")] == (0.0, 0.0, 1.0)
    assert shares[("OCCLY", "routes")] == (0.0, 1.0, 0.0)
    assert out.height == 8
