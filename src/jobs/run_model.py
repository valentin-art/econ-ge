"""CLI entry point: export a model's marts from the warehouse, then run it.

uv run python -m src.jobs.run_model college_gap [--no-export]
"""

import click

from src.config.settings import settings
from src.pipelines.model_pipeline import UnknownRunError, run_model_pipeline
from src.utils.logging import configure_logging


@click.command()
@click.argument("run_name")
@click.option("--no-export", is_flag=True, help="Use the existing snapshot.")
def main(run_name: str, no_export: bool) -> None:
    """Run config/models/RUN_NAME.yaml and write outputs/models/RUN_NAME/."""
    configure_logging()
    out_root = settings.paths.outputs / "models"
    try:
        record = run_model_pipeline(
            run_name,
            config_dir=settings.models_config_root,
            duckdb_path=settings.paths.duckdb_path,
            silver_dir=settings.paths.silver,
            input_root=settings.paths.model_input,
            out_root=out_root,
            dbt_root=settings.dbt_root,
            export=not no_export,
        )
    except UnknownRunError as exc:
        raise click.ClickException(str(exc)) from exc
    click.echo(f"Wrote {len(record['tables'])} tables to {out_root / run_name}")


if __name__ == "__main__":
    main()
