"""Read the fixed-width records of a PSID file into typed columns."""

from collections.abc import Iterable

import polars as pl

from src.config.psid_parsing import FileVariables
from src.parsers.psid.checks import PsidCheckError
from src.parsers.psid.setup_file import SetupLayout, SetupVariable


def parse_records(
    lines: Iterable[bytes], layout: SetupLayout, selected: FileVariables
) -> pl.DataFrame:
    """The `selected` variables of every record, typed (D-137); blank is null.

    Raises:
        PsidCheckError: `listed_variables`, `decimal_type`, `record_length`,
            `row_count`, `numeric` or `decimal_point`.
    """
    variables = _listed(layout, selected)
    columns = _slice_fields(lines, layout, variables)
    # `pop` frees the text of a column once it is typed.
    return pl.DataFrame(
        [
            _typed(columns.pop(v.name), v, v.name in selected.decimals, layout.file)
            for v in variables
        ]
    )


def _listed(layout: SetupLayout, selected: FileVariables) -> list[SetupVariable]:
    """The layout entries of the listed variables, in the listed order."""
    by_name = {variable.name: variable for variable in layout.variables}
    for name in selected.variables:
        if name not in by_name:
            raise PsidCheckError(layout.file, "listed_variables", name)
    for name in selected.decimals:
        if by_name[name].is_string:
            raise PsidCheckError(layout.file, "decimal_type", name)
    return [by_name[name] for name in selected.variables]


def _slice_fields(
    lines: Iterable[bytes], layout: SetupLayout, variables: list[SetupVariable]
) -> dict[str, list[str]]:
    """The raw text of the wanted fields only; a whole record is never kept."""
    columns: dict[str, list[str]] = {v.name: [] for v in variables}
    fields = [(columns[v.name].append, v.start - 1, v.end) for v in variables]
    rows = 0
    for line in lines:
        record = line.removesuffix(b"\r\n").removesuffix(b"\n").decode("latin-1")
        if len(record) != layout.record_length:
            raise PsidCheckError(layout.file, "record_length")
        for append, start, end in fields:
            append(record[start:end])
        rows += 1
    if rows != layout.rows:
        raise PsidCheckError(layout.file, "row_count")
    return columns


def _typed(
    raw: list[str], variable: SetupVariable, is_decimal: bool, file: str
) -> pl.Series:
    # Only spaces are padding: a tab or another control character is not a blank.
    text = pl.Series(variable.name, raw, dtype=pl.String).str.strip_chars(" ")
    text = text.set(text == "", None)
    if variable.is_string:
        return text
    # Non-strict: a strict cast would quote the failing value in its error.
    values = text.cast(pl.Float64 if is_decimal else pl.Int64, strict=False)
    lost = values.null_count() > text.null_count()
    if lost or (is_decimal and not values.is_finite().all()):
        raise PsidCheckError(file, "numeric", variable.name)
    has_values = values.null_count() < values.len()
    if is_decimal and has_values and not text.str.contains(".", literal=True).any():
        raise PsidCheckError(file, "decimal_point", variable.name)
    return values
