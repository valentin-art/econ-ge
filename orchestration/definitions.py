from dagster import Definitions, load_assets_from_modules

from orchestration.assets import bea, cps, models
from orchestration.jobs import bea_full_refresh, cps_silver_refresh, models_run

all_assets = [*load_assets_from_modules([bea, cps]), *models.model_assets]

defs = Definitions(
    assets=all_assets,
    jobs=[bea_full_refresh, cps_silver_refresh, models_run],
)
