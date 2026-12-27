import polars as pl
import pytest

from src.transforms.occupations.onet import weighted_feature_mean
from src.transforms.occupations.onet31 import (
    education_scores,
    employment_links,
    job_zone_scores,
    knowledge_scores,
    soc_links,
)


def _education(rows: list[tuple[str, str, int, float]]) -> pl.DataFrame:
    return pl.DataFrame(
        rows,
        schema=["O*NET-SOC Code", "Scale ID", "Category", "Data Value"],
        orient="row",
    ).with_columns(pl.lit("2.D.1").alias("Element ID"))


def _values(scores: pl.DataFrame) -> dict[str, float]:
    return dict(zip(scores["code"], scores["value"]))


def test_education_is_the_mean_category_weighted_by_frequency():
    raw = _education(
        [
            ("11-1011.00", "RL", 6, 25.0),
            ("11-1011.00", "RL", 8, 75.0),
            ("29-1211.00", "RQ", 11, 100.0),
        ]
    )
    other = _education([("11-1011.00", "IM", 1, 100.0)]).with_columns(
        pl.lit("3.A.1").alias("Element ID")
    )

    scores = education_scores(pl.concat([raw, other]))

    # (6 * 25 + 8 * 75) / 100
    assert _values(scores) == {"11-1011": 7.5, "29-1211": 11.0}
    assert set(scores["element"]) == {"required_education"}


def test_detailed_codes_of_a_soc_are_weighted_equally():
    raw = _education(
        [
            ("11-1011.00", "RL", 4, 100.0),
            ("11-1011.03", "RQ", 6, 50.0),
            ("11-1011.03", "RQ", 10, 50.0),
        ]
    )
    zones = pl.DataFrame(
        {"O*NET-SOC Code": ["11-1011.00", "11-1011.03"], "Job Zone": [5, 2]}
    )

    assert _values(education_scores(raw)) == {"11-1011": 6.0}
    assert _values(job_zone_scores(zones)) == {"11-1011": 3.5}


def test_an_occupation_with_both_education_scales_is_refused():
    raw = _education([("11-1011.00", "RL", 6, 50.0), ("11-1011.00", "RQ", 6, 50.0)])

    with pytest.raises(ValueError, match="both"):
        education_scores(raw)


@pytest.mark.parametrize("category", [0, 13, None])
def test_education_category_outside_1_to_12_is_refused(category):
    raw = _education([("11-1011.00", "RL", category, 100.0)])

    with pytest.raises(ValueError, match="1-12"):
        education_scores(raw)


@pytest.mark.parametrize("zone", [0, 6, None])
def test_job_zone_outside_1_to_5_is_refused(zone):
    zones = pl.DataFrame(
        {"O*NET-SOC Code": ["11-1011.00"], "Job Zone": [zone]},
        schema={"O*NET-SOC Code": pl.String, "Job Zone": pl.Int64},
    )

    with pytest.raises(ValueError, match="1-5"):
        job_zone_scores(zones)


def _census(rows: list[tuple[int, str]]) -> pl.DataFrame:
    return pl.DataFrame(rows, schema=["occ2018", "soc2018"], orient="row")


def _targets(links: pl.DataFrame) -> dict[str, int]:
    return dict(zip(links["code"], links["target"]))


def test_a_group_soc_takes_its_detailed_codes():
    census = _census(
        [(50, "11-2030"), (100, "15-124X"), (800, "13-20XX"), (900, "51-4XXX")]
    )
    socs = ["11-2032", "11-2033", "11-2011", "15-1241", "13-2011", "51-4121"]

    links = soc_links(socs, census)

    assert _targets(links) == {
        "11-2032": 50,
        "11-2033": 50,
        "15-1241": 100,
        "13-2011": 800,
        "51-4121": 900,
    }
    assert links["weight"].to_list() == [1.0] * 5


def test_a_detailed_row_wins_over_a_broad_one():
    census = _census([(440, "51-4XXX"), (500, "51-4121")])

    links = soc_links(["51-4121", "51-4122"], census)

    assert _targets(links) == {"51-4121": 500, "51-4122": 440}


def test_several_soc_of_one_census_code_are_allowed():
    census = _census([(10, "11-1011"), (10, "11-1021")])

    links = soc_links(["11-1011", "11-1021"], census)

    assert _targets(links) == {"11-1011": 10, "11-1021": 10}


def test_two_census_codes_with_the_same_prefix_are_refused():
    census = _census([(50, "11-2030"), (60, "11-203X")])

    with pytest.raises(ValueError, match="11-2032"):
        soc_links(["11-2032"], census)


def test_occ1990dd_takes_the_mean_weighted_by_2018_code_employment():
    crosswalk = pl.DataFrame(
        {
            "start_year": [2020, 2020, 2020, 2020, 2011],
            "code": [10, 20, 30, 40, 10],
            "occ1990dd": [4, 4, 4, None, 7],
        }
    )
    cells = pl.DataFrame(
        {
            "variable": ["OCC", "OCC", "OCC", "OCC", "OCCLY"],
            "code": [10, 10, 20, 40, 20],
            "weight": [1.0, 2.0, 1.0, 5.0, 100.0],
        }
    )
    values = pl.DataFrame(
        {"code": [10, 20, 30, 40], "element": ["x"] * 4, "value": [8.0, 4.0, 1.0, 1.0]}
    )

    links = employment_links(crosswalk, cells)
    means = weighted_feature_mean(values, links)

    # (8 * 3 + 4 * 1) / 4; 30 has no employment, 40 no target, last year's job no part.
    assert means.to_dicts() == [{"code": 4, "element": "x", "value": 7.0}]


def test_knowledge_is_one_scale_averaged_over_the_detailed_codes():
    raw = pl.DataFrame(
        [
            ("11-1011.00", "2.C.1", "IM", 2.0),
            ("11-1011.03", "2.C.1", "IM", 4.0),
            ("11-1011.00", "2.C.1", "LV", 7.0),
            ("11-1011.00", "2.C.2", "IM", 1.0),
        ],
        schema=["O*NET-SOC Code", "Element ID", "Scale ID", "Data Value"],
        orient="row",
    )

    assert sorted(knowledge_scores(raw, "IM").rows()) == [
        ("11-1011", "2.C.1", 3.0),
        ("11-1011", "2.C.2", 1.0),
    ]
