"""The occupation steps of the production pipeline.yaml (D-112, D-116, D-118)."""

from pathlib import Path

import polars as pl
import pytest

from src.cleaning.base import Pipeline
from src.cleaning.context import CleaningContext, SourceProfile
from src.cleaning.steps.registry import STEP_BUILDERS

ROOT = Path(__file__).parents[3] / "config" / "cleaning"
BUILT = [
    ROOT / "crosswalks" / name for name in ("cps_occ1990dd.csv", "occ1990dd_group.csv")
]
STEPS = (
    "occ1990dd",
    "occ1990dd_ly",
    "occ_ambiguous",
    "occ_ambiguous_ly",
    "occ_class",
)

TABLE = pl.DataFrame(
    [
        (1968, 1970, 0, 23, False),
        (1968, 1970, 7, 4, True),
        (1968, 1970, 999, None, None),
        (1971, 1982, 0, None, None),
        (1971, 1982, 999, None, None),
        (1983, 1991, 905, None, None),
    ],
    schema=["start_year", "end_year", "code", "occ1990dd", "ambiguous_routes"],
    orient="row",
)


def _run(research: str, years: list[int], codes: list[int], last: list[int]):
    pipeline = Pipeline.from_config(ROOT / research / "pipeline.yaml", STEP_BUILDERS)
    context = CleaningContext(
        source_profile=SourceProfile(kind="ipums_cps_asec"),
        crosswalks={"cps_occ1990dd": TABLE},
    )
    df = pl.DataFrame({"YEAR": years, "OCC": codes, "OCCLY": last})
    steps = [step for step in pipeline.steps if step.name in STEPS]
    assert [step.name for step in steps] == list(STEPS)
    reports = []
    for step in steps:
        df, report = step.apply(df, context)
        reports.append(report)
    return df, reports


@pytest.mark.parametrize("research", ["cps", "inequality"])
def test_codes_niu_and_military(research: str) -> None:
    # 0 is an occupation in 1968-70 and NIU from 1976; 999 is NIU through 1975;
    # 905 is military. OCCLY takes the codes in reverse order.
    years = [1969, 1977, 1973, 1969, 1985, 1965]
    codes = [0, 0, 999, 999, 905, 0]
    out, reports = _run(research, years, codes, codes)

    for suffix in ("", "_ly"):
        assert out[f"occ1990dd{suffix}"].to_list() == [23] + [None] * 5
        assert out[f"occ1990dd{suffix}"].dtype == pl.Int16
        assert out[f"_prov_occ1990dd{suffix}_missing"].to_list() == [
            False,
            True,
            True,
            True,
            True,
            None,
        ]
        assert out[f"occ_ambiguous{suffix}"].to_list() == [False] + [None] * 5
        assert out[f"occ_ambiguous{suffix}"].dtype == pl.Boolean
        assert out[f"_prov_occ_ambiguous{suffix}_missing"].to_list() == [
            False,
            True,
            True,
            True,
            True,
            None,
        ]
    assert [report.warnings for report in reports] == [[]] * len(STEPS)


def test_last_years_columns_come_from_occly() -> None:
    out, _ = _run("cps", [1969], [0], [7])

    assert out.select("occ1990dd", "occ1990dd_ly").row(0) == (23, 4)
    assert out.select("occ_ambiguous", "occ_ambiguous_ly").row(0) == (False, True)


def test_unknown_code_is_null_flagged_and_warned() -> None:
    out, reports = _run("cps", [1969], [55], [55])

    assert out["occ1990dd"].to_list() == [None]
    assert out["_prov_occ1990dd_missing"].to_list() == [True]
    assert "(1969, 55)" in reports[0].warnings[0]


def test_occ_class_switches_at_each_change_of_codes() -> None:
    expected = {
        1961: None,
        1962: "cps_coarse",
        1967: "cps_coarse",
        1968: "census1960",
        1970: "census1960",
        1971: "census1970",
        1982: "census1970",
        1983: "census1980",
        1991: "census1980",
        1992: "census1990",
        2002: "census1990",
        2003: "census2000",
        2010: "census2000",
        2011: "census2010",
        2019: "census2010",
        2020: "census2018",
        2025: "census2018",
        2026: None,
    }
    zeros = [0] * len(expected)

    out, _ = _run("cps", list(expected), zeros, zeros)

    assert out["occ_class"].to_list() == list(expected.values())


@pytest.mark.skipif(
    not all(path.exists() for path in BUILT),
    reason="the built occupation tables are not in git (D-121)",
)
def test_built_tables_give_one_target_per_code_and_a_group_to_every_target() -> None:
    codes, groups = (pl.read_csv(path, infer_schema_length=None) for path in BUILT)

    assert not codes.select("start_year", "end_year", "code").is_duplicated().any()
    targets = set(codes["occ1990dd"].drop_nulls())
    assert targets - set(groups["occ1990dd"]) == set()
