from pathlib import Path
from typing import Literal

import polars as pl
import pytest

from src.cleaning.context import (
    CleaningContext,
    SourceProfile,
    TopcodeConfig,
    YearBandThreshold,
)
from src.cleaning.steps.topcode_adjuster import TopcodeAdjuster


def _context() -> CleaningContext:
    return CleaningContext(
        source_profile=SourceProfile(kind="ipums_cps_asec"),
        topcode={
            "wage": TopcodeConfig(
                multiplier=1.5,
                uncovered_years="warning",
                thresholds=[
                    YearBandThreshold(
                        start_year=1968,
                        end_year=1981,
                        threshold=50000,
                        match_mode="exact",
                    ),
                    YearBandThreshold(
                        start_year=1996,
                        end_year=1996,
                        threshold=150000,
                        match_mode="gte",
                    ),
                ],
            )
        },
    )


def test_applies_multiplier_across_pre_and_post_1988_eras() -> None:
    df = pl.DataFrame(
        {
            "YEAR": [1970, 1970, 1996, 1996, 1996, 1960],
            "INCWAGE": [50000.0, 40000.0, 150000.0, 200000.0, 100000.0, 99999.0],
        }
    )

    result, report = TopcodeAdjuster("topcode_adjuster").apply(df, _context())

    assert result["INCWAGE"].to_list() == [
        75000.0,
        40000.0,
        225000.0,
        225000.0,  # gte hit: threshold 150000 x 1.5, not 200000 x 1.5 (D-63)
        100000.0,
        99999.0,
    ]
    assert report.n_in == 6
    assert report.n_out == 6
    # row0 (1970, 50000): in band1 (exact, threshold 50000) -> hit
    # row1 (1970, 40000): in band1 -> not hit (not == 50000)
    # row2 (1996, 150000): in band2 (gte, threshold 150000) -> hit
    # row3 (1996, 200000): in band2 -> hit, replaced by 150000 x 1.5
    # row4 (1996, 100000): in band2 -> not hit (not >= 150000)
    # row5 (1960, 99999): no band covers 1960 -> no_threshold_for_year
    assert report.branches_taken == {
        "exact_match": 1,
        "gte_match": 2,
        "in_band_not_hit": 2,
        "null_income": 0,
        "no_threshold_for_year": 1,
        "missing_code": 0,
        "outside_year_range": 0,
    }


def test_pre_1988_uses_exact_equality_not_ge() -> None:
    # aa_clean's pre-1988 style is `== threshold`, not `>= threshold` -
    # a value strictly above the threshold should NOT be multiplied.
    df = pl.DataFrame({"YEAR": [1970], "INCWAGE": [60000.0]})

    result, _ = TopcodeAdjuster("topcode_adjuster").apply(df, _context())

    assert result["INCWAGE"].to_list() == [60000.0]


def test_1988_plus_uses_ge_not_exact_equality() -> None:
    df = pl.DataFrame({"YEAR": [1996], "INCWAGE": [999999.0]})

    result, _ = TopcodeAdjuster("topcode_adjuster").apply(df, _context())

    assert result["INCWAGE"].to_list() == [225000.0]  # 150000 x 1.5


def test_only_incwage_and_year_columns_remain_besides_originals() -> None:
    df = pl.DataFrame({"YEAR": [1970], "INCWAGE": [50000.0], "OTHER": [1]})

    result, _ = TopcodeAdjuster("topcode_adjuster").apply(df, _context())

    assert set(result.columns) == {"YEAR", "INCWAGE", "OTHER"}


def test_column_defaults_to_incwage_but_is_reusable_for_another_income_column() -> None:
    step = TopcodeAdjuster("topcode_adjuster")
    assert step.required_columns == frozenset({"INCWAGE", "YEAR"})
    assert step.produced_columns == frozenset({"INCWAGE"})

    df = pl.DataFrame({"YEAR": [1970], "INCBUS": [50000.0]})
    other_step = TopcodeAdjuster("business_income_topcode", column="INCBUS")

    result, _ = other_step.apply(df, _context())

    assert other_step.required_columns == frozenset({"INCBUS", "YEAR"})
    assert result["INCBUS"].to_list() == [75000.0]


def test_topcode_key_selects_among_multiple_named_instances() -> None:
    context = CleaningContext(
        source_profile=SourceProfile(kind="ipums_cps_asec"),
        topcode={
            "wage": TopcodeConfig(
                multiplier=1.5,
                uncovered_years="warning",
                thresholds=[
                    YearBandThreshold(
                        start_year=2000,
                        end_year=2000,
                        threshold=1.0,
                        match_mode="gte",
                    )
                ],
            ),
            "income": TopcodeConfig(
                multiplier=2.0,
                uncovered_years="warning",
                thresholds=[
                    YearBandThreshold(
                        start_year=1996,
                        end_year=1996,
                        threshold=100000,
                        match_mode="gte",
                    )
                ],
            ),
        },
    )
    df = pl.DataFrame({"YEAR": [1996], "INCTOT": [150000.0]})
    step = TopcodeAdjuster("income_topcode", column="INCTOT", topcode_key="income")

    result, _ = step.apply(df, context)

    # "income": 150000 >= 100000 -> 100000 x 2.0 = 200000. "wage" has no 1996
    # band and would pass 150000 through.
    assert result["INCTOT"].to_list() == [200000.0]


def test_gte_hit_with_multiplier_one_keeps_value() -> None:
    # D-64: m = 1.0, 450000 >= 280000 -> hit, value stays 450000 (not 280000).
    context = CleaningContext(
        source_profile=SourceProfile(kind="ipums_cps_asec"),
        topcode={
            "wage": TopcodeConfig(
                multiplier=1.0,
                uncovered_years="warning",
                thresholds=[
                    YearBandThreshold(
                        start_year=2015,
                        end_year=2015,
                        threshold=280000,
                        match_mode="gte",
                    )
                ],
            )
        },
    )
    df = pl.DataFrame({"YEAR": [2015, 2015], "INCWAGE": [450000.0, 100000.0]})
    step = TopcodeAdjuster("wage_topcode", output_column="wage_adj")

    result, report = step.apply(df, context)

    assert result["wage_adj"].to_list() == [450000.0, 100000.0]
    assert result["_prov_wage_topcode_hit"].to_list() == [True, False]
    assert report.branches_taken["gte_match"] == 1


def test_gt_hit_is_strictly_above_and_takes_threshold_times_multiplier() -> None:
    # D-109 `gt`: 150000 is not above 150000; 160000 is, and becomes 150000 x 1.5.
    context = CleaningContext(
        source_profile=SourceProfile(kind="ipums_cps_asec"),
        topcode={
            "wage": TopcodeConfig(
                multiplier=1.5,
                uncovered_years="error",
                thresholds=(
                    YearBandThreshold(
                        start_year=1996,
                        end_year=1996,
                        threshold=150000,
                        match_mode="gt",
                    ),
                ),
            )
        },
    )
    df = pl.DataFrame({"YEAR": [1996, 1996], "INCWAGE": [150000, 160000]})
    step = TopcodeAdjuster("wage_topcode", output_column="wage_adj")

    result, report = step.apply(df, context)

    assert result["wage_adj"].to_list() == [150000.0, 225000.0]
    assert result["_prov_wage_topcode_hit"].to_list() == [False, True]
    assert report.branches_taken["gte_match"] == 1


def test_missing_topcode_key_raises_clear_error() -> None:
    step = TopcodeAdjuster("topcode_adjuster", topcode_key="income")
    df = pl.DataFrame({"YEAR": [1996], "INCWAGE": [200000.0]})

    with pytest.raises(ValueError, match="income.*available.*wage"):
        step.apply(df, _context())


def test_validate_context_passes_when_topcode_key_present() -> None:
    step = TopcodeAdjuster("topcode_adjuster", topcode_key="wage")

    assert step.validate_context(_context()) == []


def test_validate_context_flags_missing_topcode_key_before_apply() -> None:
    step = TopcodeAdjuster("topcode_adjuster", topcode_key="income")

    issues = step.validate_context(_context())

    assert len(issues) == 1
    assert "income" in issues[0]
    assert "wage" in issues[0]


def test_null_income_in_a_covered_band_is_reported_separately_from_a_miss() -> None:
    # A null income value in an otherwise-covered band should not be
    # indistinguishable from "in band, below threshold" - see null_income.
    df = pl.DataFrame({"YEAR": [1970], "INCWAGE": [None]})

    result, report = TopcodeAdjuster("topcode_adjuster").apply(df, _context())

    assert result["INCWAGE"].to_list() == [None]
    assert report.branches_taken["null_income"] == 1
    assert report.branches_taken["in_band_not_hit"] == 0


def test_raises_when_input_already_has_a_reserved_scratch_column() -> None:
    df = pl.DataFrame({"YEAR": [1970], "INCWAGE": [50000.0], "_topcode_hit": [True]})

    with pytest.raises(ValueError, match="_topcode_hit"):
        TopcodeAdjuster("topcode_adjuster").apply(df, _context())


def test_integer_column_is_promoted_to_float_without_a_warning() -> None:
    # The promotion is unconditional and documented, so it is a property of
    # the step, not a data condition. Warning about it would fire on every
    # single run and make Pipeline(fail_on_warning=True) permanently unusable.
    df = pl.DataFrame({"YEAR": [1970], "INCWAGE": [50000]})

    result, report = TopcodeAdjuster("topcode_adjuster").apply(df, _context())

    assert result.schema["INCWAGE"] == pl.Float64
    assert report.warnings == []


def test_output_dtype_does_not_depend_on_whether_a_row_was_topcoded() -> None:
    hit = pl.DataFrame({"YEAR": [1970], "INCWAGE": [50000]})
    miss = pl.DataFrame({"YEAR": [1970], "INCWAGE": [10]})
    step = TopcodeAdjuster("topcode_adjuster")

    hit_result, _ = step.apply(hit, _context())
    miss_result, _ = step.apply(miss, _context())

    assert hit_result.schema["INCWAGE"] == miss_result.schema["INCWAGE"] == pl.Float64


def test_uncovered_year_warns_when_configured_to_warn() -> None:
    # Under `warning` an uncovered year must still leave a trace in the report -
    # a silent pass-through is exactly the failure mode the policy exists to
    # avoid. DeflatorMergeStep already behaves this way.
    df = pl.DataFrame({"YEAR": [1970, 2015], "INCWAGE": [50000.0, 200000.0]})

    _, report = TopcodeAdjuster("topcode_adjuster").apply(df, _context())

    assert len(report.warnings) == 1
    assert "2015" in report.warnings[0]
    assert report.branches_taken["no_threshold_for_year"] == 1


def test_null_year_raises_under_the_warning_policy() -> None:
    # D-19: a null YEAR is an input fault, not a coverage gap; the raise comes
    # before the year sort, so no TypeError from sorting None.
    df = pl.DataFrame(
        {"YEAR": [1970, None, 2015], "INCWAGE": [50000.0, 60000.0, 200000.0]}
    )

    with pytest.raises(ValueError, match="1 rows have a null YEAR"):
        TopcodeAdjuster("topcode_adjuster").apply(df, _context())


def test_null_year_raises_under_the_error_policy() -> None:
    context = CleaningContext(
        source_profile=SourceProfile(kind="ipums_cps_asec"),
        topcode={
            "wage": TopcodeConfig(
                multiplier=1.5,
                uncovered_years="error",
                thresholds=[
                    YearBandThreshold(
                        start_year=1996,
                        end_year=1996,
                        threshold=150000,
                        match_mode="gte",
                    )
                ],
            )
        },
    )
    df = pl.DataFrame({"YEAR": [None, 2015], "INCWAGE": [200000.0, 200000.0]})

    with pytest.raises(ValueError, match="1 rows have a null YEAR"):
        TopcodeAdjuster("topcode_adjuster").apply(df, context)


def test_uncovered_year_raises_when_configured_to_error() -> None:
    context = CleaningContext(
        source_profile=SourceProfile(kind="ipums_cps_asec"),
        topcode={
            "wage": TopcodeConfig(
                multiplier=1.5,
                uncovered_years="error",
                thresholds=[
                    YearBandThreshold(
                        start_year=1996,
                        end_year=1996,
                        threshold=150000,
                        match_mode="gte",
                    )
                ],
            )
        },
    )
    df = pl.DataFrame({"YEAR": [2015], "INCWAGE": [200000.0]})

    with pytest.raises(ValueError, match=r"no threshold band.*\[2015\]"):
        TopcodeAdjuster("topcode_adjuster").apply(df, context)


def _production_context() -> CleaningContext:
    return CleaningContext.from_config(
        config_dir=Path(__file__).parents[4] / "config" / "cleaning" / "cps",
        source="ipums_cps_asec",
    )


def test_output_column_keeps_source_and_flags_per_wage_yaml_bands() -> None:
    # wage.yaml: 1985-87 exact 99999 x1.5 (D-59); year_range 1962-1987 as in
    # pipeline.yaml. 1987: 99999 -> 149998.5 hit; 99998 not equal -> unchanged.
    # Null income -> null flag. 1988 is outside the range: null value, null flag.
    df = pl.DataFrame(
        {
            "YEAR": [1987, 1987, 1987, 1988],
            "INCWAGE": [99999.0, 99998.0, None, 100000.0],
        }
    )
    step = TopcodeAdjuster(
        "wage_topcode",
        output_column="wage_annual_nom",
        year_range={"start_year": 1962, "end_year": 1987},
        missing_values=[99999998, 99999999],
    )

    result, report = step.apply(df, _production_context())

    assert result["INCWAGE"].to_list() == df["INCWAGE"].to_list()
    assert result["wage_annual_nom"].to_list() == [149998.5, 99998.0, None, None]
    assert result["wage_annual_nom"].dtype == pl.Float64
    assert result["_prov_wage_topcode_hit"].to_list() == [True, False, None, None]
    assert result["_prov_wage_topcode_hit"].dtype == pl.Boolean
    assert result["_prov_wage_topcode_missing"].to_list() == [False] * 4
    assert step.produced_columns == {
        "wage_annual_nom",
        "_prov_wage_topcode_hit",
        "_prov_wage_topcode_missing",
    }
    assert report.warnings == []
    assert report.branches_taken["outside_year_range"] == 1
    assert "_topcode_hit" not in result.columns


def _step_ctx(
    thresholds: list[YearBandThreshold], multiplier: float = 1.5
) -> CleaningContext:
    return CleaningContext(
        source_profile=SourceProfile(kind="ipums_cps_asec"),
        topcode={
            "wage": TopcodeConfig(
                multiplier=multiplier,
                uncovered_years="error",
                thresholds=thresholds,
            )
        },
    )


@pytest.mark.parametrize("mode", ["exact", "gte"])
def test_missing_code_gives_null_value_null_hit_and_missing_flag(
    mode: Literal["exact", "gte"],
) -> None:
    # D-59: 99999999 would pass `gte` (>= 50000) and 99999999 == threshold under
    # exact; either way it is a missing code, not a topcode hit.
    threshold = 50000 if mode == "gte" else 99999999
    ctx = _step_ctx(
        [
            YearBandThreshold(
                start_year=1970, end_year=1970, threshold=threshold, match_mode=mode
            )
        ]
    )
    df = pl.DataFrame(
        {"YEAR": [1970, 1970, 1970], "INCWAGE": [99999999.0, 99999998.0, 60000.0]}
    )
    step = TopcodeAdjuster(
        "wage_topcode",
        output_column="wage_annual_nom",
        missing_values=[99999998, 99999999],
    )

    result, report = step.apply(df, ctx)

    expected = [None, None, 75000.0] if mode == "gte" else [None, None, 60000.0]
    assert result["wage_annual_nom"].to_list() == expected
    assert result["_prov_wage_topcode_hit"].to_list()[:2] == [None, None]
    assert result["_prov_wage_topcode_missing"].to_list() == [True, True, False]
    assert report.branches_taken["missing_code"] == 2
    assert report.branches_taken["gte_match"] == (1 if mode == "gte" else 0)
    assert report.branches_taken["exact_match"] == 0


def test_without_missing_values_no_missing_column() -> None:
    df = pl.DataFrame({"YEAR": [1970], "INCWAGE": [50000.0]})
    step = TopcodeAdjuster("wage_topcode", output_column="wage_annual_nom")

    result, _ = step.apply(df, _context())

    assert "_prov_wage_topcode_missing" not in result.columns
    assert step.produced_columns == {"wage_annual_nom", "_prov_wage_topcode_hit"}


def test_year_range_edge_1987_in_1988_out_without_uncovered_warning() -> None:
    # Bands cover 1987 only (uncovered_years=error): 1988 must not raise.
    ctx = _step_ctx(
        [
            YearBandThreshold(
                start_year=1985, end_year=1987, threshold=99999, match_mode="exact"
            )
        ]
    )
    df = pl.DataFrame({"YEAR": [1987, 1988], "INCWAGE": [99999.0, 99999.0]})
    step = TopcodeAdjuster(
        "wage_topcode",
        output_column="wage_annual_nom",
        year_range={"start_year": 1962, "end_year": 1987},
    )

    result, report = step.apply(df, ctx)

    assert result["wage_annual_nom"].to_list() == [149998.5, None]
    assert result["_prov_wage_topcode_hit"].to_list() == [True, None]
    assert report.branches_taken["outside_year_range"] == 1
    assert report.branches_taken["no_threshold_for_year"] == 0


def test_band_multiplier_one_hits_but_keeps_value() -> None:
    ctx = _step_ctx(
        [
            YearBandThreshold(
                start_year=1970,
                end_year=1970,
                threshold=50000,
                match_mode="exact",
                multiplier=1.0,
            ),
            YearBandThreshold(
                start_year=1971, end_year=1971, threshold=50000, match_mode="exact"
            ),
        ]
    )
    df = pl.DataFrame({"YEAR": [1970, 1971], "INCWAGE": [50000.0, 50000.0]})
    step = TopcodeAdjuster("wage_topcode", output_column="wage_annual_nom")

    result, _ = step.apply(df, ctx)

    # 1970: own multiplier 1.0 -> 50000; 1971: default 1.5 -> 75000.
    assert result["wage_annual_nom"].to_list() == [50000.0, 75000.0]
    assert result["_prov_wage_topcode_hit"].to_list() == [True, True]


def test_per_year_threshold_and_multiplier_entry_folds_into_band() -> None:
    cfg = TopcodeConfig.model_validate(
        {
            "multiplier": 1.5,
            "uncovered_years": "warning",
            "per_year": {1990: 99999, 1991: {"threshold": 90000, "multiplier": 1.0}},
        }
    )

    by_year = {t.start_year: (t.threshold, t.multiplier) for t in cfg.thresholds}
    assert by_year == {1990: (99999, None), 1991: (90000, 1.0)}
    assert all(t.match_mode == "gte" for t in cfg.thresholds)


@pytest.mark.parametrize(
    "entry",
    [{"multiplier": 1.0}, {"threshold": 1, "start_year": 5}, {"threshold": "x"}],
)
def test_malformed_per_year_entry_is_rejected(entry: dict) -> None:
    with pytest.raises(ValueError):
        TopcodeConfig.model_validate(
            {"uncovered_years": "warning", "per_year": {1990: entry}}
        )


def test_without_output_column_adjusts_in_place_and_adds_no_flag() -> None:
    df = pl.DataFrame({"YEAR": [1970], "INCWAGE": [50000.0]})

    result, _ = TopcodeAdjuster("wage_topcode").apply(df, _context())

    assert result.columns == ["YEAR", "INCWAGE"]
    assert result["INCWAGE"].to_list() == [75000.0]
