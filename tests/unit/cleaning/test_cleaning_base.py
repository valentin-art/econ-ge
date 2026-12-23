import polars as pl
import pytest

from src.cleaning.base import NoOpStep, Pipeline, Step, StepReport
from src.cleaning.steps.band_filter import BandFilter
from src.cleaning.steps.membership_filter import MembershipFilter
from src.cleaning.context import (
    CleaningContext,
    SourceProfile,
    TopcodeConfig,
    YearBandThreshold,
)


def _context() -> CleaningContext:
    return CleaningContext(source_profile=SourceProfile(kind="ipums_cps_asec"))


class _NeedsFoo(Step):
    required_columns = frozenset({"FOO"})

    def apply(
        self, df: pl.DataFrame, context: CleaningContext
    ) -> tuple[pl.DataFrame, StepReport]:
        return df, StepReport(step_name=self.name, n_in=len(df), n_out=len(df))


class _ProducesFoo(Step):
    produced_columns = frozenset({"FOO"})

    def apply(
        self, df: pl.DataFrame, context: CleaningContext
    ) -> tuple[pl.DataFrame, StepReport]:
        return df, StepReport(step_name=self.name, n_in=len(df), n_out=len(df))


class _LiesAboutOutput(Step):
    produced_columns = frozenset({"NEVER_ACTUALLY_ADDED"})

    def apply(
        self, df: pl.DataFrame, context: CleaningContext
    ) -> tuple[pl.DataFrame, StepReport]:
        return df, StepReport(step_name=self.name, n_in=len(df), n_out=len(df))


class _WarnsStep(Step):
    def apply(
        self, df: pl.DataFrame, context: CleaningContext
    ) -> tuple[pl.DataFrame, StepReport]:
        return df, StepReport(
            step_name=self.name,
            n_in=len(df),
            n_out=len(df),
            warnings=["something looked off"],
        )


class _NeedsTopcodeKey(Step):
    def __init__(self, name: str, topcode_key: str) -> None:
        super().__init__(name)
        self.topcode_key = topcode_key

    def validate_context(self, context: CleaningContext) -> list[str]:
        if self.topcode_key in context.topcode:
            return []
        return [f"no topcode config named {self.topcode_key!r}"]

    def apply(
        self, df: pl.DataFrame, context: CleaningContext
    ) -> tuple[pl.DataFrame, StepReport]:
        return df, StepReport(step_name=self.name, n_in=len(df), n_out=len(df))


def test_pipeline_apply_runs_steps_in_order_and_builds_run_report() -> None:
    df = pl.DataFrame({"AGE": [16, 40, 90]})
    pipeline = Pipeline(
        steps=[NoOpStep("first"), NoOpStep("second")], name="test_pipeline"
    )

    result_df, run_report = pipeline.apply(df, _context())

    assert result_df.equals(df)
    assert run_report.pipeline_name == "test_pipeline"
    assert [r.step_name for r in run_report.steps] == ["first", "second"]
    assert all(r.n_in == 3 and r.n_out == 3 for r in run_report.steps)
    assert all(r.duration_seconds is not None for r in run_report.steps)


def test_pipeline_apply_accepts_a_lazyframe_and_collects_it_in_full() -> None:
    # Column pushdown belongs in what the caller passes, not in apply()
    # itself - known_input_columns is a compatibility check, not the
    # pipeline's output schema (a lazily-scanned source's other columns,
    # e.g. survey weights, must survive untouched).
    lf = pl.DataFrame({"AGE": [16, 40, 90], "ASECWT": [1.0, 2.0, 3.0]}).lazy()
    pipeline = Pipeline(
        steps=[NoOpStep("first")],
        name="test_pipeline",
        known_input_columns=frozenset({"AGE"}),
    )

    result_df, run_report = pipeline.apply(lf, _context())

    assert isinstance(result_df, pl.DataFrame)
    assert result_df.columns == ["AGE", "ASECWT"]
    assert run_report.steps[0].n_in == 3


def test_pipeline_apply_raises_when_required_column_missing() -> None:
    pipeline = Pipeline(steps=[_NeedsFoo("needs_foo")], name="test_pipeline")
    df = pl.DataFrame({"BAR": [1, 2]})

    with pytest.raises(ValueError, match="FOO"):
        pipeline.apply(df, _context())


def test_validate_compatibility_passes_for_compatible_chain() -> None:
    pipeline = Pipeline(
        steps=[_ProducesFoo("produces_foo"), _NeedsFoo("needs_foo")],
        name="test_pipeline",
    )

    assert pipeline.validate_compatibility() == []


def test_validate_compatibility_flags_a_genuine_mismatch() -> None:
    pipeline = Pipeline(
        steps=[NoOpStep("noop"), _NeedsFoo("needs_foo")], name="test_pipeline"
    )

    issues = pipeline.validate_compatibility()

    assert len(issues) == 1
    assert "FOO" in issues[0]


def test_validate_between_steps_catches_a_step_lying_about_produced_columns() -> None:
    pipeline = Pipeline(
        steps=[_LiesAboutOutput("liar")],
        name="test_pipeline",
        validate_between_steps=True,
    )
    df = pl.DataFrame({"AGE": [16]})

    with pytest.raises(ValueError, match="NEVER_ACTUALLY_ADDED"):
        pipeline.apply(df, _context())


def test_validate_context_defaults_to_no_issues() -> None:
    assert NoOpStep("noop").validate_context(_context()) == []


def test_step_warning_is_logged_but_not_fatal_by_default() -> None:
    pipeline = Pipeline(steps=[_WarnsStep("warns")], name="test_pipeline")
    df = pl.DataFrame({"X": [1]})

    _, run_report = pipeline.apply(df, _context())

    assert run_report.steps[0].warnings == ["something looked off"]


def test_fail_on_warning_turns_a_step_warning_into_an_error() -> None:
    pipeline = Pipeline(
        steps=[_WarnsStep("warns")], name="test_pipeline", fail_on_warning=True
    )
    df = pl.DataFrame({"X": [1]})

    with pytest.raises(ValueError, match="something looked off"):
        pipeline.apply(df, _context())


def test_apply_raises_when_context_is_missing_a_step_dependency() -> None:
    # apply() now runs validate_against_context() itself, not just the
    # explicit pipeline.validate_against_context(context) call.
    pipeline = Pipeline(
        steps=[_NeedsTopcodeKey("income_topcode", topcode_key="income")],
        name="test_pipeline",
    )
    df = pl.DataFrame({"X": [1]})

    with pytest.raises(ValueError, match="income_topcode"):
        pipeline.apply(df, _context())


def test_validate_against_context_passes_when_step_dependency_exists() -> None:
    pipeline = Pipeline(
        steps=[_NeedsTopcodeKey("wage_topcode", topcode_key="wage")],
        name="test_pipeline",
    )
    context = CleaningContext(
        source_profile=SourceProfile(kind="ipums_cps_asec"),
        topcode={
            "wage": TopcodeConfig(
                uncovered_years="warning",
                thresholds=[
                    YearBandThreshold(
                        start_year=2000,
                        end_year=2000,
                        threshold=1.0,
                        match_mode="gte",
                    )
                ],
            )
        },
    )

    assert pipeline.validate_against_context(context) == []


def test_validate_against_context_flags_missing_topcode_key() -> None:
    pipeline = Pipeline(
        steps=[_NeedsTopcodeKey("income_topcode", topcode_key="income")],
        name="test_pipeline",
    )

    issues = pipeline.validate_against_context(_context())

    assert len(issues) == 1
    assert "step 0 ('income_topcode')" in issues[0]
    assert "income" in issues[0]


def _band(name: str = "b", max_value: int = 90) -> BandFilter:
    return BandFilter(name, column="AGE", min_value=15, max_value=max_value)


def test_compute_hash_same_steps_same_hash_and_ignores_pipeline_settings() -> None:
    plain = Pipeline(steps=[_band()], name="a")
    other = Pipeline(
        steps=[_band()],
        name="b",
        validate_between_steps=True,
        known_input_columns=frozenset({"AGE"}),
        fail_on_warning=True,
    )
    assert plain.compute_hash() == other.compute_hash()
    assert len(plain.compute_hash()) == 64


def test_compute_hash_changes_with_kwarg_name_and_order() -> None:
    base = Pipeline(steps=[_band("b"), NoOpStep("n")], name="p").compute_hash()
    assert (
        Pipeline(steps=[_band("b", 89), NoOpStep("n")], name="p").compute_hash() != base
    )
    assert Pipeline(steps=[_band("c"), NoOpStep("n")], name="p").compute_hash() != base
    assert Pipeline(steps=[NoOpStep("n"), _band("b")], name="p").compute_hash() != base


def test_membership_filter_value_order_does_not_change_hash() -> None:
    first = MembershipFilter("m", column="X", allowed_values=[3, 1, 2])
    second = MembershipFilter("m", column="X", allowed_values=[1, 2, 3])
    assert (
        Pipeline([first], "p").compute_hash() == Pipeline([second], "p").compute_hash()
    )
    third = MembershipFilter("m", column="X", allowed_values=[1, 2, 4])
    assert (
        Pipeline([third], "p").compute_hash() != Pipeline([second], "p").compute_hash()
    )


def test_fingerprint_is_type_and_sorted_params() -> None:
    fp = _band("b").fingerprint()
    assert fp["type"] == "src.cleaning.steps.band_filter.BandFilter"
    assert fp["required_columns"] == ["AGE"]
    assert fp["min_value"] == 15


def test_fingerprint_rejects_unserialisable_attribute() -> None:
    step = NoOpStep("n")
    step.fn = lambda df: df  # type: ignore[attr-defined]
    with pytest.raises(TypeError):
        step.fingerprint()
    with pytest.raises(TypeError):
        Pipeline([step], "p").compute_hash()


def test_apply_sets_pipeline_hash_for_direct_pipeline() -> None:
    pipeline = Pipeline(steps=[_band()], name="p")
    _, report = pipeline.apply(pl.DataFrame({"AGE": [20]}), _context())
    assert report.pipeline_hash == pipeline.compute_hash()


def test_fingerprint_turns_sets_into_sorted_lists() -> None:
    step = NoOpStep("n")
    cols = frozenset({8, 1})
    assert list(cols) != sorted(cols)  # premise: iteration order is not sorted
    step.cols = cols  # type: ignore[attr-defined]
    assert step.fingerprint()["cols"] == [1, 8]


def test_apply_computes_the_hash_before_running_any_step() -> None:
    class _Counting(NoOpStep):
        calls = 0

        def apply(self, df, context):
            type(self).calls += 1
            return super().apply(df, context)

    bad = NoOpStep("bad")
    bad.fn = lambda df: df  # type: ignore[attr-defined]
    pipeline = Pipeline([_Counting("count"), bad], "p")
    with pytest.raises(TypeError):
        pipeline.apply(pl.DataFrame({"AGE": [20]}), _context())
    assert _Counting.calls == 0
