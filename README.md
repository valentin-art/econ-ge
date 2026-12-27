# General equilibrium model

## Purpose:
To implement full modeling pipeline for a research project. The central part is a macroeconomic model that aims to replicate and analyse evolution in occupational choice of individual workers under technological progress observed in last 60 years.

## Model
Classical macroeconomic model featured by occupational choice of heterogenous workers that is calibrated using a comination of multiple statistical, ML, and optimization techniques.

## Data
Macroeconomic sources:
 - BEA: helps to measure evolution of technological progress, capital and labor prices
 - CPI: inflation

Microeconoic resources:
 - US CENSUS: cross-sectional data containing millions of individual oservations over multiple decades
 - CPS (March extract): cross-sectional data with reach demographic information
 - CPS (May rotating groups): cross-sectional data with reach earnings information
 - CPS (Monthly basic): potentially, helps to make a link between March and May extracts

## Data pipeline
1. Collection
2. Extraction (data validation and storage in structured format)
3. Unification (cleaning, crosswalks, matching, and re-weighting)
4. Normalization and loading to a database as ground truth.
5. Aggregation and transformation for straingtforward analytics in data marts.
6. Transormed data is used as input to the model.
7. Outcomes of the model are stored for further analytics.

## Working on a new model
For CPS ASEC data; another source needs its own extractor and parser first.

1. Data and cleaning: `config/cleaning/<name>/` (`extract.yaml`, `pipeline.yaml`). Silver holds
   variables, weights and yes/no flags.
2. Tables: `config/gold/<name>.yaml`. Gold selects by the flags and aggregates people into cells.
   A table that needs a formula or a condition stays a dbt model in SQL.

   ```yaml
   silver: health                # the folder silver/health/
   tables:
     visits_by_region:
       cells: [region, year]     # one row per combination
       blocks:
         insured:                # one sample with its weight
           include: [insured]    # keep rows where the flag is true
           exclude: [proxy]      # drop rows where the flag is true
           weight: pwt
           mean: [visits]        # also mean_log; `total: true` for the sum of the weights
   ```

   `uv run python -m src.jobs.build_gold_models` turns the file into dbt models and tests; then run
   `dbt build`. The table has `visits_mean`, `n_obs_insured` and `weight_sum_insured`. Flags must be
   yes/no columns, not codes.
3. Model: a function in `src/models/`. It works with the finished cells.
4. Run: `config/models/<run>.yaml` names the function, its input tables and parameters.

The commands are in `CLAUDE.md`; the reasons for this split are D-100 to D-105 in `DECISIONS.md`.

## Tools required
- Warehouse: DuckDB (silver Parquet read in place by dbt)
- Data transformation: Python/polars
- Pipeline management: dbt
- Orchestration: Dagster
- ML modeling for occupational choice: scikit-learn, PySpark
- GE model optimization: scipy, PySpark
- Other analytics: R
- Reporting: LateX, Quardo.

## Project setup
 - Secrets: copy `.env.example` to `.env` and put in your own BEA and IPUMS keys and `DATA_ROOT` (see `CLAUDE.md`, «Setup»)
 - No database server: dbt builds the marts in a DuckDB file; dbt and Dagster run from
   their own virtual environments (`dbt/`, `orchestration/`)
 - VS code preparation (useful plugins)

## Documentation
 - `ARCHITECTURE.md` — how the system is built; `DECISIONS.md` — why
 - `implementation-plan.md`, `TICKETS.md` — the order of work; `QUESTIONS.md` — open questions
 - `docs/` — `methodology/`: how the data are cleaned; topic docs (extraction, parsing, legacy `aa_clean/`)
