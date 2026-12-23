"""Dagster code location for the dbt project.

Runs inside dbt/'s own Python 3.10 venv, separate from the root project's
environment (Python 3.14) -- dbt-core pins mashumaro<3.15, which fails to
import under 3.14. Wired into the same workspace as src/orchestration via
../workspace.yaml. The `silver.bea_nipa` dbt source is parquet read in place,
written by the `bea_silver` asset in orchestration/assets/bea.py; the
translator below maps the source onto that asset key so the two code
locations connect into one lineage graph in the UI.
"""

import os
import sys
from pathlib import Path

from dagster import (
    AssetExecutionContext,
    AssetKey,
    AssetSelection,
    Definitions,
    define_asset_job,
)
from dagster_dbt import DagsterDbtTranslator, DbtCliResource, DbtProject, dbt_assets

# dagster-dbt shells out to `dbt` by name. When this code location is spawned
# by `dagster dev` from the root project, the parent process's PATH puts the
# root venv's `dbt` first -- wrong interpreter (Python 3.14, where dbt-core's
# mashumaro pin doesn't import). Force PATH to resolve `dbt` from this venv.
os.environ["PATH"] = (
    str(Path(sys.executable).parent) + os.pathsep + os.environ.get("PATH", "")
)

dbt_project = DbtProject(project_dir=Path(__file__).parent)
dbt_project.prepare_if_dev()


class EconGeDbtTranslator(DagsterDbtTranslator):
    """Points the silver source at the Python asset that writes its parquet.

    Default source keys are [schema, name] -- ["silver", "bea_nipa"] -- but no
    asset produces that key now that silver is read in place, which would split
    the graph in two.
    """

    def get_asset_key(self, dbt_resource_props) -> AssetKey:
        if (
            dbt_resource_props["resource_type"] == "source"
            and dbt_resource_props["source_name"] == "silver"
            and dbt_resource_props["name"] == "bea_nipa"
        ):
            return AssetKey(["bea_silver"])
        return super().get_asset_key(dbt_resource_props)


@dbt_assets(
    manifest=dbt_project.manifest_path,
    dagster_dbt_translator=EconGeDbtTranslator(),
)
def econ_ge_dbt_assets(context: AssetExecutionContext, dbt: DbtCliResource):
    yield from dbt.cli(["build"], context=context).stream()


dbt_build = define_asset_job(
    name="dbt_build",
    selection=AssetSelection.assets(econ_ge_dbt_assets),
    description="Runs `dbt build` over the econ_ge project.",
)

defs = Definitions(
    assets=[econ_ge_dbt_assets],
    jobs=[dbt_build],
    resources={
        "dbt": DbtCliResource(
            project_dir=str(dbt_project.project_dir),
            profiles_dir=str(dbt_project.project_dir),
        )
    },
)
