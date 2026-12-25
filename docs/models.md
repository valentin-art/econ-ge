# Models

How a model is run is in `ARCHITECTURE.md`, «Models»; the function contract is in the
docstring of `src/models/__init__.py`. `college_gap` is the worked example.

## How to add a model

1. **Function.** In `src/models/<name>.py` write
   `run(data, *, <params>) -> (tables, diagnostics)`: `data` maps an alias to a Polars frame,
   `tables` maps a table name to a `pl.DataFrame` without a `run_name` column, `diagnostics`
   is a JSON-serialisable dict of numbers. No reading or writing files, and no imports from
   `src` outside `src.models`, nor `duckdb` or `dagster`.
2. **YAML.** `config/models/<run>.yaml`; the file name is the run name. Three required keys
   and the optional `schemes`:

   ```yaml
   function: src.models.<name>.run
   inputs:
     <alias>: <mart>   # a table of the warehouse schema `marts`
   params:             # the keyword arguments of the function; {} if none
     <param>: <value>
   schemes:            # needed when an input has a column ending in `_scheme`
     educ_scheme: <crosswalk name>
   ```

   `educ_group` codes mean something only under the crosswalk named in `educ_scheme`, so the
   run stops if the data holds another one than `schemes` names (D-80). To change the education
   grouping: edit `crosswalk_key` of `education_bridge` in `config/cleaning/cps/pipeline.yaml`,
   update `schemes` and the group codes in every model YAML, then rebuild all silver years, run
   `dbt build` (not `dbt run`: its tests catch years left on the old grouping) and the models.
   A new grouping also needs its CSV in `config/cleaning/crosswalks/`, with the value column
   `educ_group`.

   A variant of a model is another YAML, with its own output folder.
3. **Test.** `tests/unit/models/test_<name>.py`: a small input frame and expected values worked
   out by hand. `uv run pytest tests/unit/models -q`.
4. **Run.** The marts must be built (`dbt build`). From the repo root:
   `uv run python -m src.jobs.run_model <run>`. It exports the marts to
   `data/model_input/<run>/` and runs the model; `--no-export` reuses that snapshot.
5. **Results.** `data/outputs/models/<run>/` holds one Parquet per table, with `run_name` added,
   and `_RUN.json`: hashes of the code, YAML and input manifest, parameters, row counts,
   diagnostics, times and versions. A new run overwrites the folder.
6. **dbt view (optional).** Add the table to the `model_outputs` source in
   `dbt/models/sources.yml`, with `external_location` and
   `meta.dagster.asset_key: ["models", "<run>"]`, and add a view in `dbt/models/model_outputs/`
   like `college_gap.sql` (tag `model_outputs`), with its tests in the `.yml` beside it. Keep
   the source's `schema: outputs`: otherwise Dagster takes the view of the same name for its
   own input. After the run: `cd dbt && .venv/bin/dbt build --select tag:model_outputs`
   (it builds all such views, so each model that has one must have run).

## In Dagster

Each YAML becomes the asset `models/<run>` once the `bea_python` location is loaded or
reloaded; nothing else is needed. Start by hand, in this order: `dbt_build`, `models_run`
(runs every model), `dbt_model_outputs`.

## Known limits

- The silver hashes in `_MANIFEST.json` are those at export time, so run `dbt build` after any
  silver rebuild and before the model.
- If the export succeeds and the model fails, the old results stay but their input snapshot is
  already replaced (`manifest_sha256` in `_RUN.json` no longer matches `_MANIFEST.json`).
- An output folder without `_RUN.json` is an unfinished run.
- A broken YAML in `config/models/` stops the `bea_python` location from loading.
