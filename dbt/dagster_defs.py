"""Dagster code location for the dbt project.

Runs inside dbt/'s own Python 3.10 venv, separate from the root project's
environment (Python 3.14) -- dbt-core pins mashumaro<3.15, which fails to
import under 3.14. Wired into the same workspace as src/orchestration via
../workspace.yaml. The `silver.bea_nipa` dbt source is parquet read in place,
written by the `bea_silver` asset in orchestration/assets/bea.py; the
`meta.dagster.asset_key` in models/sources.yml maps the source onto that asset
key so the two code locations connect into one lineage graph in the UI.

The views over model results (`tag:model_outputs`) are a separate asset set and
job: the results do not exist until a model has run (D-77), and a job cannot span
two code locations, so the order is dbt_build, models_run, dbt_model_outputs (D-78).
"""

import os
import sys
from pathlib import Path

from dagster import (
    AssetExecutionContext,
    AssetSelection,
    Definitions,
    define_asset_job,
)
from dagster_dbt import DbtCliResource, DbtProject, dbt_assets

# dagster-dbt shells out to `dbt` by name. When this code location is spawned
# by `dagster dev` from the root project, the parent process's PATH puts the
# root venv's `dbt` first -- wrong interpreter (Python 3.14, where dbt-core's
# mashumaro pin doesn't import). Force PATH to resolve `dbt` from this venv.
os.environ["PATH"] = (
    str(Path(sys.executable).parent) + os.pathsep + os.environ.get("PATH", "")
)

dbt_project = DbtProject(project_dir=Path(__file__).parent)
dbt_project.prepare_if_dev()


# dagster-dbt passes its own --select, which overrides the default selector in
# selectors.yml, so its exclusions are repeated here; Dagster runs cps only.
@dbt_assets(
    manifest=dbt_project.manifest_path, exclude="tag:model_outputs stg_inequality+"
)
def econ_ge_dbt_assets(context: AssetExecutionContext, dbt: DbtCliResource):
    yield from dbt.cli(["build"], context=context).stream()


@dbt_assets(manifest=dbt_project.manifest_path, select="tag:model_outputs")
def econ_ge_model_output_assets(context: AssetExecutionContext, dbt: DbtCliResource):
    yield from dbt.cli(["build"], context=context).stream()


dbt_build = define_asset_job(
    name="dbt_build",
    selection=AssetSelection.assets(econ_ge_dbt_assets),
    description="Runs `dbt build` over the econ_ge project.",
)

dbt_model_outputs = define_asset_job(
    name="dbt_model_outputs",
    selection=AssetSelection.assets(econ_ge_model_output_assets),
    description="Builds the views over the models' results; run the models first.",
)

defs = Definitions(
    assets=[econ_ge_dbt_assets, econ_ge_model_output_assets],
    jobs=[dbt_build, dbt_model_outputs],
    resources={
        "dbt": DbtCliResource(
            project_dir=str(dbt_project.project_dir),
            profiles_dir=str(dbt_project.project_dir),
        )
    },
)
