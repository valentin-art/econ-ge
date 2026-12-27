import polars as pl
import pytest

from src.transforms.occupations.mobility import (
    between_surveys,
    mark_classification_changes,
    within_interview,
)


def _people(**columns: list) -> pl.DataFrame:
    """Employed men aged 30 with CPSIDP 1, 2, ...; `columns` replace the defaults."""
    n = len(next(iter(columns.values())))
    defaults = {
        "CPSIDP": list(range(1, n + 1)),
        "sex": [1] * n,
        "age": [30] * n,
        "weight": [1.0] * n,
        "EMPSTAT": [10] * n,
        "occ1990dd": [4] * n,
        "occ1990dd_ly": [4] * n,
        "occ_group": [1] * n,
        "occ_group_ly": [1] * n,
    }
    return pl.DataFrame(defaults | columns, schema_overrides={"CPSIDP": pl.Int64})


def _values(rows: pl.DataFrame, variable: str) -> tuple:
    return rows.filter(pl.col("variable") == variable).select("n", "share_moved").row(0)


def test_one_mover_of_four_at_equal_weight_is_a_quarter() -> None:
    rows = within_interview(_people(occ1990dd=[4, 4, 4, 7]), 1990)

    assert _values(rows, "occ1990dd") == (4, 0.25)


def test_the_share_within_an_interview_is_weighted() -> None:
    silver = _people(occ_group=[2, 1], weight=[3.0, 1.0])

    assert _values(within_interview(silver, 1990), "occ_group") == (2, 0.75)


def test_within_an_interview_only_the_employed_with_both_sides_count() -> None:
    silver = _people(
        EMPSTAT=[10, 12, 21, 10, 10],
        occ1990dd=[7, 4, 7, None, 7],
        occ1990dd_ly=[4, 4, 4, 4, None],
    )

    assert _values(within_interview(silver, 1990), "occ1990dd") == (2, 0.5)


def test_another_code_in_the_same_group_is_a_move_in_codes_only() -> None:
    within = within_interview(_people(occ1990dd=[7]), 1990)
    between = between_surveys(
        _people(occ1990dd=[4]), _people(occ1990dd=[7], age=[31]), 1991
    )

    for rows in (within, between):
        assert _values(rows, "occ1990dd") == (1, 1.0)
        assert _values(rows, "occ_group") == (1, 0.0)


def test_pairs_take_the_weight_of_the_earlier_survey() -> None:
    earlier = _people(weight=[3.0, 1.0])
    later = _people(occ1990dd=[7, 4], weight=[1.0, 9.0])

    rows = between_surveys(earlier, later, 1991)

    assert _values(rows, "occ1990dd") == (2, 0.75)
    assert rows["year"].to_list() == [1991, 1991]
    assert rows["previous_year"].to_list() == [1990, 1990]


def test_between_surveys_reads_this_years_occupation_on_both_sides() -> None:
    rows = between_surveys(
        _people(occ1990dd=[4], occ1990dd_ly=[9]),
        _people(occ1990dd=[4], occ1990dd_ly=[8]),
        1991,
    )

    assert _values(rows, "occ1990dd") == (1, 0.0)


@pytest.mark.parametrize(
    ("column", "later_value", "n"),
    [
        ("age", 29, 0),
        ("age", 30, 1),
        ("age", 32, 1),
        ("age", 33, 0),
        ("sex", 2, 0),
        ("CPSIDP", 2, 0),
        ("EMPSTAT", 12, 1),
        ("EMPSTAT", 21, 0),
        ("occ1990dd", None, 0),
    ],
)
def test_who_is_a_pair(column: str, later_value: int | None, n: int) -> None:
    later = _people(**{column: [later_value]})

    assert _values(between_surveys(_people(age=[30]), later, 1991), "occ1990dd")[0] == n


def test_the_employment_of_the_earlier_survey_counts_too() -> None:
    rows = between_surveys(_people(EMPSTAT=[21]), _people(EMPSTAT=[10]), 1991)

    assert _values(rows, "occ1990dd") == (0, None)


@pytest.mark.parametrize("cpsidp", [[0], [None]])
def test_cpsidp_zero_or_null_links_nobody(cpsidp: list) -> None:
    people = _people(CPSIDP=cpsidp)

    assert _values(between_surveys(people, people, 1991), "occ1990dd") == (0, None)


@pytest.mark.parametrize("repeated_in", ["earlier", "later"])
def test_a_cpsidp_repeated_within_a_year_is_left_out(repeated_in: str) -> None:
    # The second holder of CPSIDP 1 is not employed, and still spoils the link.
    once = _people(CPSIDP=[1, 2], occ1990dd=[4, 4])
    twice = _people(CPSIDP=[1, 1, 2], EMPSTAT=[10, 21, 10])
    years = (twice, once) if repeated_in == "earlier" else (once, twice)

    assert _values(between_surveys(*years, 1991), "occ1990dd") == (1, 0.0)


def test_surveys_without_links_give_an_empty_row() -> None:
    unlinked = _people(CPSIDP=[0, 0])

    rows = between_surveys(unlinked, unlinked, 1971)

    assert rows.select("year", "variable", "n", "share_moved").rows() == [
        (1971, "occ1990dd", 0, None),
        (1971, "occ_group", 0, None),
    ]


def test_both_measures_mark_the_year_the_classification_changes() -> None:
    silver = _people(occ1990dd=[4])
    rows = pl.concat(
        [
            within_interview(silver, 1982),
            within_interview(silver, 1983),
            between_surveys(silver, silver, 1983),
        ]
    )
    classes = pl.DataFrame({"year": [1982, 1983], "occ_class": ["1970", "1980"]})

    marked = mark_classification_changes(rows, classes)

    assert marked.select("measure", "year", "classification_change").unique(
        maintain_order=True
    ).rows() == [
        ("within_interview", 1982, False),
        ("within_interview", 1983, True),
        ("between_surveys", 1983, True),
    ]
