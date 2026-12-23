"""BandFlag: a Step that flags rows whose value lies inside a band."""

import polars as pl

from src.cleaning.base import Step, StepReport
from src.cleaning.context import CleaningContext


class BandFlag(Step):
    """Adds Boolean `output_column`; drops no rows (D-20).

    True: `min_value <= column <= max_value` (a missing bound is open); False:
    outside the band; null: the source is null, or `null_where` is True (a null
    there does not null the flag; branch `nulled` counts rows with a source).
    `column` is unchanged.
    """

    def __init__(
        self,
        name: str,
        column: str,
        output_column: str,
        min_value: float | None = None,
        max_value: float | None = None,
        null_where: str | None = None,
    ) -> None:
        super().__init__(name)
        if min_value is None and max_value is None:
            raise ValueError(
                f"BandFlag {name!r}: at least one of min_value/max_value must be set"
            )
        if min_value is not None and max_value is not None and min_value > max_value:
            raise ValueError(
                f"BandFlag {name!r}: min_value={min_value} > max_value={max_value}; "
                "the flag would never be True"
            )
        self.column = column
        self.output_column = output_column
        self.min_value = min_value
        self.max_value = max_value
        self.null_where = null_where
        self.required_columns = frozenset(
            {column} | ({null_where} if null_where else set())
        )
        self.produced_columns = frozenset({output_column})

    def apply(
        self, df: pl.DataFrame, context: CleaningContext
    ) -> tuple[pl.DataFrame, StepReport]:
        col = pl.col(self.column)
        inside = pl.lit(True)
        if self.min_value is not None:
            inside = inside & (col >= self.min_value)
        if self.max_value is not None:
            inside = inside & (col <= self.max_value)
        nulled = (
            pl.col(self.null_where).fill_null(False)
            if self.null_where
            else pl.lit(False)
        )
        flag = pl.when(col.is_null() | nulled).then(None).otherwise(inside)
        result = df.with_columns(flag.cast(pl.Boolean).alias(self.output_column))

        n_nulled = df.select((nulled & col.is_not_null()).sum()).item()
        n_true = result.filter(pl.col(self.output_column)).height
        n_false = result.filter(~pl.col(self.output_column)).height
        branches = {"true": n_true, "false": n_false}
        if self.null_where:
            branches["nulled"] = n_nulled
        branches["missing"] = len(df) - n_true - n_false - n_nulled
        return result, StepReport(
            step_name=self.name,
            n_in=len(df),
            n_out=len(result),
            branches_taken=branches,
        )
