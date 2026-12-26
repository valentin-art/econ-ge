import functools
import hashlib
import importlib
import json
import linecache
import sys
import types
from dataclasses import asdict

import polars as pl
import pytest

from src.cleaning.context import CleaningContext, SourceProfile
from src.cleaning.steps.function_step import FunctionResult, FunctionStep
from src.cleaning.steps.registry import _build_function_step


def _context() -> CleaningContext:
    return CleaningContext(source_profile=SourceProfile(kind="ipums_cps_asec"))


# Toy example only - not real aa_clean methodology. Shows the shape a
# contributor's own function would take: (df, context) -> df, no ABC
# ceremony required. A real "backward" imputation (e.g. pre-1976
# weeks-worked from 1976-78 group means) would look like this in outline,
# but with real regression/group-mean logic instead of a flat fill.
def _fill_missing_weeks_with_flat_default(
    df: pl.DataFrame, context: CleaningContext
) -> pl.DataFrame:
    return df.with_columns(pl.col("WKSWORK1").fill_null(26).alias("WKSWORK1"))


def test_wraps_a_plain_function_and_computes_n_in_n_out() -> None:
    df = pl.DataFrame({"WKSWORK1": [10, None, 40]})

    step = FunctionStep(
        "fill_missing_weeks",
        fn=_fill_missing_weeks_with_flat_default,
        required_columns=frozenset({"WKSWORK1"}),
        produced_columns=frozenset({"WKSWORK1"}),
    )
    result, report = step.apply(df, _context())

    assert result["WKSWORK1"].to_list() == [10, 26, 40]
    assert report.step_name == "fill_missing_weeks"
    assert report.n_in == 3
    assert report.n_out == 3
    assert report.dropped_reason_counts == {}


def test_reports_generic_row_count_delta_when_function_drops_rows() -> None:
    def _drop_negative(df: pl.DataFrame, context: CleaningContext) -> pl.DataFrame:
        return df.filter(pl.col("X") >= 0)

    df = pl.DataFrame({"X": [-1, 0, 1]})
    step = FunctionStep(
        "drop_negative",
        fn=_drop_negative,
        required_columns=frozenset({"X"}),
        produced_columns=frozenset(),
    )

    _, report = step.apply(df, _context())

    assert report.n_in == 3
    assert report.n_out == 2
    assert report.dropped_reason_counts == {"function_step": 1}


def test_wrapped_function_can_return_warnings_alongside_the_dataframe() -> None:
    def _fn(
        df: pl.DataFrame, context: CleaningContext
    ) -> tuple[pl.DataFrame, list[str]]:
        return df, ["fit population was empty"]

    step = FunctionStep(
        "warns",
        fn=_fn,
        required_columns=frozenset(),
        produced_columns=frozenset(),
    )
    _, report = step.apply(pl.DataFrame({"X": [1]}), _context())

    assert report.warnings == ["fit population was empty"]


def test_function_result_feeds_warnings_branches_and_fits_into_the_report() -> None:
    def _fn(df: pl.DataFrame, context: CleaningContext) -> FunctionResult:
        return FunctionResult(
            df, warnings=["w"], branches={"a": 2}, fits={"b": [1.5, 2.0]}
        )

    step = FunctionStep("r", _fn, frozenset(), frozenset())
    out, report = step.apply(pl.DataFrame({"X": [1, 2]}), _context())

    assert len(out) == 2
    assert report.warnings == ["w"]
    assert report.branches_taken == {"a": 2}
    assert report.fits == {"b": [1.5, 2.0]}
    assert json.loads(json.dumps(asdict(report)))["fits"] == {"b": [1.5, 2.0]}


def test_function_result_defaults_and_plain_returns_leave_branches_and_fits_empty() -> (
    None
):
    def _only_df(df: pl.DataFrame, context: CleaningContext) -> FunctionResult:
        return FunctionResult(df)

    def _pair(df: pl.DataFrame, context: CleaningContext):
        return df, ["w"]

    for fn in (_only_df, _pair):
        _, report = FunctionStep("r", fn, frozenset(), frozenset()).apply(
            pl.DataFrame({"X": [1]}), _context()
        )
        assert report.branches_taken == {}
        assert report.fits == {}


def test_function_result_with_a_non_dataframe_raises() -> None:
    def _bad(df: pl.DataFrame, context: CleaningContext) -> FunctionResult:
        return FunctionResult(None)  # type: ignore[arg-type]

    with pytest.raises(TypeError, match="NoneType"):
        FunctionStep("bad", _bad, frozenset(), frozenset()).apply(
            pl.DataFrame({"X": [1]}), _context()
        )


def test_warns_when_wrapped_function_adds_rows() -> None:
    def _fanout(df: pl.DataFrame, context: CleaningContext) -> pl.DataFrame:
        return pl.concat([df, df])

    step = FunctionStep(
        "fanout",
        fn=_fanout,
        required_columns=frozenset(),
        produced_columns=frozenset(),
    )
    _, report = step.apply(pl.DataFrame({"X": [1, 2]}), _context())

    assert report.n_in == 2
    assert report.n_out == 4
    assert len(report.warnings) == 1
    assert "added 2 rows" in report.warnings[0]


def test_raises_when_wrapped_function_returns_a_non_dataframe() -> None:
    def _bad(df: pl.DataFrame, context: CleaningContext) -> None:
        return None

    step = FunctionStep(
        "bad",
        fn=_bad,
        required_columns=frozenset(),
        produced_columns=frozenset(),
    )

    with pytest.raises(TypeError, match="NoneType"):
        step.apply(pl.DataFrame({"X": [1]}), _context())


def test_required_and_produced_columns_are_explicit_constructor_args() -> None:
    step = FunctionStep(
        "noop",
        fn=lambda df, context: df,
        required_columns=frozenset({"A", "B"}),
        produced_columns=frozenset({"C"}),
    )

    assert step.required_columns == frozenset({"A", "B"})
    assert step.produced_columns == frozenset({"C"})


_MODULE_TEMPLATE = """
import polars as pl

OFFSET = {offset}


def _helper():
    return OFFSET


def fn(df, context, scale=1):
    return df.with_columns(pl.col("X") * {factor} + _helper())
"""


def _load(tmp_path, monkeypatch, name: str, *, offset: int = 0, factor: int = 1):
    """Write and import a fresh module `name` from tmp_path."""
    (tmp_path / f"{name}.py").write_text(
        _MODULE_TEMPLATE.format(offset=offset, factor=factor)
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    sys.modules.pop(name, None)
    importlib.invalidate_caches()
    return importlib.import_module(name)


def _step(fn, name: str = "s") -> FunctionStep:
    return FunctionStep(
        name,
        fn=fn,
        required_columns=frozenset({"X"}),
        produced_columns=frozenset({"X"}),
    )


def test_fingerprint_names_function_params_and_file_hash(tmp_path, monkeypatch) -> None:
    mod = _load(tmp_path, monkeypatch, "fp_mod_a")
    fp = _step(functools.partial(mod.fn, scale=3)).fingerprint()

    assert fp["fn"]["function"] == "fp_mod_a.fn"
    assert fp["fn"]["params"] == {"scale": 3}
    expected = hashlib.sha256((tmp_path / "fp_mod_a.py").read_bytes()).hexdigest()
    assert fp["fn"]["source_sha256"] == expected


def test_fingerprint_changes_when_function_body_or_helper_is_edited(
    tmp_path, monkeypatch
) -> None:
    base = _step(_load(tmp_path, monkeypatch, "fp_mod_b").fn).fingerprint()
    body = _step(_load(tmp_path, monkeypatch, "fp_mod_b", factor=2).fn).fingerprint()
    helper = _step(_load(tmp_path, monkeypatch, "fp_mod_b", offset=5).fn).fingerprint()
    again = _step(_load(tmp_path, monkeypatch, "fp_mod_b").fn).fingerprint()

    assert body != base
    assert helper != base
    assert again == base


def test_fingerprint_changes_with_params(tmp_path, monkeypatch) -> None:
    mod = _load(tmp_path, monkeypatch, "fp_mod_c")
    one = _step(functools.partial(mod.fn, scale=1)).fingerprint()
    two = _step(functools.partial(mod.fn, scale=2)).fingerprint()
    assert one != two


def test_fingerprint_of_builtin_raises_value_error_naming_the_step() -> None:
    with pytest.raises(ValueError, match="my_step"):
        _step(len, name="my_step").fingerprint()


def test_fingerprint_changes_with_positional_partial_args(
    tmp_path, monkeypatch
) -> None:
    mod = _load(tmp_path, monkeypatch, "fp_mod_d")
    one = _step(functools.partial(mod.fn, 1)).fingerprint()
    two = _step(functools.partial(mod.fn, 2)).fingerprint()
    inner = functools.partial(mod.fn, 1)
    inner.tag = None  # an instance attribute stops CPython from flattening
    nested = _step(functools.partial(inner, 2)).fingerprint()
    assert one != two
    assert nested["fn"]["args"] == [1, 2]


def test_fingerprint_of_function_whose_source_file_is_missing_raises_value_error() -> (
    None
):
    src = "def fn(df, context):\n    return df\n"
    path = "/nonexistent/x.py"
    namespace: dict = {"__name__": "ghost_mod"}
    exec(compile(src, path, "exec"), namespace)
    linecache.cache[path] = (len(src), None, src.splitlines(True), path)
    try:
        with pytest.raises(ValueError, match="my_step"):
            _step(namespace["fn"], name="my_step").fingerprint()
    finally:
        linecache.cache.pop(path, None)


_PEXP = "src.cleaning.custom_functions.potential_experience"
_PARAMS = {"school_offset": 7, "earliest_work_age": 17}


def _column_step(**overrides) -> FunctionStep:
    block = {
        "name": "pexp",
        "function": _PEXP,
        "inputs": {"age": "years_old", "educ_years": "school"},
        "output": "experience",
        "params": _PARAMS,
    }
    return _build_function_step(**{**block, **overrides})


def test_inputs_and_output_bind_any_column_names() -> None:
    step = _column_step()
    df = pl.DataFrame({"years_old": [30], "school": [16.0]})

    result, report = step.apply(df, _context())

    # min(30 - 16 - 7, 30 - 17) = 7
    assert result["experience"].to_list() == [7.0]
    assert result.columns == ["years_old", "school", "experience"]
    assert step.required_columns == frozenset({"years_old", "school"})
    assert step.produced_columns == frozenset({"experience"})
    assert (report.step_name, report.n_in, report.n_out) == ("pexp", 1, 1)


@pytest.mark.parametrize(
    ("overrides", "match"),
    [
        ({"required_columns": ["years_old"]}, "remove them"),
        ({"produced_columns": ["experience"]}, "remove them"),
        ({"output": None}, "given together"),
        ({"inputs": None}, "given together"),
        (
            {"inputs": {"age": "a", "educ_years": "e", "sex": "s"}},
            "do not match",
        ),
        ({"inputs": {"age": "a"}}, "do not match"),
        ({"params": {"school_offset": 7}}, "do not match"),
        ({"params": {**_PARAMS, "age": 1}}, "do not match"),
        (
            {"inputs": None, "output": None},
            "give required_columns and produced_columns",
        ),
    ],
    ids=[
        "required_too",
        "produced_too",
        "inputs_only",
        "output_only",
        "unknown_argument",
        "missing_column",
        "missing_param",
        "argument_twice",
        "neither_form",
    ],
)
def test_bad_column_form_fails_when_built(overrides: dict, match: str) -> None:
    with pytest.raises(ValueError, match=match):
        _column_step(**overrides)


def test_column_function_returning_a_non_expression_raises(monkeypatch) -> None:
    module = types.ModuleType("src.cleaning.functions.toy")
    module.constant = lambda column: 1  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, module.__name__, module)
    step = _build_function_step(
        "bad",
        "src.cleaning.functions.toy.constant",
        inputs={"column": "X"},
        output="Y",
    )

    with pytest.raises(TypeError, match="expected a pl.Expr"):
        step.apply(pl.DataFrame({"X": [1]}), _context())


@pytest.mark.parametrize(
    "overrides",
    [
        # the same columns bound the other way round
        {"inputs": {"age": "school", "educ_years": "years_old"}},
        {"output": "other"},
        {"params": {**_PARAMS, "school_offset": 6}},
    ],
    ids=["inputs", "output", "params"],
)
def test_column_form_fingerprint_changes_with_the_yaml(overrides: dict) -> None:
    assert _column_step(**overrides).fingerprint() != _column_step().fingerprint()


def test_table_form_fingerprint_has_no_column_form_keys() -> None:
    fp = _step(_fill_missing_weeks_with_flat_default).fingerprint()

    assert set(fp) == {"type", "name", "required_columns", "produced_columns", "fn"}
