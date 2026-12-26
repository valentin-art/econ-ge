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

## Phase EP-89 — Gold tables from YAML

Commit prefix: `EP-89`. Tests: written by the agent (`TESTS=agent`).

Decisions: D-100 (tables in YAML), D-101 (silver marks, gold selects), D-102 (gold and model), D-103 (a command writes the SQL), D-104 (rows, nulls, totals), D-105 (manifest). The SQL marts and `int_cps_wage_sample.sql` stay unchanged. If a copy needs a formula in the YAML, stop and ask the user.

- [x] **89.0** *(S)* Decisions, the ticket list, `config/gold` among the watched files.
      Files: DECISIONS.md, ARCHITECTURE.md, BACKLOG.md, README.md, implementation-plan.md, TICKETS.md, .claude/scripts/diff_check.py (allowed by the user), its test
      Methodology: unchanged

- [x] **89.1** *(L)* A YAML copy of `cps_wage_cells`.
      Files: src/gold/__init__.py, src/gold/tables.py, src/pipelines/gold_tables_pipeline.py, src/jobs/build_gold_models.py, src/config/settings.py, config/gold/cps.yaml, dbt/models/generated/{cps_wage_cells_yaml.sql,_generated__models.yml}, dbt/tests/singular/cps_wage_cells_yaml_equals_sql.sql, .sqlfluffignore, tests/unit/gold/test_tables.py, tests/unit/pipelines/test_gold_tables_pipeline.py, tests/unit/jobs/test_build_gold_models.py, tests/unit/dbt/test_yaml_copies.py
      Rules:
      - Keys: `silver`, `tables`; per table `cells`, `blocks`, and `source` (required until 89.4); per block `weight`, optional `include`, `exclude`, `mean_log`. An unknown or missing key, or a name that is not a plain identifier, raises `ValueError` with the file and key.
      - `include` needs true, `exclude` drops only true (D-101). A row leaves the whole block if its weight is null or zero or any value of the block is null (D-104). A cell appears if any block has a row.
      - Output: `ln_<column>_mean`, `n_obs_<block>`, `weight_sum_<block>`; the copy has the columns of `cps_wage_cells`.
      - `src/gold/` returns a plain SELECT and knows nothing of dbt. The pipeline checks every file before writing and owns only `dbt/models/generated/` (`Settings.dbt_root`, `Settings.gold_config_root`); models get schema `marts` inline.
      - Generated tests, `severity: error`: cells unique together, each cell column not null.
      Tests: hand-computed means; each flag with true, false, null; null and zero weight, a null value; the copy equals `cps_wage_cells` on synthetic rows, including a row in one sample only; the comparison test finds a changed value, a missing and an extra cell (relative tolerance 1e-9, counts exact); committed files are current; a bad YAML writes nothing.
      Methodology: updated: config/gold/cps.yaml (D-100, D-101)
      STOP, user only: `dbt build --select +cps_wage_cells +cps_wage_cells_yaml`; the comparison test must pass on real data before 89.2.
      **Done (2026-12-26):** the job writes `cps_wage_cells_yaml` and its tests from `config/gold/cps.yaml`; no formula was needed. The copy equals the mart on synthetic rows; the user ran the `dbt build` and the comparison test passed on real data (2026-12-26).
      Assumptions: two outputs with one name raise `ValueError` (`ln_<column>_mean` does not carry the block name); the job deletes every file in `models/generated/` that no YAML renders; negative weights are not filtered; a table name used in two files still overwrites silently until 89.4. By D-104 a sample row with a null or zero weight leaves the copy but is counted by the SQL mart, so check that first if `n_obs` differs.
      Mutations, each failed a test: `include` ignored; `exclude` as `= false`; the zero-weight and the null-value conditions removed; blocks joined with `and`; unknown keys accepted; repeated names accepted; stale files kept; in the comparison test, `n_obs_hr` removed, tolerance 1e-2, `inner` and `left` join. Removing the `is_present` lines fails nothing: the exact counts already catch a cell on one side.

- [x] **89.2** *(M)* A YAML copy of `cps_labor_supply` without `ftfy_equivalent`.
      Files: src/gold/tables.py, config/gold/cps.yaml, dbt/models/generated/{cps_labor_supply_yaml.sql,_generated__models.yml}, dbt/tests/singular/cps_labor_supply_yaml_equals_sql.sql, tests/unit/gold/test_tables.py, tests/unit/dbt/test_yaml_copies.py
      Rules:
      - `mean` = sum(w*x)/sum(w), named `<column>_mean`.
      - `total: true` writes the weight sum as `<block>_total` instead of `weight_sum_<block>`.
      - `rows_from: <block>` keeps only cells with a row in that block; an unknown block raises `ValueError`.
      Tests: the copy equals `cps_labor_supply` minus `ftfy_equivalent`, with a cell that has hours and no wage, one with a wage and no hours, and income year 1961 (D-73).
      Methodology: updated: config/gold/cps.yaml (D-100, D-102, D-104)
      STOP, user only: `dbt build` of both pairs, then a Katz-Murphy run on the copies. Its run YAML is an uncommitted copy of `katz_murphy_aa.yaml` with other `inputs`, and its name must not start with `katz_murphy_`, because the estimates view reads every such folder.
      **Done (2026-12-26):** `mean`, `total` and `rows_from` added; `cps_labor_supply_yaml` declared with no formula and equal to the mart on synthetic rows; `cps_wage_cells_yaml.sql` unchanged. The user ran the `dbt build` of both pairs and a Katz-Murphy run on the copies and reported that everything matched (2026-12-26).
      Assumptions: `rows_from` is a condition on the cell (`having`), so the other blocks keep their rows outside that block; a column in both `mean` and `mean_log` gets one null condition.
      Mutations, each failed a test: `mean` without the weight; a null in a `mean` column kept; `total` ignored; `having` removed; an unknown `rows_from` block accepted; in the comparison test, tolerance 1e-2 (all seven sums and means), a null on one side ignored, counts ignored.

- [x] **89.3** *(M)* The manifest names only the silver its marts read (D-105).
      Files: src/pipelines/model_input_pipeline.py, src/pipelines/model_pipeline.py, src/jobs/run_model.py, orchestration/assets/models.py, tests/unit/pipelines/{test_model_input_pipeline,test_model_pipeline}.py, tests/unit/jobs/test_run_model.py
      Rules:
      - `ref()` is followed from each mart through `.sql` files under `dbt/models`; `views` holds only the staging and intermediate views reached.
      - `silver_hashes` and `untraced_silver` cover only the folders after `/silver/` in those views' SQL.
      - A mart or model without a `.sql` file raises `ValueError` with its name; the old snapshot stays. Manifest keys do not change (D-75).
      Tests: two researches and `bea`; mart -> intermediate -> staging; a missing file; the shipped CPS marts and both copies resolve to `stg_cps_asec`.
      Methodology: unchanged
      **Done (2026-12-26):** `export_model_input` follows `ref()` from the marts and takes `dbt_root` as an argument; the job and the Dagster asset pass `Settings.dbt_root`. Not run on the real warehouse; the Dagster asset was not loaded.
      Assumptions, beyond the rules: a reached model that is neither a view nor a mart in the warehouse raises `ValueError`, and a silver folder that a view names but the disk lacks raises `FileNotFoundError`. Not traced: a mart that reads silver through `source()` without a view (none does), and a table older than its `.sql` file (D-105). A commented-out `ref()` is followed too.
      Mutations, each failed a test: views not limited to the reached ones; `ref()` not followed past the mart; the pattern without double quotes and spaces; folders taken from the whole of silver; a missing `.sql` skipped; the absent-view check removed; an absent silver folder accepted.

- [x] **89.4** *(M)* A new research gets its source and staging from the file.
      Files: src/gold/tables.py, src/pipelines/gold_tables_pipeline.py, tests/unit/gold/test_tables.py, tests/unit/pipelines/test_gold_tables_pipeline.py
      Rules:
      - `source` becomes optional. If a table omits it, the job writes `stg_<silver>.sql` (`select *` plus `transformed_at`, a view in schema `staging`, D-99) and a table in the dbt source `silver_research` over `silver/<silver>/*.parquet`, `union_by_name=true`.
      - Each silver folder gets them once; a file no YAML needs any more is deleted.
      - A table name used twice, or by a model outside `generated/`, raises `ValueError`.
      Tests: a synthetic health research (no sex, age, income or education) from YAML and Parquet files to a queried table; a column missing from every year fails by name. Developer check: a temporary YAML, the job, `dbt parse`, then clean up.
      Methodology: unchanged
      **Done (2026-12-26):** a table without `source` gets `stg_<silver>.sql` and a `silver_research` source, once per silver folder; the output for `cps.yaml` is unchanged. `dbt parse` passed with a temporary synthetic research, since removed; no dbt build of a new research has been run.
      Assumptions: names are compared without case, as DuckDB does, and include the generated `stg_` names. The source has no `dagster.asset_key`, so Dagster shows no lineage to the asset that writes the silver folder. A key written twice inside one YAML file is still dropped silently by `yaml.safe_load`.
      Mutations, each failed a test: `union_by_name` dropped; names compared with case; no check for a repeated name; `stg_` names or hand-written models left out of it; the `sources` key always written; the view without schema `staging`; `transformed_at` dropped; a YAML repeated in the header; `source` required again; stale `stg_` files kept.

- [x] **89.5** *(S)* A column absent from one year's silver file fails by name (D-101).
      Files: src/gold/tables.py, src/pipelines/gold_tables_pipeline.py, dbt/tests/singular/cps_silver_columns_every_year.sql, tests/unit/pipelines/test_gold_tables_pipeline.py, tests/unit/dbt/test_stg_cps_asec.py
      Rules:
      - For tables on generated staging, the job writes `dbt/tests/generated/` tests, `severity: error`, returning each file and YAML column that is missing; case is ignored.
      - For Katz-Murphy the same check is written by hand over `STG_COLUMNS`.
      Tests: two synthetic yearly files, one without a column; a column present but all null passes; the hand-written list equals `STG_COLUMNS`.
      Methodology: unchanged
      User only: full `dbt build`; Dagster loads the project.
      **Done (2026-12-26):** each silver folder with generated staging gets `dbt/tests/generated/stg_<silver>_columns_every_year.sql`, and Katz-Murphy has the hand-written `cps_silver_columns_every_year.sql`. `dbt parse` shows severity error and a dependency on the staging view only. Neither check has run through dbt or on real silver yet.
      Assumptions: the job removes `dbt/tests/generated/` when there is nothing to put there (true today); columns are compared without case and reported in the first YAML spelling. The Katz-Murphy list follows `STG_COLUMNS`, which holds `nilf` although no gold model reads it now.
      Mutations, each failed a test: `include` left out of the columns; the YAML or the Parquet name compared with case; the file ignored in the join; tables with their own `source` counted; `depends_on` removed; severity `warn`; stale tests or an empty folder kept; the hand-written list without `nilf`.

- [x] **89.R** *(M)* Review fixes, round 1.
      Files: src/gold/tables.py, src/pipelines/gold_tables_pipeline.py, dbt/models/generated/{cps_labor_supply_yaml,cps_wage_cells_yaml}.sql, dbt/tests/singular/{cps_silver_columns_every_year,cps_wage_cells_yaml_equals_sql}.sql, tests/unit/dbt/{conftest,test_stg_cps_asec}.py, tests/unit/gold/test_tables.py, tests/unit/pipelines/test_gold_tables_pipeline.py
      Rules:
      - `source: stg_<own silver>` counts as no `source`; the generated staging of another silver raises `ValueError`. A unit test ties `config/gold/cps.yaml` to the hand-written Katz-Murphy columns check.
      - The generated columns test also returns a flag whose Parquet type is not Boolean: codes 1 and 2 would both be read as true (D-101).
      - `ln` sees only the rows of its block; a zero or negative value inside the block still fails the build.
      - A key written twice in one YAML, output names equal without case, a config folder without `*.yaml`, a `*.yml` file and a YAML syntax error raise `ValueError` by name and change nothing.
      - `nilf` left the Katz-Murphy columns check: no gold model reads it (D-99).
      Methodology: unchanged
      **Done (2026-12-26):** all must-fix and cheap-fix findings; four type errors found by Pyright and Pylance fixed. The generated SQL of both copies changed in the `ln` expression only; the copies equal the marts on synthetic rows and are to be compared again on real data.
      Deferred: a mart that reads `source()` without a view leaves no silver in the manifest; an intermediate model that is a table or ephemeral is refused by the export; NaN is not null, so one NaN makes the mean of its cell NaN.
      Assumptions: two YAML files may share one silver folder; a flag that is all null must still be typed Boolean; a table over a hand-written `source` has no generated columns check, and only `cps.yaml` is tied to a hand-written one.
      Mutations, each failed a test: own staging not taken as no `source`; a hand-written view of that name ignored; another silver's staging accepted; `wgt_hrs` off the hand-written list; the plain YAML loader; the flag type not checked; `ln` of every row; names compared with case; `nilf` back in the list; an empty folder or a `*.yml` accepted; a YAML syntax error not caught.

- [x] **89.T** *(S)* Pyright in the gate (allowed by the user, 2026-12-26).
      Files: .claude/scripts/{gate.sh,type_check.py}, tests/unit/agent_tools/test_agent_tools.py, CLAUDE.md
      Rules: Pyright runs on the changed files in `src/` and `tests/`; an error that `HEAD` lacks fails the gate, whatever its line. If Pyright cannot run, the gate fails.
      Methodology: unchanged
      **Done (2026-12-26):** the editor analyses only open files, so `getDiagnostics` returned an empty list for the others and four type errors passed the tickets. Not covered: a new error with the same text as one fixed in the same file, a renamed file (its old errors count as new), an error that a change causes in a file it does not touch, `orchestration/` (its own environment), and errors that only the editor's Pylance reports.
      Mutations, each failed a test: the count of old errors not used up; the file left out of the comparison; every error taken as new; exit code 0 with new errors; a Pyright that did not run taken as no errors (the last two after review round 2).
