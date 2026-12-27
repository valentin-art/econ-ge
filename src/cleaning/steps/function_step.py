"""FunctionStep: wraps a plain Python function as a Step."""

import functools
import hashlib
import importlib
import inspect
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import polars as pl

from src.cleaning.base import Step, StepReport, _canonical
from src.cleaning.context import CleaningContext

_ALLOWED_FUNCTION_PREFIXES = (
    "src.cleaning.custom_functions.",
    "src.cleaning.functions.",
)


# A wrapped function returns a bare DataFrame, (df, warnings) to surface a
# silent-failure risk through StepReport.warnings, or a FunctionResult.
@dataclass(frozen=True)
class FunctionResult:
    """Full return shape: `branches` go to `StepReport.branches_taken`,
    `fits` (JSON-serializable) to `StepReport.fits`.
    """

    df: pl.DataFrame
    warnings: Sequence[str] = ()
    branches: Mapping[str, int] = field(default_factory=dict)
    fits: Mapping[str, object] = field(default_factory=dict)


FunctionStepResult = pl.DataFrame | tuple[pl.DataFrame, Sequence[str]] | FunctionResult


class FunctionStep(Step):
    """Wraps a plain `(df, context)` function returning a DataFrame, `(df, warnings)`
    or a `FunctionResult` as a `Step`; dropped rows come from the row-count delta.
    """

    def __init__(
        self,
        name: str,
        fn: Callable[..., FunctionStepResult | pl.Expr],
        required_columns: frozenset[str],
        produced_columns: frozenset[str],
    ) -> None:
        super().__init__(name)
        self.fn = fn
        self.required_columns = required_columns
        self.produced_columns = produced_columns

    @property
    def donor_key(self) -> str | None:
        """The `donor_key` param bound to `fn`; a step with one reads donors (D-97)."""
        if isinstance(self.fn, functools.partial):
            return self.fn.keywords.get("donor_key")
        return None

    @property
    def swap_key(self) -> str | None:
        """The `swap_key` param bound to `fn`; a step with one reads swap values (D-107)."""
        if isinstance(self.fn, functools.partial):
            return self.fn.keywords.get("swap_key")
        return None

    def fingerprint(self) -> dict:
        """`fn` is replaced by its dotted name, bound params and the sha256
        of its module's source file, so editing the module changes the hash
        (D-18). Code imported from other modules is outside it.

        Raises:
            ValueError: if the source file cannot be found.
        """
        fn: Callable = self.fn
        params: dict[str, object] = {}
        args: tuple = ()
        while isinstance(fn, functools.partial):
            params = {**fn.keywords, **params}
            args = fn.args + args
            fn = fn.func
        fn = inspect.unwrap(fn)
        try:
            source_file = inspect.getsourcefile(fn)
            if source_file is None:
                raise TypeError("no source file")
            source_bytes = Path(source_file).read_bytes()
        except (OSError, TypeError) as exc:
            raise ValueError(
                f"FunctionStep {self.name!r}: no source file for {fn!r}, "
                "cannot fingerprint it"
            ) from exc
        cls = type(self)
        fp = {
            "type": f"{cls.__module__}.{cls.__qualname__}",
            **{k: _canonical(v) for k, v in vars(self).items() if k != "fn"},
        }
        fp["fn"] = {
            "function": f"{fn.__module__}.{fn.__qualname__}",
            "args": _canonical(args),
            "params": _canonical(params),
            "source_sha256": hashlib.sha256(source_bytes).hexdigest(),
        }
        return fp

    def apply(
        self, df: pl.DataFrame, context: CleaningContext
    ) -> tuple[pl.DataFrame, StepReport]:
        n_in = len(df)
        returned = self.fn(df, context)
        result: object  # a pl.Expr is possible only in the column form
        if isinstance(returned, FunctionResult):
            result, fn_warnings = returned.df, returned.warnings
            branches, fits = dict(returned.branches), dict(returned.fits)
        else:
            result, fn_warnings = (
                returned if isinstance(returned, tuple) else (returned, [])
            )
            branches, fits = {}, {}
        if not isinstance(result, pl.DataFrame):
            raise TypeError(
                f"FunctionStep {self.name!r}: {self.fn} returned "
                f"{type(result).__name__}, expected a pl.DataFrame (or "
                "(pl.DataFrame, warnings))"
            )
        n_out = len(result)

        dropped_reason_counts = {"function_step": n_in - n_out} if n_out < n_in else {}
        warnings = list(fn_warnings)
        if n_out > n_in:
            warnings.append(
                f"{self.name} added {n_out - n_in} rows (n_in={n_in}, n_out={n_out}); "
                "check for join fan-out"
            )

        return result, StepReport(
            step_name=self.name,
            n_in=n_in,
            n_out=n_out,
            dropped_reason_counts=dropped_reason_counts,
            branches_taken=branches,
            warnings=warnings,
            fits=fits,
        )


class ColumnFunctionStep(FunctionStep):
    """Writes `fn(**{argument: pl.col(column)})`, a `pl.Expr`, to `output` (D-95).
    A subclass, so that the fingerprint of the table form keeps its keys.
    """

    def __init__(
        self,
        name: str,
        fn: Callable[..., pl.Expr],
        inputs: Mapping[str, str],
        output: str,
    ) -> None:
        super().__init__(name, fn, frozenset(inputs.values()), frozenset({output}))
        self.inputs = dict(inputs)
        self.output = output

    def apply(
        self, df: pl.DataFrame, context: CleaningContext
    ) -> tuple[pl.DataFrame, StepReport]:
        expr = self.fn(**{arg: pl.col(column) for arg, column in self.inputs.items()})
        if not isinstance(expr, pl.Expr):
            raise TypeError(
                f"FunctionStep {self.name!r}: {self.fn} returned "
                f"{type(expr).__name__}, expected a pl.Expr"
            )
        result = df.with_columns(expr.alias(self.output))
        return result, StepReport(step_name=self.name, n_in=len(df), n_out=len(result))


def _import_function(
    name: str, function: str, allowed_prefixes: tuple[str, ...]
) -> Callable:
    module_path, _, attr_name = function.rpartition(".")
    if not module_path:
        raise ValueError(
            f"FunctionStep {name!r}: {function!r} is not a valid dotted path "
            "(expected 'module.submodule.function_name')"
        )
    if not function.startswith(allowed_prefixes):
        raise ValueError(
            f"FunctionStep {name!r}: function={function!r} must live under "
            f"one of {allowed_prefixes}; arbitrary dotted paths are not "
            "resolvable from YAML"
        )
    try:
        module = importlib.import_module(module_path)
        fn = getattr(module, attr_name)
    except (ImportError, AttributeError) as exc:
        raise ValueError(
            f"FunctionStep {name!r}: could not resolve {function!r}: {exc}"
        ) from exc

    if not callable(fn):
        raise TypeError(
            f"FunctionStep {name!r}: {function!r} resolved to {type(fn).__name__}, which is not callable"
        )
    return fn


def _column_function_step(
    name: str,
    fn: Callable,
    inputs: Mapping[str, str] | None,
    output: str | None,
    params: Mapping[str, object],
) -> ColumnFunctionStep:
    """The `inputs`/`output` form; arguments are checked against `fn` here."""
    if inputs is None or output is None:
        raise ValueError(f"FunctionStep {name!r}: inputs and output are given together")
    signature = inspect.signature(fn)
    try:
        signature.bind(**inputs, **params)
    except TypeError as exc:
        raise ValueError(
            f"FunctionStep {name!r}: inputs {sorted(inputs)} and params "
            f"{sorted(params)} do not match {fn.__name__}{signature}: {exc}"
        ) from exc
    if params:
        fn = functools.partial(fn, **params)
    return ColumnFunctionStep(name=name, fn=fn, inputs=inputs, output=output)


def _resolve_function_step(
    name: str,
    function: str,
    required_columns: list[str] | None = None,
    produced_columns: list[str] | None = None,
    params: Mapping[str, object] | None = None,
    inputs: Mapping[str, str] | None = None,
    output: str | None = None,
    *,
    allowed_prefixes: tuple[str, ...],
) -> FunctionStep:
    """Shared implementation behind `_build_function_step` (the
    STEP_BUILDERS-registered, YAML-facing builder, fixed to
    `_ALLOWED_FUNCTION_PREFIXES`) and tests, which bind a wider allowlist via
    `functools.partial` to exercise dotted-path resolution against a
    fixtures module without weakening what a pipeline YAML can reach.
    """
    fn = _import_function(name, function, allowed_prefixes)
    if inputs is not None or output is not None:
        if required_columns is not None or produced_columns is not None:
            raise ValueError(
                f"FunctionStep {name!r}: required_columns and produced_columns "
                "follow from inputs and output; remove them"
            )
        return _column_function_step(name, fn, inputs, output, params or {})

    signature = inspect.signature(fn)
    if required_columns is None or produced_columns is None:
        raise ValueError(
            f"FunctionStep {name!r}: give required_columns and produced_columns, "
            "or inputs and output"
        )
    if params:
        try:
            signature.bind_partial(**params)
        except TypeError as exc:
            raise ValueError(
                f"FunctionStep {name!r}: params {sorted(params)} do not match "
                f"{function}{signature}: {exc}"
            ) from exc
        fn = functools.partial(fn, **params)
    remaining = [
        p
        for p in inspect.signature(fn).parameters.values()
        if p.default is p.empty
        and p.kind in (p.POSITIONAL_ONLY, p.POSITIONAL_OR_KEYWORD)
    ]
    if len(remaining) != 2:
        raise ValueError(
            f"FunctionStep {name!r}: {function} must accept (df, context) after "
            f"params are bound; got {signature}"
        )

    return FunctionStep(
        name=name,
        fn=fn,
        required_columns=frozenset(required_columns),
        produced_columns=frozenset(produced_columns),
    )


def _build_function_step(
    name: str,
    function: str,
    required_columns: list[str] | None = None,
    produced_columns: list[str] | None = None,
    params: Mapping[str, object] | None = None,
    inputs: Mapping[str, str] | None = None,
    output: str | None = None,
) -> FunctionStep:
    """Registered under `STEP_BUILDERS["FunctionStep"]`. Unlike every other
    constructor kwarg here, the allowlist is intentionally not a parameter
    of this function: `Pipeline.from_config` calls builders as
    `builder(**block)` with `block` taken straight from YAML, so if
    `allowed_prefixes` were settable here a pipeline config could widen its
    own import sandbox. A YAML block that includes an `allowed_prefixes`
    key fails loudly with a `TypeError` (wrapped as a `ValueError` by
    `Pipeline.from_config`) rather than silently taking effect.
    """
    return _resolve_function_step(
        name=name,
        function=function,
        required_columns=required_columns,
        produced_columns=produced_columns,
        params=params,
        inputs=inputs,
        output=output,
        allowed_prefixes=_ALLOWED_FUNCTION_PREFIXES,
    )
