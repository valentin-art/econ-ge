# ARCHITECTURE.md

How econ-ge is built and the rules that keep it that way. Why each rule exists is in
`DECISIONS.md` (`D-n`); open questions are in `QUESTIONS.md`. Topic docs under `docs/`
hold the long-form detail and are linked from each section.

## Principles

1. **One-directional data flow.** external → bronze → silver → warehouse → dbt marts →
   model input; model outputs come back for analysis. A stage reads only the stage before it.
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
 BEA API ─┐                          ┌─ features/bea ─ silver BEA panel (parquet)
 IPUMS API┼─ extractors ─ external ─ parsers ─ bronze (parquet, by year) ─┤
 CPS files┘   (manifest,            (schema-                               └─ cleaning ─ silver CPS (parquet)
               cache, coverage)      validated)                                  │
                                                                                 ▼
                                    DuckDB warehouse (dbt reads silver in place, D-7)
                                                                                 │
                                                       dbt staging → marts ─ model input
```

| Stage | Code | Format / location |
|---|---|---|
| external | `src/extractors/{bea,cps,ipums}/`, `src/extractors/manifest.py` | raw downloads under `Settings.paths.external`, with a JSON manifest per collection |
| bronze | `src/parsers/{bea,cps,ipums}/`, `src/schemas/bronze/` | Parquet by year; patito models (BEA) or shape checks (IPUMS, whose columns vary by extract) |
| silver | `src/cleaning/` (CPS, Polars), `src/features/bea/` (pandas), `src/schemas/silver/` | Parquet |
| warehouse | `dbt/models/sources.yml` (`read_parquet` on silver), `Settings.paths.duckdb_path` | DuckDB file `data/warehouse/econ_ge.duckdb`; no load step |
| marts | `dbt/models/{staging,marts}/` | dbt models (own venv, Python 3.10) |
| orchestration | `orchestration/` (Dagster, own venv) | assets wrap pipelines |

Detail: extraction — `docs/ipums_cps_extraction.md`, `docs/ep67_extraction_refactoring_pr.md`;
parsing — `docs/ipums_cps_parsing.md`, `docs/ipums_bronze_cli.md`; BEA silver —
`docs/bea_silver_derivations.md`; storage choice — `docs/instructions/postgres_vs_duckdb.md`.

## Repository layout

| Path | Role |
|---|---|
| `src/config/` | `settings.py` (`Settings`, env-driven infrastructure), `sources.py` (fixed source constants: tables, sample window, reference year), `parsing.py` |
| `src/extractors/` | download and cache raw data; `base.py`, `manifest.py`, one subpackage per source |
| `src/parsers/` | raw → bronze per source; `cps/dictionary_lookup.py` resolves code meanings from saved dictionaries |
| `src/schemas/` | bronze and silver column contracts |
| `src/cleaning/` | CPS cleaning layer: `base.py` (`Step`, `Pipeline`, reports), `context.py` (`CleaningContext`), `steps/`, `custom_functions.py` |
| `src/harmonization/` | `cps_tables.py` only: transcribed constants, the transcription source for `config/cleaning/cps/*.yaml`; no cleaning logic (D-17) |
| `src/features/bea/` | BEA capital services, rental prices, deflators, diagnostics |
| `src/input_output/` | the IO boundary: csv, parquet |
| `src/pipelines/` | stage orchestration in plain Python |
| `src/jobs/` | thin `click` CLIs over pipelines (`uv run python -m src.jobs.<name>`) |
| `config/cleaning/<source>/`, `config/parsing/<source>/` | versioned methodology YAML (`pipeline.yaml`, `source_profile.yaml`, `topcode/`, `deflators/`) |
| `dbt/`, `orchestration/` | separate environments (CLAUDE.md, «Environments») |
| `aa_clean/` | legacy Stata reference implementation (AKK/KM cleaning, 1962–2009); read-only, see `docs/aa_clean_cleaning_procedures.md` |
| `notebooks/` | local exploration, gitignored for now (D-15); `nbstripout` strips outputs if tracked |
| `data/` | gitignored at every depth |

## Configuration: three kinds, kept apart

- **`Settings`** (`src/config/settings.py`): paths, API keys. Changes freely,
  never affects results.
- **`CleaningContext`** (`src/cleaning/context.py`): methodology, built once from
  `config/cleaning/<source>/` and immutable by convention: never mutate it after
  `from_config` (D-16). Its `compute_hash()` identifies the methodology of a run.
- **`src/config/sources.py`**: fixed source parameters (sample window `YEAR_START`…`YEAR_END`,
  `REF_YEAR`).

`Settings` and `CleaningContext` never import each other. They meet only in a
`pipelines/`/`jobs/` caller or a Dagster asset, which reads paths from `Settings` and passes
them to `CleaningContext.from_config(...)` (D-3).

## Cleaning layer (CPS)

Full spec: `docs/instructions/cleaning_architecture.md`.

- **Hybrid design (D-5).** Each methodological decision is a `Step` class with `name`,
  `required_columns`, `produced_columns`, `is_idempotent` and
  `apply(df, context) -> (df, StepReport)`. Inside a step, plain Polars expressions; no
  custom atomic layer, no sklearn-style `fit`/`transform`.
- **Assembly from YAML.** `Pipeline.from_config(path, STEP_BUILDERS)` builds the step list
  from `config/cleaning/<source>/pipeline.yaml`. `STEP_BUILDERS`
  (`src/cleaning/steps/registry.py`) is an explicit whitelist. One-off logic goes through
  `type: FunctionStep` with a dotted `function:` path into `custom_functions.py` — an import
  path, not a DSL.
- **Current steps:** `BandFilter`, `MembershipFilter`, `TopcodeCapStep`, `TopcodeAdjuster`,
  `DeflatorMergeStep`, `DerivedWeightsStep`, `FunctionStep`.
- **Provenance columns:** `_prov_{step_name}_{aspect}`; each step's docstring documents the
  columns it produces, their values and meaning. The silver schema accepts them.
- **Statistical fits from the DataFrame itself** are allowed when the switch is a
  structural fact about the source, not a tunable policy (e.g. `bridge_weeks_pre_1976`).
- **Pipeline hash (D-18).** `Pipeline.compute_hash()` hashes each step's class, name and
  parameters in order, however the pipeline was built, and runs before the first step, so
  `RunReport.pipeline_hash` is always a `str`. A `FunctionStep` adds the sha256 of its
  function's module file and its `functools.partial` arguments, and raises `ValueError`
  without a source file. Step `apply()` code and modules a function imports are outside the
  hash.
- **Null `YEAR` (D-19)** is an input fault: `TopcodeAdjuster` and `DeflatorMergeStep` raise
  `ValueError` whatever `uncovered_years` says.
- **Known gaps:** `QUESTIONS.md` (CPS sample filter, topcode multiplier for IPUMS `INCWAGE`,
  pre-1976 weeks bridge, legacy porting source: Q-6..Q-9).

## BEA features

`src/features/bea/` builds the yearly BEA silver panel in pandas: asset dimension and wide
matrices, investment deflators, real net stock, internal rate of return, rental prices,
Tornqvist capital services, output value; `diagnostics.run_sanity_checks` logs consistency
checks. Derivations: `docs/bea_silver_derivations.md`.

## Conventions

- **Polars for new cleaning-layer code**; existing BEA/parser/schema code stays pandas (D-2).
- `structlog.get_logger(__name__)` for logging; stdlib `logging` only in `src/utils/logging.py`.
- Filesystem paths only via `Settings.paths`.
- Imports of project code start with `src.`, monkeypatch targets too; every package has an
  `__init__.py` (D-14).
- Lint/type/format only through pre-commit (`.pre-commit-config.yaml`): ruff, ruff-format,
  mypy on `src/`, sqlfluff on `dbt/models/`, detect-secrets, nbstripout.
- Naming is deliberately inconsistent (`econ-model` / `src` / `econ-ge` / `econ_ge`, D-8).

## Testing

- `tests/unit/<package>/` mirrors `src/`; synthetic DataFrames, no network, no warehouse,
  no real data under `data/`. `gate.sh` runs `tests/unit`.
- A test pins the written rule (methodology, a paper, the legacy `aa_clean/` code), with
  expected values worked out by hand — never copied from the code's output.
- `tests/unit/cleaning/test_context.py::test_wage_topcode_has_no_unexplained_threshold_collapse`
  fails on purpose (the MAXWG anomaly 1996–2002, documented in
  `config/cleaning/cps/topcode/wage.yaml`); do not "fix" it by weakening the test. It is
  listed in `KNOWN_FAILING` (`.claude/run-phase.env`).
- `tests/unit/agent_tools/` covers the agent scripts in `.claude/scripts/`.

## Deliberately simple (do not over-build)

- No step-level parallelism (Polars parallelises internally).
- No automatic before/after DataFrame diffing; `n_in`/`n_out`/drop reasons cover it.
- No generic multi-source cleaning framework until a second source (PSID) needs it.
- No `git_commit` in `RunReport`; code/config versioning is left to future MLflow work.
- `src/cleaning/expressions.py` is created only when the first duplicated expression appears.
