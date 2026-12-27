"""TopcodeAdjuster: A Step that processes top codes for a given column.

Requires context yaml files for topcodes in config/cleaning/{source}/topcode/*
Takes topcode values from the context and applies a transformation - i.e.,
multiplies on a given number.

Example: wages or earnings with corresponding set of top codes in context files.

Classes:
    TopcodeAdjuster
"""

import polars as pl

from src.cleaning.base import Step, StepReport
from src.cleaning.context import CleaningContext, YearBandThreshold


def _band_hit(income: pl.Expr, band: YearBandThreshold) -> pl.Expr:
    """Whether `income` hits `band`, by its `match_mode`."""
    if band.match_mode == "gte":
        return income >= band.threshold
    if band.match_mode == "gt":
        return income > band.threshold
    return income == band.threshold


class TopcodeAdjuster(Step):
    """Adjusts topcodes given the context.

    Threshold bands are matched on the survey `YEAR`; a null `YEAR` raises
    ValueError whatever `uncovered_years` says (D-19). The result is always
    Float64.

    With `output_column` (D-33) `column` stays unchanged and the adjusted value
    goes to `output_column`, plus Boolean `_prov_{name}_hit`: True when the band
    rule hit, False when checked and not hit, null when the income is null,
    no band covers the year, or the row is missing or outside `year_range`.
    Without it the column is adjusted in place, no flag.

    The multiplier is the band's own, else the config default (D-59). An `exact`
    hit is value x multiplier; a `gte` or `gt` (strictly above, D-109) hit is
    threshold x multiplier, or keeps its value when the multiplier is 1.0
    (D-63, D-64); `gte_match` counts both.
    `missing_values` are source missing codes: the output and hit are null and
    `_prov_{name}_missing` is True (only with `output_column`). `year_range`
    nulls output and hit outside `{start_year, end_year}` (survey year) without
    an uncovered-year warning.

    Attributes:
        name (str):
            Adjuster identifier.
        column (str):
            A name of the column with topcodes which will be adjusted.
        topcode_key (str):
            A key that determines a sub-context for the adjuster.
        required_columns (set):
            A set of columns required to apply the step.
        output_column (str | None):
            Column receiving the adjusted value; None adjusts `column` in place.
        produced_columns (set):
            A set of columns produced by the step.

    Methods:
        validate_context(...):
            Validates that the sub-context contains all necessary fields.
            Returns a list of issues if any.
        apply(...):
            Applies a methodology described in the sub-context.
    """

    def __init__(
        self,
        name: str,
        column: str = "INCWAGE",
        topcode_key: str = "wage",
        output_column: str | None = None,
        missing_values: list[int] | None = None,
        year_range: dict[str, int] | None = None,
    ) -> None:
        super().__init__(name)
        self.column = column
        self.topcode_key = topcode_key
        self.output_column = output_column
        self.missing_values = list(missing_values or [])
        self.year_range = year_range
        self.required_columns = frozenset({column, "YEAR"})
        self.produced_columns = (
            frozenset({column})
            if output_column is None
            else frozenset({output_column, f"_prov_{name}_hit"})
            | (frozenset({f"_prov_{name}_missing"}) if self.missing_values else set())
        )

    def validate_context(self, context: CleaningContext) -> list[str]:
        """A simple name validation for now. Need deeper context validation."""
        if self.topcode_key in context.topcode:
            return []
        return [
            (
                f"no topcode config named {self.topcode_key!r} in context.topcode "
                f"(available: {sorted(context.topcode)})"
            )
        ]

    _RESERVED_COLUMNS = (
        "_topcode_hit",
        "_topcode_mode",
        "_topcode_mult",
        "_topcode_thr",
        "_topcode_out",
        "_topcode_missing",
    )

    def apply(
        self, df: pl.DataFrame, context: CleaningContext
    ) -> tuple[pl.DataFrame, StepReport]:
        n_in = len(df)
        try:
            cfg = context.topcode[self.topcode_key]
        except KeyError:
            raise ValueError(
                f"TopcodeAdjuster {self.name!r}: no topcode config named "
                f"{self.topcode_key!r} in context.topcode "
                f"(available: {sorted(context.topcode)})"
            ) from None
        clash = set(self._RESERVED_COLUMNS) & set(df.columns)
        if clash:
            raise ValueError(
                f"TopcodeAdjuster {self.name!r}: input already has reserved "
                f"scratch column(s) {sorted(clash)}; rename them before this step"
            )
        n_null_year = df.select(pl.col("YEAR").is_null().sum()).item()
        if n_null_year:
            raise ValueError(
                f"TopcodeAdjuster {self.name!r}: {n_null_year} rows have a null "
                "YEAR; YEAR must be non-null"
            )
        income = pl.col(self.column)
        hit_expr = pl.lit(False)
        mode_expr = pl.lit(None, dtype=pl.Utf8)
        mult_expr = pl.lit(cfg.multiplier, dtype=pl.Float64)
        thr_expr = pl.lit(None, dtype=pl.Float64)
        out_expr = pl.lit(False)
        if self.year_range is not None:
            out_expr = ~pl.col("YEAR").is_between(
                self.year_range["start_year"], self.year_range["end_year"]
            )
        missing_expr = income.is_in(self.missing_values).fill_null(False) & ~out_expr

        # For each row, set a dummy if a threshold (topcode) is reached.
        for band in cfg.thresholds:
            band_match = pl.col("YEAR").is_between(band.start_year, band.end_year)
            band_hit = _band_hit(income, band)

            hit_expr = pl.when(band_match).then(band_hit).otherwise(hit_expr)
            mode_expr = (
                pl.when(band_match).then(pl.lit(band.match_mode)).otherwise(mode_expr)
            )
            band_mult = cfg.multiplier if band.multiplier is None else band.multiplier
            mult_expr = pl.when(band_match).then(pl.lit(band_mult)).otherwise(mult_expr)
            thr_expr = (
                pl.when(band_match)
                .then(pl.lit(float(band.threshold)))
                .otherwise(thr_expr)
            )

        df = df.with_columns(
            hit_expr.alias("_topcode_hit"),
            mode_expr.alias("_topcode_mode"),
            mult_expr.alias("_topcode_mult"),
            thr_expr.alias("_topcode_thr"),
            out_expr.alias("_topcode_out"),
            missing_expr.alias("_topcode_missing"),
        )
        skipped = pl.col("_topcode_out") | pl.col("_topcode_missing")
        df = df.with_columns(
            pl.when(skipped)
            .then(False)
            .otherwise(pl.col("_topcode_hit"))
            .alias("_topcode_hit")
        )
        n_out_of_range = df.filter(pl.col("_topcode_out")).height
        n_missing = df.filter(pl.col("_topcode_missing")).height
        uncovered = df.filter(pl.col("_topcode_mode").is_null() & ~skipped)

        # Count topcode modes
        hit = pl.col("_topcode_hit").fill_null(False)
        in_band = pl.col("_topcode_mode").is_not_null()
        income_is_null = income.is_null()
        exact_adjusted = df.filter(hit & (pl.col("_topcode_mode") == "exact")).height
        above_mode = pl.col("_topcode_mode").is_in(["gte", "gt"])
        gte_adjusted = df.filter(hit & above_mode).height
        null_income = df.filter(in_band & income_is_null & ~skipped).height
        in_band_not_hit = df.filter(~hit & in_band & ~income_is_null & ~skipped).height
        no_threshold = uncovered.height

        years = sorted(uncovered["YEAR"].unique().to_list())

        warnings: list[str] = []
        if years:
            message = (
                f"topcode config {self.topcode_key!r} has no threshold band for "
                f"survey year(s) {years}; {no_threshold} rows pass "
                "through unadjusted"
            )
            if cfg.uncovered_years == "error":
                raise ValueError(
                    f"TopcodeAdjuster {self.name!r}: {message}. Extend the config "
                    "or set uncovered_years: warning."
                )
            warnings.append(message)

        # A gte/gt hit becomes threshold x m (aa_clean, D-63) but keeps its value
        # when m == 1.0 (D-64); an exact hit has value == threshold.
        base = (
            pl.when(above_mode & (pl.col("_topcode_mult") != 1.0))
            .then(pl.col("_topcode_thr"))
            .otherwise(income.cast(pl.Float64))
        )
        adjusted = (
            pl.when(pl.col("_topcode_hit"))
            .then(base * pl.col("_topcode_mult"))
            .otherwise(income.cast(pl.Float64))
        )
        adjusted = pl.when(skipped).then(None).otherwise(adjusted)
        if self.output_column is None:
            result = df.with_columns(adjusted.alias(self.column))
        else:
            flag = (
                pl.when(pl.col("_topcode_mode").is_null() | skipped)
                .then(None)
                .otherwise(pl.col("_topcode_hit"))
            )
            result = df.with_columns(
                adjusted.alias(self.output_column),
                flag.alias(f"_prov_{self.name}_hit"),
            )
            if self.missing_values:
                result = result.with_columns(
                    pl.col("_topcode_missing").alias(f"_prov_{self.name}_missing")
                )
        result = result.drop(list(self._RESERVED_COLUMNS))

        return result, StepReport(
            step_name=self.name,
            n_in=n_in,
            n_out=n_in,
            branches_taken={
                "exact_match": exact_adjusted,
                "gte_match": gte_adjusted,
                "in_band_not_hit": in_band_not_hit,
                "null_income": null_income,
                "missing_code": n_missing,
                "outside_year_range": n_out_of_range,
                "no_threshold_for_year": no_threshold,
            },
            warnings=warnings,
        )
