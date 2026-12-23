"""MembershipFlag: a Step that flags rows whose code is one of given values."""

from collections.abc import Collection

import polars as pl

from src.cleaning.base import Step, StepReport
from src.cleaning.context import CleaningContext


class MembershipFlag(Step):
    """Adds Boolean `output_column` from `column`; drops no rows.

    True: the code is in `true_values`; null: the code is null or in
    `missing_values` (unknown membership, not False); False: any other code.
    `column` is unchanged.
    """

    def __init__(
        self,
        name: str,
        column: str,
        true_values: Collection[object],
        output_column: str,
        missing_values: Collection[object] = (),
    ) -> None:
        super().__init__(name)
        self.column = column
        self.true_values = list(true_values)
        self.output_column = output_column
        self.missing_values = list(missing_values)
        if not self.true_values:
            raise ValueError(
                f"MembershipFlag {name!r}: true_values is empty; "
                "the flag would never be True"
            )
        overlap = set(self.true_values) & set(self.missing_values)
        if overlap:
            raise ValueError(
                f"MembershipFlag {name!r}: {sorted(overlap, key=repr)} are in both "
                "true_values and missing_values"
            )
        self.required_columns = frozenset({column})
        self.produced_columns = frozenset({output_column})

    def fingerprint(self) -> dict:
        # The order of the value lists is not methodology: they are sets.
        fp = super().fingerprint()
        fp["true_values"] = sorted(fp["true_values"], key=repr)
        fp["missing_values"] = sorted(fp["missing_values"], key=repr)
        return fp

    def apply(
        self, df: pl.DataFrame, context: CleaningContext
    ) -> tuple[pl.DataFrame, StepReport]:
        col = pl.col(self.column)
        is_true = col.is_in(self.true_values)
        is_missing = col.is_null() | col.is_in(self.missing_values)
        flag = pl.when(is_missing).then(None).otherwise(is_true)
        result = df.with_columns(flag.cast(pl.Boolean).alias(self.output_column))

        n_true = result.filter(pl.col(self.output_column)).height
        n_false = result.filter(~pl.col(self.output_column)).height
        return result, StepReport(
            step_name=self.name,
            n_in=len(df),
            n_out=len(result),
            branches_taken={
                "true": n_true,
                "false": n_false,
                "missing": len(df) - n_true - n_false,
            },
        )
