"""AllocationFlag: a Step that flags values the survey allocated (imputed).

Codes come from the allocation config in `config/cleaning/{source}/allocation/*`
(D-41).

Classes:
    AllocationFlag
"""

import polars as pl

from src.cleaning.base import Step, StepReport
from src.cleaning.context import CleaningContext


class AllocationFlag(Step):
    """Adds Boolean `_prov_{name}_allocated` from the allocation-flag column.

    True: the code is allocated in the year's band; False: not allocated; null:
    the code is null, in neither list, or no band covers the year. Bands are
    matched on the survey `YEAR`; a null `YEAR` raises ValueError (D-19).

    The flag column is deliberately not a required column: if it is absent the
    flag is all null, with a warning, never an error (D-42). The flag column
    and `YEAR` are unchanged.
    """

    def __init__(
        self,
        name: str,
        flag_column: str = "QINCWAGE",
        allocation_key: str = "wage",
    ) -> None:
        super().__init__(name)
        self.flag_column = flag_column
        self.allocation_key = allocation_key
        self.required_columns = frozenset({"YEAR"})
        self.produced_columns = frozenset({f"_prov_{name}_allocated"})

    def validate_context(self, context: CleaningContext) -> list[str]:
        if self.allocation_key in context.allocation:
            return []
        return [
            f"no allocation config named {self.allocation_key!r} in "
            f"context.allocation (available: {sorted(context.allocation)})"
        ]

    def apply(
        self, df: pl.DataFrame, context: CleaningContext
    ) -> tuple[pl.DataFrame, StepReport]:
        n_in = len(df)
        cfg = context.allocation[self.allocation_key]
        out = f"_prov_{self.name}_allocated"
        n_null_year = df.select(pl.col("YEAR").is_null().sum()).item()
        if n_null_year:
            raise ValueError(
                f"AllocationFlag {self.name!r}: {n_null_year} rows have a null "
                "YEAR; YEAR must be non-null"
            )

        in_band = pl.lit(False)
        for band in cfg.bands:
            in_band = in_band | pl.col("YEAR").is_between(
                band.start_year, band.end_year
            )
        uncovered_years = sorted(df.filter(~in_band)["YEAR"].unique().to_list())

        warnings: list[str] = []
        if uncovered_years:
            message = (
                f"allocation config {self.allocation_key!r} has no band for "
                f"survey year(s) {uncovered_years}"
            )
            if cfg.uncovered_years == "error":
                raise ValueError(
                    f"AllocationFlag {self.name!r}: {message}. Extend the config "
                    "or set uncovered_years: warning."
                )
            warnings.append(message)

        if self.flag_column not in df.columns:
            years = sorted(df["YEAR"].unique().to_list())
            warnings.append(
                f"flag column {self.flag_column!r} is absent; {out} is null "
                f"for survey year(s) {years}"
            )
            return df.with_columns(pl.lit(None, dtype=pl.Boolean).alias(out)), (
                StepReport(
                    step_name=self.name,
                    n_in=n_in,
                    n_out=n_in,
                    branches_taken={
                        "allocated": 0,
                        "not_allocated": 0,
                        "flag_null": 0,
                        "unknown_code": 0,
                        "no_band_for_year": 0,
                        "flag_column_absent": n_in,
                    },
                    warnings=warnings,
                )
            )

        code = pl.col(self.flag_column)
        allocated = pl.lit(False)
        for band in cfg.bands:
            band_match = pl.col("YEAR").is_between(band.start_year, band.end_year)
            allocated = (
                pl.when(band_match)
                .then(code.is_in(list(band.allocated_codes)))
                .otherwise(allocated)
            )
        known = allocated | code.is_in(list(cfg.not_allocated_codes))
        flag = pl.when(in_band & known).then(allocated).otherwise(None)
        result = df.with_columns(flag.cast(pl.Boolean).alias(out))

        covered = df.filter(in_band)
        unknown = covered.filter(code.is_not_null() & ~known)
        if unknown.height:
            warnings.append(
                f"flag column {self.flag_column!r} has code(s) "
                f"{sorted(unknown[self.flag_column].unique().to_list())} in "
                f"neither list of {self.allocation_key!r}; {out} is null for "
                f"{unknown.height} rows"
            )
        return result, StepReport(
            step_name=self.name,
            n_in=n_in,
            n_out=n_in,
            branches_taken={
                "allocated": result.filter(pl.col(out)).height,
                "not_allocated": result.filter(~pl.col(out)).height,
                "flag_null": covered.filter(code.is_null()).height,
                "unknown_code": unknown.height,
                "no_band_for_year": n_in - covered.height,
                "flag_column_absent": 0,
            },
            warnings=warnings,
        )
