"""Marts -> model-input snapshot: one Parquet per mart and `_MANIFEST.json` (D-75).

The marts are copied whole (D-20, D-22); the manifest names only what they read (D-105).
"""

import hashlib
import json
import re
from collections.abc import Sequence
from pathlib import Path

import duckdb
import structlog

from src.input_output.parquet import write_polars_parquet
from src.pipelines.cps_silver_pipeline import RUN_REPORT_NAME

logger = structlog.get_logger(__name__)

MANIFEST_NAME = "_MANIFEST.json"

_VIEWS_QUERY = """
    select schema_name || '.' || view_name, sql
    from duckdb_views()
    where schema_name in ('staging', 'intermediate')
    order by 1
"""
# No closing bracket: `ref('package', 'model')` then fails by name instead of being skipped.
_REF = re.compile(r"""\bref\s*\(\s*['"](\w+)""")
_SILVER_FOLDER = re.compile(r"/silver/([^/']+)/")


def _reached_models(marts: Sequence[str], models_dir: Path) -> set[str]:
    """The marts and every model they reach through `ref()`."""
    files = {path.stem: path for path in models_dir.rglob("*.sql")}
    reached: set[str] = set()
    queue = list(marts)
    while queue:
        name = queue.pop()
        if name in reached:
            continue
        if name not in files:
            raise ValueError(f"no {name}.sql under {models_dir}")
        reached.add(name)
        queue += _REF.findall(files[name].read_text())
    return reached


def _silver_hashes(silver_dir: Path, folders: set[str]) -> tuple[list[dict], list[str]]:
    """Distinct hashes per silver folder, and the folders with no run report."""
    traced: set[tuple[str, str, str]] = set()
    untraced = []
    for folder in (silver_dir / name for name in sorted(folders)):
        if not folder.is_dir():
            raise FileNotFoundError(f"no silver folder {folder}")
        report = folder / RUN_REPORT_NAME
        if not report.exists():
            untraced.append(folder.name)
            continue
        for year in json.loads(report.read_text())["years"].values():
            traced.add((folder.name, year["context_hash"], year["pipeline_hash"]))
    keys = ("source", "context_hash", "pipeline_hash")
    return [dict(zip(keys, row, strict=True)) for row in sorted(traced)], untraced


def export_model_input(
    marts: Sequence[str],
    *,
    duckdb_path: Path,
    silver_dir: Path,
    out_dir: Path,
    dbt_root: Path,
) -> dict:
    """Replace the snapshot in `out_dir` with `marts` (D-76). Returns the manifest.

    Raises:
        FileNotFoundError: no warehouse at `duckdb_path`, or no silver folder that
            a reached view names.
        ValueError: a mart is not a table of schema `marts`, a reached model has no
            `.sql` file, or it is neither a view nor a mart in the warehouse.
    """
    if not duckdb_path.exists():
        raise FileNotFoundError(f"no warehouse at {duckdb_path}")
    with duckdb.connect(str(duckdb_path), read_only=True) as connection:
        found = {
            name
            for (name,) in connection.execute(
                "select table_name from duckdb_tables() where schema_name = 'marts'"
            ).fetchall()
        }
        missing = [mart for mart in marts if mart not in found]
        if missing:
            raise ValueError(f"no table {missing} in schema marts of {duckdb_path}")
        reached = _reached_models(marts, dbt_root / "models")
        views = {
            key: sql
            for key, sql in connection.execute(_VIEWS_QUERY).fetchall()
            if key.split(".")[1] in reached
        }
        # An absent view would drop its silver from the manifest without a trace.
        absent = reached - found - {key.split(".")[1] for key in views}
        if absent:
            raise ValueError(f"no view or mart {sorted(absent)} in {duckdb_path}")
        # Sorted, so unchanged content keeps its sha256.
        frames = {
            mart: connection.execute(f'select * from marts."{mart}" order by all').pl()
            for mart in marts
        }
    folders = {name for sql in views.values() for name in _SILVER_FOLDER.findall(sql)}
    silver_hashes, untraced = _silver_hashes(silver_dir, folders)

    files = {}
    for mart, frame in frames.items():
        path = write_polars_parquet(frame, out_dir / f"{mart}.parquet")
        files[path.name] = {
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "rows": frame.height,
        }
    for path in out_dir.glob("*.parquet"):
        if path.name not in files:
            path.unlink()

    manifest = {
        "files": files,
        "views": views,
        "silver_hashes": silver_hashes,
        "untraced_silver": untraced,
    }
    (out_dir / MANIFEST_NAME).write_text(json.dumps(manifest, indent=2) + "\n")
    logger.info("model_input_exported", out_dir=str(out_dir), files=list(files))
    return manifest
