import polars as pl
import pytest

from src.cleaning.base import Pipeline
from src.cleaning.context import CleaningContext, SourceProfile
from src.cleaning.steps.range_check import RangeCheck
from src.cleaning.steps.registry import STEP_BUILDERS

BAND = {"start_year": 1976, "end_year": 2025, "min_value": 1, "max_value": 99}


def _ctx() -> CleaningContext:
    return CleaningContext(source_profile=SourceProfile(kind="ipums_cps_asec"))


def _hours(**kwargs) -> RangeCheck:
    args = {
        "name": "usual_hours",
        "column": "UHRSWORKLY",
        "output_column": "usual_hours",
        "bands": [BAND],
        "missing_values": [999],
    }
    return RangeCheck(**{**args, **kwargs})


def test_hours_in_band_missing_and_out_of_bounds() -> None:
    df = pl.DataFrame({"YEAR": [1976] * 5, "UHRSWORKLY": [999, 0, 35, 99, None]})
    out, report = _hours().apply(df, _ctx())

    assert out["usual_hours"].to_list() == [None, None, 35.0, 99.0, None]
    assert out["usual_hours"].dtype == pl.Float64
    assert out["_prov_usual_hours_missing"].to_list() == [
        True,
        False,
        False,
        False,
        True,
    ]
    assert out["_prov_usual_hours_out_of_bounds"].to_list() == [
        False,
        True,
        False,
        False,
        False,
    ]
    assert out["UHRSWORKLY"].to_list() == [999, 0, 35, 99, None]
    assert report.branches_taken == {
        "in_range": 2,
        "missing": 2,
        "out_of_bounds": 1,
        "uncovered": 0,
    }
    assert report.n_in == report.n_out == 5
    assert len(report.warnings) == 1 and "(1976, 0)" in report.warnings[0]


def test_year_in_no_band_is_null_with_warning() -> None:
    df = pl.DataFrame({"YEAR": [1975, 1976], "UHRSWORKLY": [40, 40]})
    out, report = _hours().apply(df, _ctx())

    assert out["usual_hours"].to_list() == [None, 40.0]
    assert out["_prov_usual_hours_missing"].to_list() == [None, False]
    assert out["_prov_usual_hours_out_of_bounds"].to_list() == [None, False]
    assert report.branches_taken["uncovered"] == 1
    assert report.branches_taken["in_range"] == 1
    assert any("1975" in w for w in report.warnings)


def test_uncovered_year_raises_under_error() -> None:
    df = pl.DataFrame({"YEAR": [1975], "UHRSWORKLY": [40]})
    with pytest.raises(ValueError, match="1975"):
        _hours(uncovered_years="error").apply(df, _ctx())


def test_null_year_raises() -> None:
    df = pl.DataFrame({"YEAR": [None, 1976], "UHRSWORKLY": [40, 40]})
    with pytest.raises(ValueError, match="null YEAR"):
        _hours().apply(df, _ctx())


def test_weeks_zero_is_a_value_and_53_is_out_of_bounds() -> None:
    step = RangeCheck(
        name="weeks_worked",
        column="WKSWORK1",
        output_column="weeks_worked",
        bands=[{"start_year": 1976, "end_year": 2025, "min_value": 0, "max_value": 52}],
    )
    df = pl.DataFrame({"YEAR": [2000] * 3, "WKSWORK1": [0, 53, None]})
    out, _ = step.apply(df, _ctx())

    assert out["weeks_worked"].to_list() == [0.0, None, None]
    assert out["_prov_weeks_worked_missing"].to_list() == [False, False, True]
    assert out["_prov_weeks_worked_out_of_bounds"].to_list() == [False, True, False]


def test_band_years_and_values_are_inclusive() -> None:
    df = pl.DataFrame({"YEAR": [1976, 2025, 2026], "UHRSWORKLY": [1, 99, 50]})
    out, _ = _hours().apply(df, _ctx())

    assert out["usual_hours"].to_list() == [1.0, 99.0, None]


def test_each_year_uses_its_own_band() -> None:
    bands = [
        {"start_year": 1976, "end_year": 1989, "min_value": 1, "max_value": 50},
        {"start_year": 1990, "end_year": 2025, "min_value": 1, "max_value": 99},
    ]
    df = pl.DataFrame({"YEAR": [1980, 1990], "UHRSWORKLY": [60, 60]})
    out, _ = _hours(bands=bands).apply(df, _ctx())

    assert out["usual_hours"].to_list() == [None, 60.0]
    assert out["_prov_usual_hours_out_of_bounds"].to_list() == [True, False]


@pytest.mark.parametrize(
    "bands, text",
    [
        ([{**BAND, "start_year": 2000, "end_year": 1990}], "start_year > end_year"),
        ([BAND, {**BAND, "start_year": 2025, "end_year": 2030}], "overlapping"),
        ([{**BAND, "min_value": 99, "max_value": 1}], "min_value > max_value"),
    ],
)
def test_validate_context_rejects_bad_bands(bands: list[dict], text: str) -> None:
    issues = _hours(bands=bands).validate_context(_ctx())
    assert any(text in i for i in issues)


def test_validate_context_rejects_bad_uncovered_years_policy() -> None:
    issues = _hours(uncovered_years="ignore").validate_context(_ctx())
    assert any("uncovered_years must be" in i for i in issues)


def test_validate_context_rejects_non_polars_output_dtype() -> None:
    issues = _hours(output_dtype="Banana").validate_context(_ctx())
    assert any("not a Polars dtype" in i for i in issues)


@pytest.mark.parametrize(
    "band",
    [
        {"start_year": 1976, "end_year": 2025, "min_value": 1},
        {"start_year": 1976, "end_year": 2025, "min_value": 1, "max_valu": 99},
    ],
)
def test_validate_context_rejects_wrong_band_keys(band: dict) -> None:
    issues = _hours(bands=[band]).validate_context(_ctx())
    assert any("exactly the keys" in i for i in issues)


def test_validate_context_accepts_adjacent_bands() -> None:
    bands = [
        {**BAND, "end_year": 1989},
        {**BAND, "start_year": 1990},
    ]
    assert _hours(bands=bands).validate_context(_ctx()) == []


def test_another_band_changes_pipeline_hash() -> None:
    def pipeline(max_value: int) -> Pipeline:
        step = _hours(bands=[{**BAND, "max_value": max_value}])
        return Pipeline(name="p", steps=[step])

    assert pipeline(99).compute_hash() != pipeline(98).compute_hash()
    assert pipeline(99).compute_hash() == pipeline(99).compute_hash()


def test_real_pipeline_yaml_builds_hours_and_weeks_steps() -> None:
    from pathlib import Path

    path = Path(__file__).resolve().parents[4] / "config/cleaning/cps/pipeline.yaml"
    pipeline = Pipeline.from_config(path, STEP_BUILDERS)
    steps = {s.name: s for s in pipeline.steps}

    assert isinstance(steps["usual_hours"], RangeCheck)
    assert steps["usual_hours"].bands == [BAND]
    assert steps["usual_hours"].missing_values == [999]
    assert steps["weeks_worked"].bands[0]["max_value"] == 52
    assert steps["hours_topcode"].ceiling == 98
    assert steps["hours_topcode"].column == "usual_hours"
