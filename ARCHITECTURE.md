# ARCHITECTURE.md

How econ-ge is built and the rules that keep it that way. Why each rule exists is in
`DECISIONS.md` (`D-n`); open questions are in `QUESTIONS.md`. Topic docs under `docs/`
hold the long-form detail and are linked from each section.

## Principles

1. **One-directional data flow.** raw → bronze → silver → gold → model input; model outputs
   come back for analysis. A layer reads only the layer before it; `reference/` and `config/`
   are side inputs to steps, not layers (D-23). Exception: the occupation tables in
   `silver/occupations/` combine sources and read `silver/cps/` (D-128).
2. **Business logic is infrastructure-agnostic.** `src/cleaning/` and `src/harmonization/`
   take DataFrames and configuration objects. They know nothing about paths, the
   warehouse, Dagster or `Settings`, so the same code runs in notebooks, tests, CLI jobs
   and Dagster assets (D-3).
3. **Methodology is data, not code.** Per-year and per-source behaviour lives in versioned
   YAML under `config/`, not in `if` branches. Every change to it is a methodological
   decision (D-3, D-6).
4. **Provenance is an output.** Every cleaning decision leaves a trace: `_prov_*` columns
   for row-level decisions, `StepReport`/`RunReport` for aggregate ones, and
   `CleaningContext.compute_hash()` plus `RunReport.pipeline_hash` for the methodology used.
5. **Validate at construction, not at use.** Bad config fails in
   `CleaningContext.from_config()` / `Pipeline.from_config()`, before millions of rows run.
6. **Rule of two.** Abstract only after the second real case shows the pattern.

## Data flow

```
 BEA API ─┐                                        ┌─ transforms/bea ─ silver BEA panel (parquet)
 IPUMS API┼─ extractors ─ raw ─ parsers ─ bronze ──┤
 CPS files┘  (manifest,         (schema-  (parquet,└─ cleaning ─ silver CPS (parquet)
              sha256)            checked)  by year)                     │
                                                                        ▼
                     gold: DuckDB, dbt staging → intermediate → marts (reads silver in place, D-7)
                                                                        │
                                          model input (frozen Parquet snapshot, D-22) ─ models
                                                                        │
                                                         outputs ─ back to gold for analysis
```

Layers (D-20, D-23). Each layer drops only what its row allows.

| Layer | Holds | May | May not | Grain | Code, location |
|---|---|---|---|---|---|
| raw | downloads as delivered, `_MANIFEST.yaml` with sha256 | — | change or drop anything | file | `src/extractors/`; `Settings.paths.raw` (`data/raw/`, D-23); manifest paths relative to their directory (D-29) |
| bronze | parsed, typed raw | split a file by record type | rename, recode, drop rows or columns; missing codes stay. PSID keeps only the listed columns (D-136) | source × extract × year | `src/parsers/`, `src/schemas/bronze/`; Parquet by year |
| silver | one source, cleaned and harmonized to the core contract | drop invalid/technical records and records outside the research's universe (D-92; counted in `StepReport`); row-level methodology (missing codes, topcodes, allocation, deflation, bridges, experience, crosswalks) with `_prov_*` flags; analysis samples as boolean flags | change grain, combine sources, apply an analysis sample | source record (CPS person × survey year, PSID person × wave) | `src/cleaning/` (CPS, PSID panel), `src/transforms/bea/` (BEA, D-24), `src/schemas/silver/`; Parquet |
| gold | model concepts | dbt staging (views one-to-one over silver: rename, cast), intermediate (apply sample flags, assign cells, union sources), marts (cell × year and year series) | — | cell × year, year | `dbt/models/{staging,intermediate,marts}/`, `config/gold/` → `src/gold/` → `dbt/models/generated/`; DuckDB file `data/warehouse/econ_ge.duckdb`, no load step |
| model input | the marts one model version reads, with a manifest of upstream hashes | select and export | hold any logic | as the mart | `Settings.paths.model_input` (`data/model_input/`, D-23); Parquet |
| outputs | model results | — | — | — | `Settings.paths.outputs`; read back by dbt as a source |

"Mart" names gold's dbt models, not a layer. `orchestration/` (Dagster, own venv) wraps the
pipelines as assets. `workspace.yaml` (repo root) joins two code locations: `bea_python`
(`orchestration/`) and `bea_dbt` (`dbt/dagster_defs.py`, dbt's venv); a job cannot span both.

**Silver rules (D-21, D-26, D-27).** Harmonization within a source over time and across
sources both happen in silver; sources are combined only in gold. `survey_year` and
`income_year` are separate columns; partitions follow the survey year, analysis the income
year. Source weights are carried unnormalized. Missing codes become null plus a flag, and
topcode, allocation and imputation flags are never dropped. Real wages (nominal kept beside
them) and potential experience are row-level silver variables. IPUMS ASEC is
the main CPS source; Census March and ORG files may feed silver folders of their own, not built
yet. The NBER bronze loaded now only validates IPUMS CPS (D-25, D-106).

**PSID bronze (D-134..D-138).** `src.jobs.parse_psid_bronze` reads `PSID_ROOT/raw/*.zip` and writes
`PSID_ROOT/bronze/{file}.parquet` with `_MANIFEST.yaml`. `PSID_ROOT` is an absolute path outside the
repository with no default, never replaced by `DATA_ROOT`; the job stops when it or `raw/` is
missing, so an unmounted container never gets output on an open disk. A file is rebuilt when its
archive, list, `PARSER_VERSION` or Parquet changed. The code prints only check lines, what a failed
check means and what to do (D-161, `src/parsers/psid/messages.py`), for a broken settings file the key
and the rule (D-162) and, for an unexpected error, its class and code line, never a value; only stdout
may be passed on, since a Polars panic may write its own text to stderr. Agents never run it on the
data. Rules: `docs/methodology/psid-sources.md`.

**PSID silver (D-139..D-143, D-145, D-146).** `src.jobs.build_psid_panel` reads PSID bronze and writes
`PSID_ROOT/silver/<name>/{survey_year}.parquet`, one row per person and wave, and a report in
`PSID_ROOT/reports/<name>/`; `_MANIFEST.yaml` beside silver holds the sha256 of its inputs and outputs and
the options. `--config <name>` (default `psid`) is a folder `config/cleaning/psid*/` with the options of one
research in `pipeline.yaml` (D-163, D-164), read by `src/config/psid_options.py`; every option is stated.
It has its own small pipeline, schema and table of names and codes
(`config/parsing/psid/panel.yaml`, shared by all PSID researches), shares no code path with the CPS, and writes nothing unless every
wave passes. A check that only prints a `warning` line does not stop the write: an unknown code on
education or labour supply (D-160), annual hours that disagree with their parts, spouse hours that
belong to nobody (D-175); `docs/methodology/psid-panel.md` lists them. Repair of a
person's values between waves belongs here, on all waves together before the write, not in gold
(D-146): so far age, race and years of education, in `src/cleaning/psid_repair.py`. Rules:
`docs/methodology/psid-panel.md`. Silver also holds sex, education, marital status and children of each
wave, and age, race and years of education both as reported and repaired (D-148..D-160,
`docs/methodology/psid-demographics.md`), and labour supply: annual hours, weeks, usual hours, full-time
flags, employment status and self-employment (D-165..D-175, `src/cleaning/psid_labor.py`,
`docs/methodology/psid-labour-supply.md`). The report has the shares by sex, age and
education in `demographics.csv`, the repair statuses in `repairs.csv`, the zero years of education
in `education_zeros.csv`, and hours and employment in `labor_supply.csv` and `labor_provenance.csv`.

**One config per research (D-92, D-96, D-97).** `config/cleaning/<name>/` holds the extraction
request (`extract.yaml`), the steps (`pipeline.yaml`), `source_profile.yaml` and the tables the
steps need, and builds `silver/<name>/`; `crosswalks/` (shared) and `occupations/` (settings of
the code-table and task-table jobs) are not researches. A folder whose name starts with
`psid` is a PSID research: `clean_cps_silver` refuses it, and `build_psid_panel` refuses the others (D-163).
`cps` is the Katz-Murphy research; `inequality` has
other top values (D-107). Bronze is shared, one
sample per year. A run cleans the years its request names and loads only the donors and crosswalks
its steps name.

**General silver check (D-93, D-94).** For the CPS `survey_year`, `SERIAL`, `PERNUM` and `weight` are required
(for the PSID `survey_year`, `person_id`, `weight_long` and `weight_cross`, D-143, D-145), the key is unique per year, and other schema columns are checked only if present. A description
gives a column's meaning, not its method: the method is in the config folder, copied beside silver
for every version that built a year. A rebuild warns about changed numbers (D-98).

**Column names (D-28) and the Katz-Murphy core.** Lowercase columns are harmonized project
variables with one meaning in every source; UPPERCASE columns are source codes as delivered
(`INCWAGE`, `CLASSWLY`), and the codes behind a harmonized variable stay beside it. Exception:
PSID `relation_code` is a source code whose name and codes change by wave; analysis uses `role` (D-147).
The silver of
the Katz-Murphy research, and of any source combined with it in gold, carries: `survey_year`, `income_year`, `sex`, `age`, `educ_group` with `educ_scheme` (the
grouping's name, D-79), `pexp` (potential experience),
`wage_real_wk`, `wage_real_hr`, `weight` (the source's cross-section person weight, e.g.
`ASECWT`; PSID silver carries two weights instead until gold picks one, D-140), `occ_group` (five task categories, D-113, D-116). Types, units and codes live in `src/schemas/silver/`; CPS silver
(`cps_silver.py`) carries all of these.

**Provenance chain (D-27).** raw sha256 in `_MANIFEST.yaml` → bronze → silver
`context_hash` and `pipeline_hash` → model-input `_MANIFEST.json` (these hashes, the SQL of the
warehouse views, sha256 of each file; not dbt `manifest.json`, D-75) → `_RUN.json` of the model run.
The manifest names only the staging and intermediate views reached from the exported marts through
`ref()` in the `.sql` files, and the hashes of the silver folders those views read (D-105). A table
older than its `.sql` file is not detected.

**Models (D-74, D-76..D-78, D-80..D-87).** A model is pure functions in `src/models/` that import
nothing else from `src`: Polars frames and parameters in, result tables and diagnostics out. The
connector in `src/pipelines/` runs it from `config/models/<run>.yaml` on a snapshot in
`model_input/<run>/` and writes Parquet to `outputs/models/<run>/`; a new run overwrites both. It
stops when a `*_scheme` column of an input does not hold the value the YAML names under `schemes`.
dbt reads results back through views tagged `model_outputs`, which the normal build excludes.
Dagster runs `cps` only: one asset per YAML except `*_inequality.yaml`, started by hand:
`dbt_build`, `models_run`, then `dbt_model_outputs`.
`college_gap` joins its college codes at fixed shares of hours, each education
group with its own (D-81, D-87). Methodological variants of a model (how cell wages are computed,
weights, experience limit, periods) are settings in its YAML, and a published number is stored
beside the estimate it is compared with (D-82, D-84, D-85). Adding a model and known limits:
`docs/models.md`.

Detail: extraction — `docs/ipums_cps_extraction.md`, `docs/ep67_extraction_refactoring_pr.md`;
parsing — `docs/ipums_cps_parsing.md`, `docs/ipums_bronze_cli.md`; BEA silver —
`docs/methodology/bea-capital.md`; storage choice — `docs/instructions/postgres_vs_duckdb.md`.

## Repository layout

| Path | Role |
|---|---|
| `src/config/` | `settings.py` (`Settings`, env-driven infrastructure), `sources.py` (fixed source constants: tables, sample window, reference year), `parsing.py`, `psid_parsing.py` (the PSID variable list), `psid_panel.py` (PSID names, samples, roles, demographic and labour variables by wave), `psid_options.py` (the options of a PSID research) |
| `src/extractors/` | download and cache raw data; `base.py`, `manifest.py`, one subpackage per source |
| `src/parsers/` | raw → bronze per source; `cps/dictionary_lookup.py` resolves code meanings from saved dictionaries; `psid/messages.py` holds the text of the PSID jobs' failed checks and errors |
| `src/schemas/` | bronze and silver column contracts |
| `src/cleaning/` | CPS cleaning layer: `base.py` (`Step`, `Pipeline`, reports), `context.py` (`CleaningContext`), `steps/`, `custom_functions.py`, `functions/` (a research's own functions, D-95), `pre1976.py` (donor-based bridges), `wages.py` (annual wage from components, wage rates, rate topcode and bottom-code flags); `psid_panel.py`, `psid_demographics.py`, `psid_labor.py`, `psid_repair.py` and `psid_reports.py` are outside that layer: PSID person × wave rows from bronze, their demographics and labour supply, the repair between waves and report shares |
| `src/harmonization/` | `cps_tables.py` only: transcribed constants, the transcription source for `config/cleaning/cps/*.yaml` (not `deflators/gdp_pce.yaml`, D-65); no cleaning logic (D-17) |
| `src/transforms/bea/` | BEA capital services, rental prices, deflators, diagnostics |
| `src/transforms/occupations/` | occupation code tables, Technical Paper 59 extraction, silver diagnostics, task, entry-requirement and distance measures with their checks |
| `src/input_output/` | the IO boundary: csv, parquet |
| `src/pipelines/` | stage orchestration in plain Python (`psid_bronze_pipeline.py`, `psid_panel_pipeline.py`, `cps_swap_pipeline.py`, `cps_silver_pipeline.py`, `model_input_pipeline.py`, `model_pipeline.py`, `gold_tables_pipeline.py`, `tp59_pipeline.py`, `occupation_crosswalk_pipeline.py`, `occupation_report_pipeline.py`, `occupation_tasks_pipeline.py`, `occupation_entry_pipeline.py`, `occupation_task_report_pipeline.py`) |
| `src/gold/` | tables of `config/gold/`: YAML content in, a plain SELECT out; knows nothing of dbt (D-103) |
| `src/models/` | models as pure functions (D-74) |
| `src/jobs/` | thin `click` CLIs over pipelines (`uv run python -m src.jobs.<name>`) |
| `config/cleaning/<name>/` | one research (D-92): `extract.yaml`, `pipeline.yaml`, `source_profile.yaml` and, if its steps need them, `topcode/`, `deflators/`, `allocation/`; `crosswalks/` is shared; `occupations/` holds the settings of the code-table and task-table jobs, not a research; `psid*/` is a PSID research with only `pipeline.yaml` (D-163) |
| `config/parsing/<source>/` | the bronze column contract; `psid/panel.yaml` is the PSID silver table of names and codes, shared by all PSID researches |
| `config/gold/` | one YAML per research: its gold tables (D-100) |
| `config/models/` | one YAML per model run: function, input marts, parameters |
| `dbt/`, `orchestration/` | separate environments (CLAUDE.md, «Environments») |
| `dbt/macros/` | SQL shared by `cps` and `inequality`: the CPS wage sample, the columns-in-every-year check |
| `dbt/models/generated/`, `dbt/tests/generated/` | written from `config/gold/` by `src.jobs.build_gold_models`, committed, never edited by hand (D-103); the second exists only when a research has generated staging |
| `aa_clean/` | legacy Stata reference implementation (AKK/KM cleaning, 1962–2009); read-only, see `docs/aa_clean_cleaning_procedures.md` |
| `notebooks/` | local exploration, gitignored for now (D-15); `nbstripout` strips outputs if tracked |
| `data/` | gitignored at every depth |

## Configuration: three kinds, kept apart

- **`Settings`** (`src/config/settings.py`): paths, API keys. Changes freely,
  never affects results.
- **`CleaningContext`** (`src/cleaning/context.py`): methodology, built once from
  `config/cleaning/<name>/` and immutable by convention: never mutate it after
  `from_config` (D-16). Its `compute_hash()` identifies the methodology of a run.
- **`src/config/sources.py`**: fixed source parameters (sample window `YEAR_START`…`YEAR_END`,
  `REF_YEAR`).

`Settings` and `CleaningContext` never import each other. They meet only in a
`pipelines/`/`jobs/` caller or a Dagster asset, which reads paths from `Settings` and passes
them to `CleaningContext.from_config(...)` (D-3).

## Cleaning layer (CPS)

Full spec: `docs/instructions/cleaning_architecture.md`. The method (who is kept, how each variable is
defined, which years and thresholds) is in [docs/methodology/](docs/methodology/README.md), and
[rule-index.md](docs/methodology/rule-index.md) leads from a step to its rule. Here is how the steps work
(D-130).

- **Hybrid design (D-5).** Each methodological decision is a `Step` class with `name`,
  `required_columns`, `produced_columns`, `is_idempotent` and
  `apply(df, context) -> (df, StepReport)`. Inside a step, plain Polars expressions; no
  custom atomic layer, no sklearn-style `fit`/`transform`.
- **Assembly from YAML.** `Pipeline.from_config(path, STEP_BUILDERS)` builds the step list
  from `config/cleaning/<name>/pipeline.yaml`. `STEP_BUILDERS`
  (`src/cleaning/steps/registry.py`) is an explicit whitelist. One-off logic goes through
  `type: FunctionStep` with a dotted `function:` path into `custom_functions.py` or
  `src/cleaning/functions/` — an import path, not a DSL. A function over columns gets its
  columns from `inputs` and `output` in YAML (D-95).
- **Current steps:** `BandFilter`, `MembershipFilter`, `TopcodeCapStep`, `TopcodeAdjuster`,
  `DeflatorMergeStep`, `DerivedWeightsStep`, `AllocationFlag`, `MembershipFlag`
  (`absent_column="null"` gives a null flag with a warning when the column is missing),
  `CrosswalkMap` (optional `key_columns` match the code and those columns together;
  `table_code_column` and `table_value_column` name the table's columns; rows outside `year_range`
  keep the existing value),
  `RangeCheck`, `BandFlag`, `FunctionStep`. A phase "without new steps"
  may add `custom_functions.py` functions and optional step parameters, not `Step`
  classes (D-31).
- **CPS rows.** Silver drops only rows outside the universe
  ([rules](docs/methodology/cps-sample-and-weights.md)); everything else is a flag for gold (D-20).
- **CPS silver columns (D-32, D-33, D-35).** Core `survey_year`, `income_year`, `sex`
  (`Int8` 1/2, else null + flag), `age`, `weight`, `educ_group`, `educ_scheme`, `pexp`, `wage_real_wk`, `wage_real_hr`; derived columns lowercase; bronze
  UPPERCASE columns pass through unchanged, except those equal to a core name
  case-insensitively, which take `_SRC` (`AGE_SRC`, `SEX_SRC`; DuckDB is case-insensitive,
  D-36). Staging is `select *`, so source codes stay UPPERCASE there (D-99); later dbt models name columns in lowercase (D-37). Topcode steps write `wage_annual_nom` and `age` beside the source, with a Boolean `_prov_{step}_hit`.
- **CPS silver run (D-34, D-92).** One apply per survey-year bronze file, for the years of
  `extract.yaml`, into `silver/<name>/{survey_year}.parquet`
  (`uv run python -m src.jobs.clean_cps_silver [--config cps] [--year N]`; the Dagster asset
  `cps_silver`, job `cps_silver_refresh`, builds `cps`). Beside the data: `_RUN_REPORT.json`
  (hashes, bronze sha256, StepReports, the config copy and the `changes` of the last rebuild; one
  record per year, merged in as each file is written, D-38), `_config/<hashes>/` (D-94) and
  `cps_silver_columns.json`.
- **2014 weights in another research.** `ASECWT` counts the 2014 population twice; a config that
  does not use `split_sample_weight` (D-71) gets doubled weights, and no check notices.
- **CPS wage-sample flags.** `MembershipFlag` writes `wage_worker`, `self_employed` and
  `government_worker`, with a warning for a code in no list; `AllocationFlag` writes
  `_prov_wage_allocation_allocated`. The code sets are in `config/cleaning/cps/allocation/*.yaml`
  (`CleaningContext.allocation`, keyed by file stem). `aa_clean/` is the only porting source (D-43).
- **CPS wages.** `TopcodeAdjuster` adjusts each source variable by the tables in
  `config/cleaning/<name>/topcode/`, `wage_annual_from_components` adds the components,
  `DeflatorMergeStep` gives real values and raises for an uncovered year. Rules:
  [cps-wages.md](docs/methodology/cps-wages.md),
  [cps-top-values.md](docs/methodology/cps-top-values.md).
- **Top values of `inequality`.** The steps mark a hit first and replace it later: `*_topcode_mark`, then
  `census_swap` and `pareto_tail`. Rules:
  [cps-top-values.md](docs/methodology/cps-top-values.md#inequality).
- **Swap values and Pareto tails.** `uv run python -m src.jobs.parse_cps_swap` parses the Census
  swap archive, put by hand into `raw/cps/supplementals/`, into `bronze/cps/swap/{year}.parquet`
  (1994–2010). The `FunctionStep` `census_swap` (`functions/top_values.py`) joins them on `HSEQ` and
  `PERNUM` and raises when the hits of a year without a value exceed `max_unmatched_share`. A step
  with a `swap_key` gets all swap years in `CleaningContext.donors` for every year, so their sha256
  is part of `context_hash`; a missing year raises. The step `pareto_tail` runs after it and fits
  the `tails` of `pipeline.yaml`: each has a `name` and, optionally, `srcearn` (`wage` or
  `not_wage` rows) and `alpha_from` (the tail whose alpha it takes).
- **CPS education.** `CrosswalkMap` step `education_bridge` maps `EDUC` to `educ_group` (`Int8`) through
  the crosswalk chosen by `crosswalk_key` in `pipeline.yaml` and writes that key to `educ_scheme`; the
  CSV defines the codes, the schema and dbt check only `>= 1`. Rules:
  [cps-education-experience.md](docs/methodology/cps-education-experience.md).
- **CPS occupation (D-112, D-113, D-116..D-119, D-121..D-123).** `src.jobs.build_occupation_crosswalk`
  writes `cps_occ1990dd.csv` (code by survey-year range to `occ1990dd`, with ambiguity flags) and
  `occ1990dd_group.csv` into `config/cleaning/crosswalks/` from `data/raw/occupations/`, CPS bronze
  and `data/reference/occupations/`. Both are gitignored (D-121), so the job runs before the silver
  run. `CrosswalkMap` steps write `occ1990dd`, `occ_group` (1962–67 from the committed coarse
  tables) and `occ_ambiguous`, each also as `_ly` from `OCCLY`; `functions/occupation.py` writes
  `occ_class`. `src.jobs.report_occupations` writes diagnostics of silver to
  `outputs/occupations/<name>/`. Inputs: `config/cleaning/crosswalks/README.md`; rules:
  [occupations.md](docs/methodology/occupations.md).
- **Occupational tasks (D-114, D-124 to D-128).** `src.jobs.build_occupation_tasks` writes four side
  tables to `silver/occupations/`, keyed to `occ1990dd`: `occ1990dd_tasks`,
  `occ1990dd_task_distance`, `occ1990dd_entry` and `occ1990dd_knowledge_distance`; no silver
  research reads them. It reads the `cps` silver of 1968–2025, so it runs after it.
  `src.jobs.report_occupation_tasks` then writes their correlations with other sources to
  `outputs/occupations/tasks/correlations.csv`. Settings: `config/cleaning/occupations/tasks.yaml`;
  inputs, columns and licences: the README beside it. Rules:
  [occupations.md](docs/methodology/occupations.md).
- **CPS gold marts.** `int_cps_wage_sample` flags the weekly, hourly and labour samples and assigns the
  `pexp` cells; `cps_wages_weekly`, `cps_wages_hourly` and `cps_labor_supply` aggregate them;
  `cps_wage_cells` holds the regression cells. The sample choices are `vars` in `dbt/dbt_project.yml`,
  and an unknown value fails the build. `inequality` shares the sample through the macro
  `cps_wage_sample`, and its tables come from `config/gold/inequality.yaml`. These models use only
  `config`, `ref`, `var` and project macros, because pytest runs their SQL in in-memory DuckDB. Rules:
  [cps-gold-tables.md](docs/methodology/cps-gold-tables.md).
- **`inequality` is built by name.** A plain `dbt build` (`dbt/selectors.yml`) and Dagster
  (`dbt/dagster_defs.py`) leave out `stg_inequality` and everything after it;
  `dbt build --select +inequality_wage_cells +inequality_labor_supply` builds it.
- **Provenance columns:** `_prov_{step_name}_{aspect}`; each step's docstring documents the
  columns it produces, their values and meaning. The silver schema accepts them.
- **Statistical fits** come from the DataFrame itself when the switch is a structural fact
  about the source, or from donors the pipeline passes into `CleaningContext.donors` (D-53),
  never from committed tables. A fitted method is a `FunctionStep` function, one per option,
  that fits and applies in one call; simple rules are generic steps.
- **CPS labour supply.** `RangeCheck` writes `usual_hours` and `weeks_worked` (bands in `pipeline.yaml`),
  `BandFlag` and `MembershipFlag` the flags. `nilf` and `full_time_self` come first, because the hours
  bridge regresses on them, and a missing `FULLPART` raises (`absent_column: error`). Before 1976
  `bridge_weeks_aa_cell_means` and `impute_hours_aa_regression` (`src/cleaning/pre1976.py`, re-exported
  from `custom_functions.py`) impute weeks and hours and write `_prov_weeks_bridge_imputed` and
  `_prov_hours_bridge_imputed`; `full_time` is null where hours are imputed (`BandFlag.null_where`).
  Rules: [cps-labour-supply.md](docs/methodology/cps-labour-supply.md).
- **CPS pre-1976 donors (D-53, D-56).** The runner cleans years from 1976 first; each earlier
  year gets a `CleaningContext` with `donors={"cps_1976_78": DonorFrame}` (silver 1976–78
  reduced to the columns the bridges read, plus the files' sha256). It raises, with the
  command to run, if a donor year is missing or its record in `_RUN_REPORT.json` differs in
  `pipeline_hash`, `context_hash` without these donors or `bronze_sha256`; `--with-donors` rebuilds
  1976–78 in the same run. Fits are reported through `FunctionResult` and `StepReport.fits`
  and written to `silver/<name>/_PRE1976_FITS.json` (pre-1976 years only).
- **Pipeline hash (D-18).** `Pipeline.compute_hash()` hashes each step's class, name and
  parameters in order, however the pipeline was built, and runs before the first step, so
  `RunReport.pipeline_hash` is always a `str`. A `FunctionStep` adds the sha256 of its
  function's module file and its `functools.partial` arguments, and raises `ValueError`
  without a source file. Step `apply()` code and modules a function imports are outside the
  hash.
- **Null `YEAR` (D-19)** is an input fault: `TopcodeAdjuster`, `DeflatorMergeStep`, `AllocationFlag`, `RangeCheck` and `CrosswalkMap` raise
  `ValueError` whatever `uncovered_years` says.
- **Known gaps:** `QUESTIONS.md` (`RACE` 999 as missing or other, Q-9). The CPS silver run needs `INCLONGJ`, `OINCWAGE`,
  `SRCEARN` in every bronze year, and that of `inequality` also `HSEQ`. The CPI table lacks income year 1962 and the years after 2008;
  no mart reads it (`BACKLOG.md`).

## Gold tables from YAML (D-100..D-104)

`config/gold/<name>.yaml` names a `silver` folder and `tables`; each table is a dbt model of that
name in schema `marts`. A table has `cells`, `blocks` and, optionally, `source` and `rows_from`. A
block has a `weight`, `include`/`exclude` flags and statistics from a closed list, without
formulas:

| Key of a block | Output column |
|---|---|
| `mean: [c]` | `c_mean` |
| `mean_log: [c]` | `ln_c_mean` |
| `total: true` | `<block>_total`, the sum of the weights; without it, `weight_sum_<block>` |
| always | `n_obs_<block>` |

- Silver marks, gold selects and aggregates records, the model compares cells (D-101, D-102).
  What does not fit, such as a flag against a mean over several years, stays SQL in gold.
- Flags must be Boolean. `include` needs true, `exclude` drops only true, so a null flag fails the
  first and passes the second.
- A null cell fails the build; a null value or a null or zero weight takes the row out of its whole
  block. A cell appears if any block has a row, or only if the `rows_from` block has one (D-104).
- `uv run python -m src.jobs.build_gold_models` writes the SQL and its tests; a unit test fails
  when the committed files are out of date (D-103).
- A table without `source` reads a generated view `stg_<silver>` over the dbt source
  `silver_research` (`silver/<silver>/*.parquet`); a hand-written model of that name is read by
  naming it in `source`, otherwise the job stops. A table that reads the generated staging of
  another silver is refused.
- A column absent from a year's silver file is an error (D-101). For generated staging the test
  `dbt/tests/generated/stg_<silver>_columns_every_year.sql` checks this and that the flags are
  Boolean; the hand-written `dbt/tests/singular/{cps,inequality}_silver_columns_every_year.sql`
  check only that the columns are present.

## BEA silver

`src/transforms/bea/` builds the yearly BEA silver panel in pandas: asset dimension and wide
matrices, investment deflators, real net stock, internal rate of return, rental prices,
Tornqvist capital services, output value. `diagnostics.run_sanity_checks` can log consistency checks, but nothing calls it.
Method: [bea-capital.md](docs/methodology/bea-capital.md).

**Exception to the layer rules (D-24).** The panel aggregates asset lines into IT and non-IT
buckets (a change of grain), and the BEA bronze parser drops years outside
`YEAR_START`…`YEAR_END`, renames `TimePeriod` to `Year` and keeps four columns. Both stay
until the model-specification phase decides the capital concepts.

## Conventions

- **Polars for new cleaning-layer code**; existing BEA/parser/schema code stays pandas (D-2).
- `structlog.get_logger(__name__)` for logging; stdlib `logging` only in `src/utils/logging.py`.
- Filesystem paths only via `Settings.paths`; PSID paths via `Settings.psid`.
- Imports of project code start with `src.`, monkeypatch targets too; every package has an
  `__init__.py` (D-14).
- Lint/type/format through pre-commit (`.pre-commit-config.yaml`): ruff, ruff-format,
  mypy on `src/`, sqlfluff on `dbt/models/` (not `generated/`; `dbt/macros/` is not linted),
  detect-secrets, nbstripout.
  `gate.sh` also runs Pyright on changed files in `src/` and `tests/`.
- Naming is deliberately inconsistent (`econ-model` / `src` / `econ-ge` / `econ_ge`, D-8).

## Testing

- `tests/unit/<package>/` mirrors `src/`; synthetic DataFrames, no network, no warehouse,
  no real data under `data/`. `gate.sh` runs `tests/unit`
  in 4 processes (`pytest-xdist`), so a test must not depend on another one or on a shared path.
- A test pins the written rule (methodology, a paper, the legacy `aa_clean/` code), with
  expected values worked out by hand — never copied from the code's output.
- `tests/unit/psid/` holds the PSID parser and job tests: its fixture points `PSID_ROOT` to a temporary folder.
  The `PsidPaths` tests in `tests/unit/config/` set the variable themselves.
- `tests/unit/dbt/` runs dbt model and singular test SQL in in-memory DuckDB, without dbt.
- `tests/unit/agent_tools/` covers the agent scripts in `.claude/scripts/`.

## Deliberately simple (do not over-build)

- No step-level parallelism (Polars parallelises internally).
- No before/after diffing between steps; a rebuild compares only rows, null shares and means of a
  year's file (D-98).
- No generic multi-source cleaning framework until a second source (PSID) needs it.
- No `git_commit` in `RunReport`; code/config versioning is left to future MLflow work.
- No formulas, thresholds or branches in `config/gold/`: a table that needs them is SQL (D-100).
- `src/cleaning/expressions.py` is created only when the first duplicated expression appears.
