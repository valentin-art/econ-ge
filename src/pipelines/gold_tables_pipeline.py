"""`config/gold/*.yaml` -> the dbt models in `models/generated/` (D-103)."""

from collections import Counter
from pathlib import Path

import structlog
import yaml

from src.gold.tables import Table, parse_gold_file, select_sql

logger = structlog.get_logger(__name__)

GENERATED_DIR = Path("models") / "generated"
TESTS_NAME = "_generated__models.yml"
RESEARCH_SOURCE = "silver_research"
_COMMAND = "uv run python -m src.jobs.build_gold_models"


def _header(mark: str, origin: str) -> str:
    return f"{mark} Generated from {origin} by `{_COMMAND}`; do not edit by hand.\n"


def _staging_name(silver: str) -> str:
    return f"stg_{silver}"


def _staging_sql(silver: str, origin: str) -> str:
    return (
        _header("--", origin)
        + "{{ config(materialized='view', schema='staging') }}\n\n"
        + "select\n    *,\n    current_timestamp as transformed_at\n"
        + f"from {{{{ source('{RESEARCH_SOURCE}', '{silver}') }}}}\n"
    )


def _source_table(silver: str) -> dict:
    location = (
        f"read_parquet('{{{{ env_var('DATA_ROOT') }}}}/silver/{silver}/*.parquet',"
        " union_by_name=true)"
    )
    return {"name": silver, "meta": {"external_location": location}}


def _model_sql(table: Table, source: str, origin: str) -> str:
    relation = f"{{{{ ref('{source}') }}}}"
    return (
        _header("--", origin)
        + "{{ config(materialized='table', schema='marts') }}\n\n"
        + select_sql(table, relation)
    )


def _model_tests(name: str, table: Table) -> dict:
    return {
        "name": name,
        "tests": [
            {
                "dbt_utils.unique_combination_of_columns": {
                    "arguments": {"combination_of_columns": list(table.cells)},
                    "config": {"severity": "error"},
                }
            }
        ],
        "columns": [
            {"name": cell, "tests": [{"not_null": {"config": {"severity": "error"}}}]}
            for cell in table.cells
        ],
    }


def _check_names(names: list[str], taken: set[str]) -> None:
    """Without case, as DuckDB compares them; `taken` is in lower case."""
    counts = Counter(name.lower() for name in names)
    clashes = sorted(
        name for name in names if counts[name.lower()] > 1 or name.lower() in taken
    )
    if clashes:
        raise ValueError(f"model names used twice: {', '.join(clashes)}")


def render_gold_models(config_dir: Path) -> dict[str, str]:
    """File name -> content of everything generated. Reads every YAML first.

    Raises:
        ValueError: a file that does not fit the format, or a model name used twice.
    """
    result: dict[str, str] = {}
    names = []
    models = []
    origins = []
    staged: dict[str, list[str]] = {}  # silver folder -> the files that need it
    for path in sorted(config_dir.glob("*.yaml")):
        origin = f"config/gold/{path.name}"
        gold = parse_gold_file(yaml.safe_load(path.read_text()), origin)
        origins.append(origin)
        for name, table in gold.tables.items():
            source = table.source
            if source is None:
                source = _staging_name(gold.silver)
                staged.setdefault(gold.silver, []).append(origin)
            names.append(name)
            result[f"{name}.sql"] = _model_sql(table, source, origin)
            models.append(_model_tests(name, table))

    for silver, users in sorted(staged.items()):
        name = _staging_name(silver)
        names.append(name)
        result[f"{name}.sql"] = _staging_sql(silver, ", ".join(dict.fromkeys(users)))
    _check_names(names, set())

    content: dict = {"version": 2}
    if staged:
        tables = [_source_table(silver) for silver in sorted(staged)]
        content["sources"] = [{"name": RESEARCH_SOURCE, "tables": tables}]
    content["models"] = models
    result[TESTS_NAME] = _header("#", ", ".join(origins)) + yaml.safe_dump(
        content, sort_keys=False
    )
    return result


def build_gold_models(*, config_dir: Path, dbt_dir: Path) -> list[Path]:
    """Make `dbt_dir/models/generated/` hold exactly the rendered files."""
    files = render_gold_models(config_dir)
    out_dir = dbt_dir / GENERATED_DIR
    hand_written = {
        path.stem.lower()
        for path in (dbt_dir / "models").rglob("*.sql")
        if out_dir not in path.parents
    }
    _check_names(
        [name.removesuffix(".sql") for name in files if name.endswith(".sql")],
        hand_written,
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    for stale in out_dir.iterdir():
        if stale.name not in files:
            stale.unlink()
    written = []
    for name, content in files.items():
        (out_dir / name).write_text(content)
        written.append(out_dir / name)
    logger.info("gold_models_built", out_dir=str(out_dir), files=sorted(files))
    return written
