import polars as pl
import pytest

from src.cleaning.context import CleaningContext, SourceProfile
from src.cleaning.steps.allocation_flag import AllocationFlag
from src.cleaning.steps.band_filter import BandFilter
from src.cleaning.steps.band_flag import BandFlag
from src.cleaning.steps.membership_flag import MembershipFlag
from src.cleaning.steps.crosswalk_map import CrosswalkMap
from src.cleaning.steps.function_step import FunctionStep, _resolve_function_step
from src.cleaning.steps.registry import STEP_BUILDERS, _build_function_step
from src.cleaning.steps.range_check import RangeCheck
from src.cleaning.steps.topcode_adjuster import TopcodeAdjuster

CUSTOM_FN_PATH = (
    "tests.unit.cleaning.fixtures.custom_functions.fill_missing_weeks_with_default"
)
FIXTURES_PREFIX = "tests.unit.cleaning.fixtures."


def _context() -> CleaningContext:
    return CleaningContext(source_profile=SourceProfile(kind="ipums_cps_asec"))


def test_registry_contains_expected_standard_types() -> None:
    assert STEP_BUILDERS["BandFilter"] is BandFilter
    assert STEP_BUILDERS["BandFlag"] is BandFlag
    assert STEP_BUILDERS["TopcodeAdjuster"] is TopcodeAdjuster
    assert STEP_BUILDERS["MembershipFlag"] is MembershipFlag
    assert STEP_BUILDERS["AllocationFlag"] is AllocationFlag
    assert STEP_BUILDERS["FunctionStep"] is _build_function_step
    assert STEP_BUILDERS["CrosswalkMap"] is CrosswalkMap


def test_registry_builds_range_check_from_yaml_dict() -> None:
    assert STEP_BUILDERS["RangeCheck"] is RangeCheck
    step = STEP_BUILDERS["RangeCheck"](
        name="usual_hours",
        column="UHRSWORKLY",
        output_column="usual_hours",
        bands=[{"start_year": 1976, "end_year": 2025, "min_value": 1, "max_value": 99}],
        missing_values=[999],
    )

    assert step.required_columns == {"YEAR", "UHRSWORKLY"}
    assert step.produced_columns == {
        "usual_hours",
        "_prov_usual_hours_missing",
        "_prov_usual_hours_out_of_bounds",
    }


def test_registry_builds_crosswalk_map_from_yaml_dict() -> None:
    cfg = {
        "crosswalk_key": "cps_educ_educ4",
        "code_column": "EDUC",
        "output_column": "educ_group",
        "missing_values": [1, 999],
        "output_dtype": "Int8",
    }
    step = STEP_BUILDERS["CrosswalkMap"](name="education_bridge", **cfg)

    assert isinstance(step, CrosswalkMap)
    assert step.required_columns == {"YEAR", "EDUC"}
    assert step.produced_columns == {"educ_group", "_prov_education_bridge_missing"}


def test_build_function_step_resolves_dotted_path_and_runs() -> None:
    # _build_function_step (the STEP_BUILDERS-registered, YAML-facing
    # builder) is fixed to src.cleaning.custom_functions.; a fixtures-only
    # dotted path needs the shared resolver with an explicit, code-level
    # (not YAML-level) allowlist widening.
    step = _resolve_function_step(
        name="fill_missing_weeks",
        function=CUSTOM_FN_PATH,
        required_columns=["WKSWORK1"],
        produced_columns=["WKSWORK1"],
        allowed_prefixes=(FIXTURES_PREFIX,),
    )

    assert isinstance(step, FunctionStep)
    df = pl.DataFrame({"WKSWORK1": [10, None, 40]})
    result, report = step.apply(df, _context())

    assert result["WKSWORK1"].to_list() == [10, 26.0, 40]
    assert report.step_name == "fill_missing_weeks"


def test_build_function_step_applies_params_via_partial() -> None:
    step = _resolve_function_step(
        name="fill_missing_weeks",
        function=CUSTOM_FN_PATH,
        required_columns=["WKSWORK1"],
        produced_columns=["WKSWORK1"],
        params={"default": 30.0},
        allowed_prefixes=(FIXTURES_PREFIX,),
    )

    df = pl.DataFrame({"WKSWORK1": [None]})
    result, _ = step.apply(df, _context())

    assert result["WKSWORK1"].to_list() == [30.0]


def test_build_function_step_raises_on_unresolvable_path() -> None:
    with pytest.raises(ValueError, match="not_a_real_module"):
        _build_function_step(
            name="broken",
            function="not_a_real_module.not_a_real_function",
            required_columns=[],
            produced_columns=[],
        )


def test_build_function_step_raises_on_non_dotted_path() -> None:
    with pytest.raises(ValueError, match="not a valid dotted path"):
        _build_function_step(
            name="broken",
            function="not_dotted",
            required_columns=[],
            produced_columns=[],
        )
