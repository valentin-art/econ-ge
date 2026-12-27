"""Dagster assets for the models: one per YAML in config/models/, a thin wrapper over
src/pipelines/model_pipeline (D-78).

Mirrors src/jobs/run_model.py. The marts it depends on are dbt assets of the other code
location, matched by asset key.
"""

from pathlib import Path

from dagster import AssetKey, AssetsDefinition, MetadataValue, Output, asset

from src.config.settings import settings
from src.pipelines.model_pipeline import load_model_spec, run_model_pipeline


def _model_asset(config_path: Path) -> AssetsDefinition:
    # A function per YAML, so each asset keeps its own spec (no late binding).
    spec = load_model_spec(config_path)

    @asset(
        key=["models", spec.run_name],
        group_name="models",
        compute_kind="polars",
        deps={AssetKey(["marts", mart]) for mart in spec.inputs.values()},
    )
    def model_run() -> Output[None]:
        """Exports the input marts and runs the model; replaces its results."""
        out_root = settings.paths.outputs / "models"
        record = run_model_pipeline(
            spec.run_name,
            config_dir=settings.models_config_root,
            duckdb_path=settings.paths.duckdb_path,
            silver_dir=settings.paths.silver,
            input_root=settings.paths.model_input,
            out_root=out_root,
            dbt_root=settings.dbt_root,
        )
        rows = {name: table["rows"] for name, table in record["tables"].items()}
        return Output(
            None,
            metadata={
                "rows": MetadataValue.json(rows),
                "diagnostics": MetadataValue.json(record["diagnostics"]),
                "path": MetadataValue.path(str(out_root / spec.run_name)),
            },
        )

    return model_run


# Dagster runs cps only: dbt_build does not build the marts of `inequality`.
model_assets = [
    _model_asset(path)
    for path in sorted(settings.models_config_root.glob("*.yaml"))
    if not path.stem.endswith("_inequality")
]
