"""RangeCheck: a Step that nulls values outside a year's valid range (D-48).

Classes:
    RangeCheck
"""

from collections.abc import Collection, Sequence

import polars as pl

from src.cleaning.base import Step, StepReport
from src.cleaning.context import CleaningContext

_BAND_KEYS = {"start_year", "end_year", "min_value", "max_value"}


class RangeCheck(Step):
    """Writes `output_column` and Booleans `_prov_{name}_missing`,
    `_prov_{name}_out_of_bounds`; drops no rows, keeps `column` (D-20, D-33).

    `bands` are dicts `{start_year, end_year, min_value, max_value}`, inclusive
    against survey `YEAR`. The output is the value when it lies in its year's
    band, else null. `missing` is True for a null or a `missing_values` code;
    `out_of_bounds` is True for any other value outside the band; both are False
    in range. A year in no band gives a null output and null flags, with a
    warning, or a ValueError under `uncovered_years="error"`. A null `YEAR`
    raises ValueError (D-19).
    """

    def __init__(
        self,
        name: str,
        column: str,
        output_column: str,
        bands: Sequence[dict],
        missing_values: Collection[float] = (),
        uncovered_years: str = "warning",
        output_dtype: str = "Float64",
    ) -> None:
        super().__init__(name)
        self.column = column
        self.output_column = output_column
        self.bands = [dict(b) for b in bands]
        self.missing_values = list(missing_values)
        self.uncovered_years = uncovered_years
        self.output_dtype = output_dtype
        self.required_columns = frozenset({"YEAR", column})
        self.produced_columns = frozenset(
            {
                output_column,
                f"_prov_{name}_missing",
                f"_prov_{name}_out_of_bounds",
            }
        )

    def validate_context(self, context: CleaningContext) -> list[str]:
        issues = []
        if self.uncovered_years not in ("warning", "error"):
            issues.append(
                f"uncovered_years must be 'warning' or 'error', "
                f"got {self.uncovered_years!r}"
            )
        if not isinstance(
            getattr(pl, self.output_dtype, None), pl.datatypes.classes.DataTypeClass
        ):
            issues.append(f"output_dtype {self.output_dtype!r} is not a Polars dtype")
        bad_keys = [b for b in self.bands if set(b) != _BAND_KEYS]
        if bad_keys:
            return [*issues, f"bands need exactly the keys {sorted(_BAND_KEYS)}"]
        if any(b["start_year"] > b["end_year"] for b in self.bands):
            issues.append("a band has start_year > end_year")
        if any(b["min_value"] > b["max_value"] for b in self.bands):
            issues.append("a band has min_value > max_value")
        ranges = sorted((b["start_year"], b["end_year"]) for b in self.bands)
        if any(b[0] <= a[1] for a, b in zip(ranges, ranges[1:])):
            issues.append("bands have overlapping year ranges")
        return issues

    def apply(
        self, df: pl.DataFrame, context: CleaningContext
    ) -> tuple[pl.DataFrame, StepReport]:
        n_in = len(df)
        n_null_year = df.select(pl.col("YEAR").is_null().sum()).item()
        if n_null_year:
            raise ValueError(
                f"RangeCheck {self.name!r}: {n_null_year} rows have a null "
                "YEAR; YEAR must be non-null"
            )
        year = pl.col("YEAR")
        src = pl.col(self.column)
        in_band = pl.lit(False)
        lo = pl.lit(None, dtype=pl.Float64)
        hi = pl.lit(None, dtype=pl.Float64)
        for b in self.bands:
            hit = year.is_between(b["start_year"], b["end_year"])
            in_band = in_band | hit
            lo = pl.when(hit).then(pl.lit(float(b["min_value"]))).otherwise(lo)
            hi = pl.when(hit).then(pl.lit(float(b["max_value"]))).otherwise(hi)

        missing = src.is_null()
        if self.missing_values:
            missing = missing | src.is_in(self.missing_values).fill_null(False)
        within = src.cast(pl.Float64).is_between(lo, hi)
        oob = ~missing & ~within

        uncovered = sorted(df.filter(~in_band)["YEAR"].unique().to_list())
        warnings: list[str] = []
        if uncovered:
            message = f"no band for survey year(s) {uncovered}"
            if self.uncovered_years == "error":
                raise ValueError(
                    f"RangeCheck {self.name!r}: {message}. Extend the bands "
                    "or set uncovered_years: warning."
                )
            warnings.append(
                f"{message}; {self.output_column} and flags are null for them"
            )

        out_dtype = getattr(pl, self.output_dtype)
        out = self.output_column
        missing_col = f"_prov_{self.name}_missing"
        oob_col = f"_prov_{self.name}_out_of_bounds"
        result = df.with_columns(
            pl.when(in_band & ~missing & within)
            .then(src.cast(out_dtype))
            .otherwise(pl.lit(None, dtype=out_dtype))
            .alias(out),
            pl.when(in_band).then(missing).otherwise(None).alias(missing_col),
            pl.when(in_band).then(oob).otherwise(None).alias(oob_col),
        )

        n_missing = result.filter(pl.col(missing_col)).height
        bad = df.filter(in_band & oob)
        if bad.height:
            pairs = sorted(bad.select("YEAR", self.column).unique().rows())
            warnings.append(
                f"{self.column!r} out of bounds for (YEAR, value) {pairs}; "
                f"{out} is null for {bad.height} rows"
            )
        n_uncovered = df.filter(~in_band).height
        return result, StepReport(
            step_name=self.name,
            n_in=n_in,
            n_out=n_in,
            branches_taken={
                "in_range": n_in - n_uncovered - n_missing - bad.height,
                "missing": n_missing,
                "out_of_bounds": bad.height,
                "uncovered": n_uncovered,
            },
            warnings=warnings,
        )
