"""MembershipFlag: a Step that flags rows whose code is one of given values."""

from collections.abc import Collection
from typing import Literal

import polars as pl

from src.cleaning.base import Step, StepReport
from src.cleaning.context import CleaningContext


class MembershipFlag(Step):
    """Adds Boolean `output_column` from `column`; drops no rows.

    True: the code is in `true_values`; null: the code is null or in
    `missing_values` (unknown membership, not False); False: a code in
    `false_values`, and also any other code, which is counted as `unexpected`
    and warned about (D-44). `column` is unchanged. `absent_column="null"`: an
    absent `column` gives an all-null flag and a warning, not an error (D-42, D-49).
    """

    def __init__(
        self,
        name: str,
        column: str,
        true_values: Collection[object],
        output_column: str,
        missing_values: Collection[object] = (),
        false_values: Collection[object] = (),
        absent_column: Literal["error", "null"] = "error",
    ) -> None:
        super().__init__(name)
        if absent_column not in ("error", "null"):
            raise ValueError(
                f"MembershipFlag {name!r}: absent_column must be 'error' or 'null', "
                f"got {absent_column!r}"
            )
        self.absent_column = absent_column
        self.column = column
        self.true_values = list(true_values)
        self.output_column = output_column
        self.missing_values = list(missing_values)
        self.false_values = list(false_values)
        if not self.true_values:
            raise ValueError(
                f"MembershipFlag {name!r}: true_values is empty; "
                "the flag would never be True"
            )
        lists = {
            "true_values": set(self.true_values),
            "false_values": set(self.false_values),
            "missing_values": set(self.missing_values),
        }
        for a, b in (
            ("true_values", "false_values"),
            ("true_values", "missing_values"),
            ("false_values", "missing_values"),
        ):
            overlap = lists[a] & lists[b]
            if overlap:
                raise ValueError(
                    f"MembershipFlag {name!r}: {sorted(overlap, key=repr)} are in "
                    f"both {a} and {b}"
                )
        # Under "null" the source may be absent from bronze (D-42 pattern).
        self.required_columns = (
            frozenset() if absent_column == "null" else frozenset({column})
        )
        self.produced_columns = frozenset({output_column})

    def fingerprint(self) -> dict:
        # The order of the value lists is not methodology: they are sets.
        fp = super().fingerprint()
        fp["true_values"] = sorted(fp["true_values"], key=repr)
        fp["missing_values"] = sorted(fp["missing_values"], key=repr)
        fp["false_values"] = sorted(fp["false_values"], key=repr)
        return fp

    def apply(
        self, df: pl.DataFrame, context: CleaningContext
    ) -> tuple[pl.DataFrame, StepReport]:
        if self.absent_column == "null" and self.column not in df.columns:
            n = len(df)
            return df.with_columns(
                pl.lit(None, dtype=pl.Boolean).alias(self.output_column)
            ), StepReport(
                step_name=self.name,
                n_in=n,
                n_out=n,
                branches_taken={
                    "true": 0,
                    "false": 0,
                    "missing": n,
                    "unexpected": 0,
                    "column_absent": n,
                },
                warnings=[
                    f"column {self.column!r} is absent; {self.output_column} is null"
                ],
            )
        col = pl.col(self.column)
        is_true = col.is_in(self.true_values)
        is_missing = col.is_null() | col.is_in(self.missing_values)
        flag = pl.when(is_missing).then(None).otherwise(is_true)
        result = df.with_columns(flag.cast(pl.Boolean).alias(self.output_column))

        n_true = result.filter(pl.col(self.output_column)).height
        n_false = result.filter(~pl.col(self.output_column)).height
        # A subset of `false`, counted apart so a gap in the lists shows (D-44).
        unexpected = df.filter(
            col.is_not_null()
            & ~col.is_in(self.true_values)
            & ~col.is_in(self.false_values)
            & ~col.is_in(self.missing_values)
        )
        warnings: list[str] = []
        if unexpected.height:
            codes = sorted(unexpected[self.column].unique().to_list())
            warnings.append(
                f"{self.column!r} has code(s) {codes} in none of the lists of "
                f"{self.name!r}; {self.output_column} is False for "
                f"{unexpected.height} rows"
            )
        return result, StepReport(
            step_name=self.name,
            n_in=len(df),
            n_out=len(result),
            branches_taken={
                "true": n_true,
                "false": n_false,
                "missing": len(df) - n_true - n_false,
                "unexpected": unexpected.height,
            },
            warnings=warnings,
        )
