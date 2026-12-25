# TICKETS.md

Tickets of the open phases of `implementation-plan.md`. A closed phase moves to
`docs/tickets/EP-n.md`. Mark the checkboxes as work lands; the file is committed with the
phase (D-12).

Ticket format:

```markdown
- [ ] **n.M** *(S | M | L)* Title.
      Files: ...
      Rules:
      - ...
      Tests: ...
      Methodology: unchanged | updated: <config/... files, with the D-n that allows it>
```

After the work: **Done (YYYY-MM-DD):** what was done, assumptions, the hand mutations.

---

## Phase EP-85 — Model layer

Commit prefix: `EP-85`. Tests: written by the agent (`TESTS=agent`).

Decisions: D-74 (model contract, `college_gap`), D-75 (snapshot manifest), D-76 (overwrite),
D-77 (read-back through dbt), D-78 (Dagster assets).

- [x] **85.0** *(S)* Decisions, the ticket list, `config/models/` watched by `diff_check.py`.
      Files: .claude/scripts/diff_check.py, tests/unit/agent_tools/test_agent_tools.py, documents
      Methodology: unchanged
      **Done (2026-12-25):** by the orchestrator. Mutation: `models` out of `WATCHED` failed `test_protected_and_watched_files_are_listed`.

- [x] **85.1** *(M, ~200 lines)* Connector: run a model from a YAML file and a snapshot.
      Files: src/models/__init__.py (the contract as docstring), src/pipelines/model_pipeline.py, tests/unit/models/test_isolation.py, tests/unit/pipelines/test_model_pipeline.py, a fixture model under tests/
      Rules:
      - `load_model_spec(path)` returns a frozen `ModelSpec` (`run_name` = file stem, `function`, `inputs` alias → mart, `params`). `ValueError` for an unknown or missing key, a function outside `src.models.`, or params that do not fit the signature (unknown name, missing required).
      - A model is `run(data: Mapping[str, pl.DataFrame], *, <params>) -> tuple[dict[str, pl.DataFrame], dict[str, float]]`: result tables and diagnostics. No base class, no registry.
      - `run_model(spec, input_dir, out_dir)` reads `<mart>.parquet` and passes frames by alias. Before running, each file must match its sha256 in `_MANIFEST.json`; a changed or missing file raises.
      - Results: one Parquet per table with a constant first column `run_name`. A table that already has `run_name`, or a non-DataFrame, raises. Nothing is written if the model fails; Parquet left by an earlier run is removed on success.
      - `_RUN.json`: run name, function, module sha256, YAML sha256, params, manifest sha256, rows and sha256 per table, diagnostics, start and finish times, Python and Polars versions.
      Tests: fixture model y = 2x, x = [1, 2] gives [2, 4] and `run_name` in both rows; one changed byte in the input raises; tables {a, b} then {a} leave only `a.parquet`; an AST check that files in `src/models/` import no other `src.*`, `duckdb` or `dagster`.
      Methodology: unchanged
      **Done (2026-12-25):** as written. All three YAML keys are required (`params: {}` for a model without parameters). `ModelSpec` also carries the resolved function and the YAML's sha256; `run_model` returns the `_RUN.json` record. Writing is not atomic: a crash while writing can leave a mixed folder, but `_RUN.json` is written last.
      Mutations: the sha256 comparison, the removal of old Parquet, the `run_name` check, the signature check and the unknown-key check each taken out; each failed its test in `test_model_pipeline.py`.

- [x] **85.2** *(M, ~150 lines)* Export marts to a model-input snapshot.
      Files: src/pipelines/model_input_pipeline.py, tests/unit/pipelines/test_model_input_pipeline.py
      Rules:
      - `export_model_input(marts, *, duckdb_path, silver_dir, out_dir)` opens DuckDB read-only, copies whole `marts.<name>` tables sorted by all columns to `<name>.parquet`, and closes the connection before returning. No filtering (D-20, D-22).
      - A missing warehouse, or a mart absent from schema `marts`, raises naming it; the old snapshot stays intact.
      - `_MANIFEST.json` (D-75): per file sha256 and row count; SQL of the staging and intermediate views; distinct `context_hash`/`pipeline_hash` pairs from the silver `_RUN_REPORT.json` files. A silver folder without a report is listed as untraced, not an error.
      Tests: a small DuckDB file in `tmp_path`. Rows inserted as (2001, 2000) come out (2000, 2001); two exports give the same sha256; a view containing 'ftfy' appears in the manifest; two years sharing hashes give one pair, a third with another hash gives two.
      Methodology: unchanged
      **Done (2026-12-25):** as written. Manifest keys: `files`, `views`, `silver_hashes` (per silver folder), `untraced_silver`; BEA silver writes no run report, so `bea` is listed there. The view SQL holds absolute `read_parquet` paths. One test exports and then runs the connector's fixture model on the result. Read-only mode is not pinned by a test.
      Mutations: the sort, the removal of old Parquet, the missing-mart check and the untraced list each taken out; each failed its test in `test_model_input_pipeline.py`.

- [x] **85.3** *(M, ~180 lines)* `college_gap`, end to end with one command.
      Files: src/models/college_gap.py, config/models/college_gap.yaml, src/jobs/run_model.py, src/pipelines/model_pipeline.py, src/config/settings.py, tests for the model, the job and the pipeline
      Rules:
      - Fixed weight of a `sex` × `pexp_bin` cell = its share of the year's `weight_sum` over all `educ4`, averaged over all years in the data.
      - `gap` = weighted mean of `ln_column` of `college` minus that of `high_school`; `gap_raw` uses the year's own weights. A missing cell rescales that group's weights and is counted in `n_missing_cells`. A year with no college or no high-school row raises.
      - Table `college_gap`: `income_year`, `gap`, `gap_raw`, `n_missing_cells`, sorted by year. Diagnostics: `n_years`, `n_missing_cells`.
      - YAML: input alias `wages` = `cps_wages_weekly`; params `ln_column: ln_wage_real_wk_mean`, `college: 4`, `high_school: 2` (`educ4` codes).
      - `run_model_pipeline(...)` exports, then runs; the job's `--no-export` skips the export. New setting `models_config_root` (env `MODELS_CONFIG_ROOT`, default `config/models`). An unknown run name raises, listing the available ones.
      Tests, one sex, bins A and B. 2000: `weight_sum` A = HS 10 + C 20, B = HS 50 + C 20, shares .3/.7; 2001: all four 25, shares .5/.5; fixed weights .4/.6.
      - 2000: ln wage A 1.0 (HS), 1.2 (C), B 1.5, 2.0: gap = .4×.2 + .6×.5 = 0.38; gap_raw = 1.6 − 85/60 = 0.183333.
      - 2001: cell gaps .3 and .6: gap = .12 + .36 = 0.48.
      - Missing cell: in 2001 college-B replaced by an `educ4` = 1 row of weight 25 (shares unchanged); HS 1.1/1.6, C in A 1.4: gap = 1.4 − (.44 + .96) = 0.0, `n_missing_cells` = 1.
      Methodology: updated: config/models/college_gap.yaml (D-74)
      **Done (2026-12-25):** as written. As in the notebook, a cell absent from a whole year counts as a zero share in that year's average, and `n_missing_cells` counts group × cell pairs, so a cell absent for both groups counts 2. The CLI turns only an unknown run name into a click error; other failures keep their traceback. Not run on real data.
      Mutations: weights shared within sex; the average over only the years that have the cell; no rescaling; no error for a year without one group; the job ignoring `--no-export`; each failed its test.

- [x] **85.4** *(S, ~90 lines)* dbt reads the results back.
      Files: dbt/models/sources.yml, dbt/models/model_outputs/{college_gap.sql,_model_outputs__models.yml}, dbt/selectors.yml, tests/unit/dbt/conftest.py (support `source()`), tests/unit/dbt/test_college_gap.py
      Rules:
      - Source `model_outputs.college_gap` reads `$DATA_ROOT/outputs/models/college_gap/college_gap.parquet`, with Dagster asset key `["models", "college_gap"]`.
      - View `college_gap` in schema `model_outputs`, tag `model_outputs`, one row per `run_name` × `income_year`, columns passed through.
      - The default selector excludes the tag. Error-severity tests sit on the view, none on the source.
      Tests: the view SQL on a two-row table returns the same rows; `dbt parse` in the gate.
      Methodology: unchanged
      **Done (2026-12-25):** as written; the test file is `test_college_gap_view.py`, because `tests/unit/models/test_college_gap.py` has the other name. `dbt ls` confirms the selector: the default leaves the view out, `--select tag:model_outputs` lists only it. The Dagster dbt assets pass their own `--select`, so 85.5 must exclude the tag there.
      Mutation: `n_missing_cells` dropped from the view; failed the view test. The selector has no unit test.

- [x] **85.5** *(S, ~90 lines)* Dagster assets for models.
      Files: orchestration/assets/models.py, orchestration/definitions.py, orchestration/jobs.py, dbt/dagster_defs.py
      Rules:
      - One asset `["models", <run_name>]` per YAML in `models_config_root`, group `models`, `deps` = `["marts", <mart>]` per input. It calls `run_model_pipeline` and shows rows, diagnostics and path as metadata.
      - Job `models_run` covers the group.
      - `dagster_defs.py`: the existing dbt assets exclude `tag:model_outputs`; a second set selects it, with job `dbt_model_outputs`.
      Tests: none automatic (Dagster is not in the root environment); the user checks.
      Methodology: unchanged
      **Done (2026-12-25):** as written, plus dbt/models/sources.yml: the source `model_outputs` has `schema: outputs`, because Dagster matches assets by table name and took the view of the same name for its own input. A later model's source needs the same. The orchestrator loaded both code locations without running anything: marts/cps_wages_weekly → models/college_gap → model_outputs/college_gap; `dbt_build` leaves the view out, `dbt_model_outputs` and `models_run` hold one asset each. A broken model YAML stops the whole `bea_python` location from loading.
      Mutations: none, there are no tests.

- [x] **85.R** *(S, 63 lines)* Review fixes of phase EP-85 (first review: B+, one must-fix; second: A-, two).
      Files: src/models/__init__.py, src/models/college_gap.py, src/pipelines/model_pipeline.py, src/pipelines/model_input_pipeline.py
      Rules:
      - The export opens DuckDB read-only: now held by a test (must-fix).
      - `_RUN.json` is deleted just before the first table is written: no record means an unfinished run.
      - `_RUN.json` has `models_sha256`, the hash of every file in `src/models/`, because models may share helpers.
      - A cell with a null log wage counts as missing; its employment still counts in the fixed-weight shares. A group-year with no wage at all raises.
      - A wrong model return or a non-JSON diagnostic raises a `TypeError` that names the function, and nothing is written.
      - Every `config/models/*.yaml` is load-checked by a test.
      Tests: tests/unit/models/test_college_gap.py, tests/unit/pipelines/{test_model_pipeline,test_model_input_pipeline}.py, tests/unit/pipelines/fixtures/toy_models.py
      Methodology: null wage cells (above); numbers without nulls do not change.
      **Done (2026-12-25):** as written. NaN is not treated as missing. The second round added a test for a year whose wages are all null, and the named error for a table returned outside a dict.
      Mutations, each failed its test: `read_only` removed; the `_RUN.json` deletion removed; nested helpers left out of the hash; the null filter removed; the 2-tuple check disabled; the JSON check removed; a parameter renamed so that the shipped YAML no longer fits; null wages dropped before the years are listed; the mapping check left out.

- [x] **85.D** *(S)* Documents: `ARCHITECTURE.md`, `CLAUDE.md`, «how to add a model», `docs/reports/EP-85.md`.
      **Done (2026-12-25):** «how to add a model» is `docs/models.md`. Also corrected the `dagster dev` command in `CLAUDE.md`, which loaded nothing.

User checks on real data, before the PR:
1. `uv run python -m src.jobs.run_model college_gap`: `gap` 0.386 in 1980 and 0.70 in 2008; read `n_missing_cells`.
2. The same with `--no-export` gives identical numbers.
3. `cd dbt && .venv/bin/dbt build --select tag:model_outputs`, then a plain `dbt build`, which must skip the view.
4. In Dagster (`workspace.yaml`): the chain silver → marts → model → view; materialise the model once.
