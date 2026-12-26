"""`config/gold/*.yaml` -> the dbt models in `models/generated/` (D-103)."""

from pathlib import Path

import structlog
import yaml

from src.gold.tables import Table, parse_gold_file, select_sql

logger = structlog.get_logger(__name__)

GENERATED_DIR = Path("models") / "generated"
TESTS_NAME = "_generated__models.yml"
_COMMAND = "uv run python -m src.jobs.build_gold_models"


def _header(mark: str, origin: str) -> str:
    return f"{mark} Generated from {origin} by `{_COMMAND}`; do not edit by hand.\n"


def _model_sql(table: Table, origin: str) -> str:
    relation = f"{{{{ ref('{table.source}') }}}}"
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


def render_gold_models(config_dir: Path) -> dict[str, str]:
    """File name -> content of everything generated. Reads every YAML first.

    Raises:
        ValueError: a file that does not fit the format.
    """
    result: dict[str, str] = {}
    models = []
    origins = []
    for path in sorted(config_dir.glob("*.yaml")):
        origin = f"config/gold/{path.name}"
        gold = parse_gold_file(yaml.safe_load(path.read_text()), origin)
        origins.append(origin)
        for name, table in gold.tables.items():
            result[f"{name}.sql"] = _model_sql(table, origin)
            models.append(_model_tests(name, table))
    result[TESTS_NAME] = _header("#", ", ".join(origins)) + yaml.safe_dump(
        {"version": 2, "models": models}, sort_keys=False
    )
    return result


def build_gold_models(*, config_dir: Path, dbt_dir: Path) -> list[Path]:
    """Make `dbt_dir/models/generated/` hold exactly the rendered files."""
    files = render_gold_models(config_dir)
    out_dir = dbt_dir / GENERATED_DIR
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
