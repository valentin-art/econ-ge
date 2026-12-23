"""CrosswalkMap: a Step that maps a code column through a year-ranged crosswalk.

The crosswalk is a CSV in `config/cleaning/crosswalks/` (D-46), read into
`context.crosswalks`.

Classes:
    CrosswalkMap
"""

from collections.abc import Collection

import polars as pl

from src.cleaning.base import Step, StepReport
from src.cleaning.context import CleaningContext

_RANGE_COLUMNS = ("start_year", "end_year")


class CrosswalkMap(Step):
    """Adds `output_column` and Boolean `_prov_{name}_missing`; drops no rows.

    A row takes the crosswalk value of its code whose `start_year <= YEAR <=
    end_year` (inclusive). `_prov_{name}_missing` is True, and the output null,
    when the code is null, in `missing_values`, or has no crosswalk row for that
    year (`unmapped`, warned with the (YEAR, code) pairs); False when mapped. A
    null `YEAR` raises ValueError (D-19). `code_column` and `YEAR` are unchanged.
    """

    def __init__(
        self,
        name: str,
        crosswalk_key: str,
        code_column: str,
        output_column: str,
        missing_values: Collection[object] = (),
        output_dtype: str | None = None,
    ) -> None:
        super().__init__(name)
        self.crosswalk_key = crosswalk_key
        self.code_column = code_column
        self.output_column = output_column
        self.missing_values = list(missing_values)
        self.output_dtype = output_dtype
        self.required_columns = frozenset({"YEAR", code_column})
        self.produced_columns = frozenset({output_column, f"_prov_{name}_missing"})

    def fingerprint(self) -> dict:
        fp = super().fingerprint()
        fp["missing_values"] = sorted(fp["missing_values"], key=repr)
        return fp

    def validate_context(self, context: CleaningContext) -> list[str]:
        cw = context.crosswalks.get(self.crosswalk_key)
        if cw is None:
            return [
                f"no crosswalk named {self.crosswalk_key!r} in context.crosswalks "
                f"(available: {sorted(context.crosswalks)})"
            ]
        needed = (*_RANGE_COLUMNS, self.code_column, self.output_column)
        issues = [
            f"crosswalk {self.crosswalk_key!r} has no column {col!r}"
            for col in needed
            if col not in cw.columns
        ]
        if issues:
            return issues

        issues = []
        if self.output_dtype and not isinstance(
            getattr(pl, self.output_dtype, None), pl.datatypes.classes.DataTypeClass
        ):
            issues.append(f"output_dtype {self.output_dtype!r} is not a Polars dtype")
        rows = cw.select(self.code_column, *_RANGE_COLUMNS).rows()
        if any(start > end for _, start, end in rows):
            issues.append(
                f"crosswalk {self.crosswalk_key!r} has a row with start_year > end_year"
            )
        overlapping = set()
        for code in {code for code, _, _ in rows}:
            ranges = sorted((s, e) for c, s, e in rows if c == code)
            if any(b[0] <= a[1] for a, b in zip(ranges, ranges[1:])):
                overlapping.add(code)
        if overlapping:
            issues.append(
                f"crosswalk {self.crosswalk_key!r} has overlapping year ranges "
                f"for code(s) {sorted(overlapping)}"
            )
        in_crosswalk = sorted(set(self.missing_values) & {r[0] for r in rows}, key=repr)
        if in_crosswalk:
            issues.append(
                f"missing_values {in_crosswalk} are also codes in crosswalk "
                f"{self.crosswalk_key!r}"
            )
        return issues

    def apply(
        self, df: pl.DataFrame, context: CleaningContext
    ) -> tuple[pl.DataFrame, StepReport]:
        n_in = len(df)
        n_null_year = df.select(pl.col("YEAR").is_null().sum()).item()
        if n_null_year:
            raise ValueError(
                f"CrosswalkMap {self.name!r}: {n_null_year} rows have a null "
                "YEAR; YEAR must be non-null"
            )
        cw = context.crosswalks[self.crosswalk_key]
        out_col = self.output_column
        flag_col = f"_prov_{self.name}_missing"
        code = pl.col(self.code_column)
        out_dtype = getattr(pl, self.output_dtype) if self.output_dtype else None

        table = cw.select(
            code.cast(df.schema[self.code_column]).alias("_code"),
            pl.col("start_year").alias("_start"),
            pl.col("end_year").alias("_end"),
            pl.col(out_col).cast(out_dtype or cw.schema[out_col]).alias("_value"),
            pl.lit(True).alias("_hit"),
        )
        indexed = df.with_row_index("_row")
        matched = (
            indexed.select("_row", "YEAR", self.code_column)
            .join(table, left_on=self.code_column, right_on="_code")
            .filter(pl.col("YEAR").is_between(pl.col("_start"), pl.col("_end")))
            .select("_row", "_value", "_hit")
        )
        is_null = code.is_null()
        is_missing = code.is_in(self.missing_values) & ~is_null
        joined = indexed.join(matched, on="_row", how="left", maintain_order="left")
        result = joined.with_columns(
            pl.when(is_null | is_missing)
            .then(None)
            .otherwise(pl.col("_value"))
            .alias(out_col),
            (is_null | is_missing | pl.col("_hit").is_null()).alias(flag_col),
        ).drop("_row", "_value", "_hit")

        unmapped = joined.filter(pl.col("_hit").is_null() & ~is_null & ~is_missing)
        n_null = df.filter(is_null).height
        n_missing = df.filter(is_missing).height
        warnings: list[str] = []
        if unmapped.height:
            pairs = sorted(unmapped.select("YEAR", self.code_column).unique().rows())
            warnings.append(
                f"{self.crosswalk_key!r} has no row for (YEAR, "
                f"{self.code_column}) {pairs}; {out_col} is null for "
                f"{unmapped.height} rows"
            )
        return result, StepReport(
            step_name=self.name,
            n_in=n_in,
            n_out=len(result),
            branches_taken={
                "mapped": n_in - n_null - n_missing - unmapped.height,
                "missing_code": n_missing,
                "null_code": n_null,
                "unmapped": unmapped.height,
            },
            warnings=warnings,
        )
