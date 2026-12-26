"""Thin read/write adapter for pipeline output tables. No business logic."""

from pathlib import Path

import pandas as pd
import polars as pl
import pyarrow.parquet as pq


class ParquetUnreadableError(Exception):
    """A parquet file exists but its footer could not be parsed."""


def read_parquet_columns(path: Path) -> tuple[str, ...]:
    """Column names from a Parquet footer, without reading any row data.

    Pandas index fields are excluded, so this is the table's columns as
    written rather than materialized.

    Raises:
        FileNotFoundError:
            No file at `path`.
        ParquetUnreadableError:
            The file is truncated, is not Parquet, or carries pandas metadata
            that will not parse.
    """
    try:
        with pq.ParquetFile(path) as parquet_file:
            schema = parquet_file.schema_arrow
            index_columns = {
                name
                for name in (schema.pandas_metadata or {}).get("index_columns", ())
                if isinstance(name, str)
            }
            names = schema.names
    except FileNotFoundError:
        raise
    # pa.ArrowInvalid and the JSONDecodeError from a bad `pandas` metadata
    # blob are both ValueError subclasses.
    except (ValueError, OSError) as exc:
        raise ParquetUnreadableError(
            f"Could not read the Parquet footer of {path}"
        ) from exc

    return tuple(name for name in names if name not in index_columns)


def read_parquet(path: Path) -> pd.DataFrame:
    """Read a Parquet file into a DataFrame.

    Raises:
        FileNotFoundError: No file at `path`.
    """
    if not path.exists():
        raise FileNotFoundError(f"File {path} does not exist.")
    return pd.read_parquet(path)


def write_parquet(df: pd.DataFrame, path: Path) -> Path:
    """Write a DataFrame to Parquet, creating the parent directory if needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path, index=False)
    return path


def write_polars_parquet(df: pl.DataFrame, path: Path) -> Path:
    """Write a Polars DataFrame to Parquet, creating the parent directory if needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    # Renamed into place, so a killed process leaves no truncated file at `path`.
    temporary = path.with_name(f"{path.name}.tmp")
    df.write_parquet(temporary)
    temporary.replace(path)
    return path
