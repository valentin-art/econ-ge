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

    A row takes the `table_value_column` of the row whose `table_code_column` is
    its code (by default `output_column` and `code_column`) and whose
    `start_year <= YEAR <= end_year` (inclusive). `_prov_{name}_missing` is True, and the output null,
    when the code is null, in `missing_values`, or has no crosswalk row for that
    year (`unmapped`, warned with the (YEAR, code) pairs); False when mapped. A
    null `YEAR` raises ValueError (D-19). `code_column` and `YEAR` are unchanged.

    With `key_columns` (D-31) a row matches on the code and every key; the
    `missing_values` apply to the code only. A null key on a row with a usable
    code gives a null output, a True flag and the `key_missing` branch, without
    a warning.

    With `scheme_column` that String column holds `crosswalk_key` on every row,
    so the grouping of the output travels with the data (D-79).

    A matched row with a null table value gives null, a True flag and the
    `no_target` branch, without a warning. With `year_range`, a row outside it
    keeps the existing output, flag and scheme, null if the column is absent
    (`outside_year_range`). Both branches are reported only when they occur.
    """

    def __init__(
        self,
        name: str,
        crosswalk_key: str,
        code_column: str,
        output_column: str,
        missing_values: Collection[object] = (),
        output_dtype: str | None = None,
        key_columns: Collection[str] = (),
        scheme_column: str | None = None,
        table_code_column: str | None = None,
        table_value_column: str | None = None,
        year_range: dict[str, int] | None = None,
    ) -> None:
        super().__init__(name)
        self.crosswalk_key = crosswalk_key
        self.code_column = code_column
        self.output_column = output_column
        self.missing_values = list(missing_values)
        self.output_dtype = output_dtype
        self.key_columns = list(key_columns)
        self.scheme_column = scheme_column
        self.table_code_column = table_code_column or code_column
        self.table_value_column = table_value_column or output_column
        self.year_range = (
            (year_range["start_year"], year_range["end_year"]) if year_range else None
        )
        self.required_columns = frozenset({"YEAR", code_column, *self.key_columns})
        produced = {output_column, f"_prov_{name}_missing"}
        if scheme_column:
            produced.add(scheme_column)
        self.produced_columns = frozenset(produced)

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
        needed = (
            *_RANGE_COLUMNS,
            self.table_code_column,
            *self.key_columns,
            self.table_value_column,
        )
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
        rows = cw.select(self.table_code_column, *_RANGE_COLUMNS).rows()
        if any(start > end for _, start, end in rows):
            issues.append(
                f"crosswalk {self.crosswalk_key!r} has a row with start_year > end_year"
            )
        id_columns = [self.table_code_column, *self.key_columns]
        by_id: dict[tuple, list[tuple]] = {}
        for *parts, start, end in cw.select(*id_columns, *_RANGE_COLUMNS).rows():
            by_id.setdefault(tuple(parts), []).append((start, end))
        overlapping = []
        for ident, spans in by_id.items():
            spans.sort()
            if any(b[0] <= a[1] for a, b in zip(spans, spans[1:])):
                overlapping.append(ident if self.key_columns else ident[0])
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
        value_col = self.table_value_column
        flag_col = f"_prov_{self.name}_missing"
        code = pl.col(self.code_column)
        out_dtype = (
            getattr(pl, self.output_dtype)
            if self.output_dtype
            else cw.schema[value_col]
        )
        inside = (
            pl.col("YEAR").is_between(*self.year_range)
            if self.year_range
            else pl.lit(True)
        )

        id_columns = [self.code_column, *self.key_columns]
        table_ids = [self.table_code_column, *self.key_columns]
        right_ids = [f"_id{i}" for i in range(len(id_columns))]
        table = cw.select(
            *(
                pl.col(c).cast(df.schema[d]).alias(r)
                for c, d, r in zip(table_ids, id_columns, right_ids)
            ),
            pl.col("start_year").alias("_start"),
            pl.col("end_year").alias("_end"),
            pl.col(value_col).cast(out_dtype).alias("_value"),
            pl.lit(True).alias("_hit"),
        )
        indexed = df.with_row_index("_row")
        matched = (
            indexed.select("_row", "YEAR", *id_columns)
            .join(table, left_on=id_columns, right_on=right_ids)
            .filter(pl.col("YEAR").is_between(pl.col("_start"), pl.col("_end")))
            .select("_row", "_value", "_hit")
        )
        is_null = code.is_null() & inside
        is_missing = code.is_in(self.missing_values) & code.is_not_null() & inside
        key_null = pl.any_horizontal(
            *(pl.col(k).is_null() for k in self.key_columns), pl.lit(False)
        )
        is_key_missing = key_null & code.is_not_null() & ~is_missing & inside
        unusable = code.is_null() | is_missing | key_null
        joined = indexed.join(matched, on="_row", how="left", maintain_order="left")
        written = {
            out_col: pl.when(~unusable).then(pl.col("_value")),
            flag_col: unusable | pl.col("_value").is_null(),
        }
        if self.scheme_column:
            written[self.scheme_column] = pl.lit(self.crosswalk_key, dtype=pl.String)
        if self.year_range:
            dtypes = {out_col: out_dtype, flag_col: pl.Boolean}
            for column, value in written.items():
                previous = (
                    pl.col(column)
                    if column in df.columns
                    else pl.lit(None, dtype=dtypes.get(column, pl.String))
                )
                written[column] = pl.when(inside).then(value).otherwise(previous)
        result = joined.with_columns(**written).drop("_row", "_value", "_hit")

        usable = inside & ~unusable
        unmapped = joined.filter(usable & pl.col("_hit").is_null())
        n_no_target = joined.filter(
            usable & pl.col("_hit") & pl.col("_value").is_null()
        ).height
        n_outside = df.filter(~inside).height
        n_null = df.filter(is_null).height
        n_missing = df.filter(is_missing).height
        n_key_missing = df.filter(is_key_missing).height
        warnings: list[str] = []
        if unmapped.height:
            pairs = sorted(unmapped.select("YEAR", self.code_column).unique().rows())
            warnings.append(
                f"{self.crosswalk_key!r} has no row for (YEAR, "
                f"{self.code_column}) {pairs}; {out_col} is null for "
                f"{unmapped.height} rows"
            )
        branches = {
            "mapped": n_in
            - n_null
            - n_missing
            - n_key_missing
            - unmapped.height
            - n_no_target
            - n_outside,
            "missing_code": n_missing,
            "null_code": n_null,
            "unmapped": unmapped.height,
        }
        if self.key_columns:
            branches["key_missing"] = n_key_missing
        if n_no_target:
            branches["no_target"] = n_no_target
        if n_outside:
            branches["outside_year_range"] = n_outside
        return result, StepReport(
            step_name=self.name,
            n_in=n_in,
            n_out=len(result),
            branches_taken=branches,
            warnings=warnings,
        )
