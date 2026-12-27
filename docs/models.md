# Models

How a model is run is in `ARCHITECTURE.md`, «Models»; the function contract is in the
docstring of `src/models/__init__.py`. `college_gap` is the worked example.

## The models

A run is a YAML in `config/models/`, and its settings are under `params`. The comments in the
Katz-Murphy files say what differs from the papers.

### `college_gap`

The college / high-school log wage gap by year, at fixed weights of the sex × experience cells (D-82).

| Setting | Meaning |
|---|---|
| `wage_method` | `predicted`: cell wages from a regression per year and sex; `cell_means`: the mart's means (set `wages` to `cps_wages_weekly`) |
| `weights` | the fixed weights come from the hours of all workers (`hours`, input `supply`) or from the `wage_sample` |
| `weight_years` | `[first, last]`, the years the weights are averaged over; null means all |
| `cell_shares` | `own`: each education group is averaged with its own shares of the cells; `common`: both sides of the gap with the same ones (D-87) |
| `max_experience` | 39 or 48; 48 adds a fifth experience group and needs `predicted` |
| `quartic_groups` | education codes that share a quartic in experience; `predicted` only |

The other keys (wage column, `college` and `high_school` codes, `weight_column`) are explained in
the YAML.

### `katz_murphy_aa`, `katz_murphy_akk`

OLS of the gap on log relative supply and a time trend, set against Acemoglu and Autor (2011,
table 8) and Autor, Katz and Kearney (table 2) (D-85).

| Setting | Meaning |
|---|---|
| `max_experience` | one value for both the gap and the supply |
| `gap` | the `college_gap` settings above |
| `supply.efficiency` | `average`: a cell's relative wage averaged over `wage_years`; `annual`: each year's own (D-84) |
| `supply.wage_years` | `[first, last]`, or null for all years; ignored by `annual` |
| `supply.college_share` | college part of each `educ_group` code; the rest counts as high school |
| `regressions` | a list: `name` (unique), `years: [first, last]`, `trend` (`linear`, `post1992`, `quadratic`, `cubic`) and optionally `published`, the paper's coefficient by term |

Experience is rounded in the marts, for every model: `cps_experience_rounding` in
`dbt/dbt_project.yml` (D-88).

To extend a run to all years, set `weight_years` and `wage_years` to null and add a regression with
the `years` you want. Each run writes `katz_murphy_estimates` and `katz_murphy_fit` (actual and fitted
gap by year); `_RUN.json` holds the elasticities `sigma_<regression>`.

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

   A variant of a model is another YAML, with its own output folder; no code changes. Name a
   Katz-Murphy variant `katz_murphy_<something>`, or its view will not include it. The
   `college_gap` view reads only the run `college_gap`.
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
   (it builds all such views, so each source behind them needs at least one run).

   Only one source table may carry a given `asset_key`, so `katz_murphy_fit` stays Parquet without
   a view. The `katz_murphy_estimates` view reads every `katz_murphy_*` folder, including that of
   a deleted run, until you remove the folder by hand.

## In Dagster

Each YAML except `*_inequality.yaml` becomes the asset `models/<run>` once the `bea_python`
location is loaded or reloaded; nothing else is needed. The `*_inequality` runs start with
`src.jobs.run_model`, because Dagster builds the marts of `cps` only. Start by hand, in this order: `dbt_build`, `models_run`
(runs every model), `dbt_model_outputs`.

## Known limits

- The silver hashes in `_MANIFEST.json` are those at export time, so run `dbt build` after any
  silver rebuild and before the model. The tables of `inequality` need
  `dbt build --select +inequality_wage_cells +inequality_labor_supply`.
- If the export succeeds and the model fails, the old results stay but their input snapshot is
  already replaced (`manifest_sha256` in `_RUN.json` no longer matches `_MANIFEST.json`).
- An output folder without `_RUN.json` is an unfinished run.
- A broken YAML in `config/models/` stops the `bea_python` location from loading.
