"""What a rebuild changes in a silver year file (D-98).

Only the row count and each column's dtype, null share and unweighted mean are
compared: a change that keeps all of them is not seen.
"""

import math
from collections.abc import Sequence
from pathlib import Path

import polars as pl
import structlog

log = structlog.get_logger(__name__)

MEAN_REL_TOL = 1e-9


def _summary(frame: pl.LazyFrame) -> tuple[int, dict[str, dict]]:
    """Rows, and dtype, null share and mean (numeric, Boolean) of each column."""
    schema = frame.collect_schema()
    numeric = [n for n, t in schema.items() if t.is_numeric() or t == pl.Boolean]
    stats = (
        frame.select(
            pl.len().alias("rows"),
            pl.all().null_count().name.prefix("nulls:"),
            pl.col(numeric).cast(pl.Float64).mean().name.prefix("mean:"),
        )
        .collect(engine="streaming")
        .row(0, named=True)
    )
    rows = stats["rows"]
    return rows, {
        name: {
            "dtype": str(dtype),
            "null_share": stats[f"nulls:{name}"] / rows if rows else None,
            "mean": stats.get(f"mean:{name}"),
        }
        for name, dtype in schema.items()
    }


def _same(old: object, new: object) -> bool:
    """Equality, but floats within MEAN_REL_TOL and NaN equal to NaN."""
    if not isinstance(old, float) or not isinstance(new, float):
        return old == new
    if math.isnan(old) or math.isnan(new):
        return math.isnan(old) and math.isnan(new)
    return math.isclose(old, new, rel_tol=MEAN_REL_TOL)


def _pair(old: object, new: object) -> dict[str, object]:
    # JSON has no NaN or infinity, so they are written as strings.
    old, new = (
        str(v) if isinstance(v, float) and not math.isfinite(v) else v
        for v in (old, new)
    )
    return {"old": old, "new": new}


def changes_from_previous(path: Path, new: pl.DataFrame) -> dict:
    """How `new` differs from the file at `path`; empty if it does not or there is none.

    Returns:
        `rows` as {old, new} and `columns` as {column: {statistic: {old, new}}},
        each only if it differs. An added or lost column has only `dtype`, with
        None on the side that lacks it.
    """
    if not path.exists():
        return {}
    old_rows, old_columns = _summary(pl.scan_parquet(path))
    new_rows, new_columns = _summary(new.lazy())
    columns = {}
    for name in {**old_columns, **new_columns}:
        old_stats, new_stats = old_columns.get(name), new_columns.get(name)
        if old_stats is None or new_stats is None:
            dtypes = (old_stats or {}).get("dtype"), (new_stats or {}).get("dtype")
            columns[name] = {"dtype": _pair(*dtypes)}
            continue
        differing = {
            key: _pair(old_stats[key], new_stats[key])
            for key in old_stats
            if not _same(old_stats[key], new_stats[key])
        }
        if differing:
            columns[name] = differing
    changes: dict = {}
    if old_rows != new_rows:
        changes["rows"] = _pair(old_rows, new_rows)
    if columns:
        changes["columns"] = columns
    return changes


def warn_changes(per_year: dict[str, dict], years: Sequence[int]) -> None:
    """One warning for the `changes` recorded for `years`, if there are any."""
    columns: dict[str, list[int]] = {}
    rows_changed: list[int] = []
    for year in sorted(years):
        changes = per_year[str(year)].get("changes", {})
        if "rows" in changes:
            rows_changed.append(year)
        for name in changes.get("columns", {}):
            columns.setdefault(name, []).append(year)
    if columns or rows_changed:
        log.warning(
            "cps_silver_values_changed", columns=columns, rows_changed=rows_changed
        )
