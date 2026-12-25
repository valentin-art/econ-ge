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

## Phase EP-86 — Configurable education grouping

Commit prefix: `EP-86`. Tests: written by the agent (`TESTS=agent`).

Decisions: D-79 (`educ_group` and `educ_scheme`), D-80 (guard in the connector), D-81 (fixed shares).

- [x] **86.0** *(S)* Decisions and the ticket list.
      Methodology: unchanged

- [x] **86.1** *(S)* Let `CrosswalkMap` write the name of its crosswalk, and add the `educ5` crosswalk.
      Files: src/cleaning/steps/crosswalk_map.py, config/cleaning/crosswalks/cps_educ_educ5.csv (new), tests/unit/cleaning/steps/test_crosswalk_map.py, tests/unit/cleaning/test_education_crosswalk.py
      Rules:
      - New optional parameter `scheme_column: str | None = None`. When set, the step adds that `pl.String` column holding `crosswalk_key` on every row, null-output rows included, and lists it in `produced_columns`. When not set, the output is as today.
      - `cps_educ_educ5.csv`: header `start_year,end_year,EDUC,educ_group,label`; same codes, year ranges and labels as `cps_educ_educ4.csv` except as below. Groups 1-3 are identical.
      - 1962-1991: 110, 121 -> 4; 122 -> 5; no row for 120. 1992-2025: 111 -> 4; 123, 124, 125 -> 5 (aa_clean/clean7909km.do:76-77, 458-459).
      Tests: the scheme column on mapped, missing, null and unmapped rows; absent by default; the pipeline hash differs with and without it; the exact rows of the CSV against a hand-written table, checked at 1962, 1991, 1992 and 2025; 120 in 1980 gives null, a True flag and a warning. The pipeline does not use the new CSV yet.
      Methodology: updated: config/cleaning/crosswalks/cps_educ_educ5.csv (D-79)
      **Done (2026-12-25):** as written. No guard for `scheme_column` equal to `output_column`. The new attribute and the new CSV change the pipeline and context hashes of stored silver, so every year is stale until the rebuild that 86.4 needs anyway.
      Mutations: the scheme written only on mapped rows, the scheme left out of `produced_columns`, code 122 -> 4 and a row for 120 each failed a test in `test_crosswalk_map.py` or `test_education_crosswalk.py`. Taking `scheme_column` out of the fingerprint fails nothing: `produced_columns` is in it too.

- [x] **86.2** *(M)* Replace `educ4` with `educ_group` and `educ_scheme` from silver to the model, still on the four-level grouping.
      Files: config/cleaning/crosswalks/cps_educ_educ4.csv, config/cleaning/cps/pipeline.yaml, src/schemas/silver/cps_silver.py, dbt/models/staging/{stg_cps_asec.sql,_stg__models.yml}, dbt/models/intermediate/int_cps_wage_sample.sql, dbt/models/marts/labor/{cps_wages_weekly,cps_wages_hourly,cps_labor_supply}.sql, dbt/models/marts/_marts__models.yml, dbt/tests/singular/cps_one_educ_scheme.sql (new), src/models/college_gap.py (column name and docstring only), every test that names `educ4`
      Rules:
      - `cps_educ_educ4.csv`: header `educ4` -> `educ_group`, no row changes. `education_bridge`: `output_column: educ_group`, `scheme_column: educ_scheme`, `crosswalk_key` stays `cps_educ_educ4`. `_prov_education_bridge_missing` keeps its name and meaning.
      - Silver schema: `educ_group` Int8, nullable, `ge=1`, no upper bound; `educ_scheme` String, not null. Neither description lists codes; both point to the crosswalk named in `educ_scheme`.
      - Marts: `educ_scheme` is a column and in `group by`; the unique key is the old one with `educ_group` for `educ4`. dbt tests: `>= 1` on `educ_group` in place of `accepted_values`; `not_null` on `educ_group` in the marts and on `educ_scheme` in staging and marts (error).
      - `cps_one_educ_scheme` (severity error) returns each scheme of `stg_cps_asec` with its first and last `survey_year` when there is more than one; null counts as a scheme.
      Tests: silver from the real config carries both columns; the same bronze run with a temporary copy of the config on each crosswalk gives `EDUC` 123 in 2005 -> 4 and 5 with the matching scheme name; the schema accepts 5 and rejects 0 and a null scheme; the marts carry the scheme; the singular test is empty for one scheme, lists both for two schemes and for one scheme plus null. Crosswalk tests build the step for each CSV and do not read the default from pipeline.yaml.
      Methodology: updated: config/cleaning/crosswalks/cps_educ_educ4.csv, config/cleaning/cps/pipeline.yaml, src/schemas/silver/cps_silver.py (D-79; names only, no value changes)
      **Done (2026-12-25):** as written; no expected number changed. 23 files against the guide of 15: a rename cannot be split and still pass. The `>= 1` tests use `dbt_utils.accepted_range`. The dbt YAML rules (ranges, `not_null`, unique keys) have no pytest coverage; `dbt parse` passes. Until silver is rebuilt, staging fails on the missing columns.
      Mutations: `scheme_column` out of `pipeline.yaml`, `le=4` back in the schema, a nullable `educ_scheme`, a constant scheme in the weekly mart, and null not counted as a scheme in `cps_one_educ_scheme` each failed a test.

- [x] **86.3** *(S)* Stop a model run whose input has another grouping than its YAML names.
      Files: src/pipelines/model_pipeline.py, config/models/college_gap.yaml, tests/unit/pipelines/test_model_pipeline.py, tests/unit/jobs/test_run_model.py, tests/unit/models/test_college_gap.py
      Rules:
      - Optional YAML key `schemes`, a mapping of column name to expected string, default empty; the other three keys stay required and any other key is still an error. `ModelSpec.schemes` holds it and `_RUN.json` records it.
      - Before the model is called, for every input: each column ending in `_scheme` must be named in `schemes`, and its distinct values must be exactly the named one (null or a second value fails).
      - A name in `schemes` that is a column of no input is an error (old marts or an old snapshot).
      - Every failure is a `ValueError` naming the input alias, the column, the expected and the found values; the stored results of the earlier run stay untouched.
      - `college_gap.yaml`: `schemes: {educ_scheme: cps_educ_educ4}`.
      Tests: match; wrong value; two values; null; column not named in the YAML; named column absent; `schemes` not a mapping; a YAML without `schemes` on an input without scheme columns still runs; earlier results survive a failure.
      Methodology: updated: config/models/college_gap.yaml (D-80)
      **Done (2026-12-25):** as written. A non-string value or an empty `schemes:` key is rejected on load; a scheme column without rows fails. `docs/models.md` describes the key and how to change the grouping.
      Mutations: only named columns checked, `!=` weakened to membership, the absent-column check off, only the first input checked, and the check moved after the model call each failed a test in `test_model_pipeline.py`.

- [x] **86.4** *(M)* Make `educ5` the default and combine the college groups with fixed shares.
      Files: config/cleaning/cps/pipeline.yaml, config/models/college_gap.yaml, src/models/college_gap.py, tests/unit/models/test_college_gap.py, tests/unit/pipelines/test_cps_silver_pipeline.py, tests/unit/jobs/test_run_model.py
      Rules:
      - `education_bridge`: `crosswalk_key: cps_educ_educ5`, comment updated. `college_gap.yaml`: `schemes: {educ_scheme: cps_educ_educ5}`, `college: [4, 5]`, `high_school: 2`.
      - `college` is a non-empty list of distinct `educ_group` codes. `gap`: a row (code e, sex x experience cell c) weighs W_c * v_ce / sum over the college codes of v_ce. W_c is the D-74 cell weight; v_ce is the row's share of the year's `weight_sum` over all education groups, averaged over all years (an absent row is a zero share, a null-wage row keeps its employment). As today, the weights are rescaled to the rows with a wage. With one code the result equals today's.
      - `gap_raw`: all rows of the college codes pooled by the year's `weight_sum`.
      - `n_missing_cells` counts code x cell pairs over all college codes and high school. A year without a wage for any one of the codes raises `ValueError` with the year and the code.
      Tests: hand-computed, one cell, high school weight 50 and ln 1.0 in both years. 2000: code 4 weight 30, ln 1.4; code 5 weight 10, ln 1.8. 2001: code 4 weight 20, ln 1.5; code 5 weight 20, ln 2.0. Shares .625/.375; `gap` .55 and .6875; `gap_raw` .50 and .75. Also: two cells with different code shares, so that one overall share would fail; the existing single-code tests with `college: [4]` keep their numbers; a missing code 5 cell; a year without code 5; an empty list and a repeated code; one test pins the shipped default grouping.
      Methodology: updated: config/cleaning/cps/pipeline.yaml, config/models/college_gap.yaml (D-79, D-81)
      **Done (2026-12-25):** as written; the existing expected numbers did not change. `run` checks every code for a wage in every year and stops at the first that fails. A `high_school` code also listed in `college` is not rejected. The job test's mart casts log wages to double, as the real mart gives.
      Mutations: one overall share, cell weights over college codes only, null-wage rows out of the shares, shares averaged over present years only, and coverage checked for high school only each failed a test in `test_college_gap.py`.

- [x] **86.R** *(S)* Review fixes of phase EP-86.
      Files: ARCHITECTURE.md, CLAUDE.md, docs/instructions/cleaning_architecture.md, dbt/models/model_outputs/_model_outputs__models.yml, config/cleaning/cps/pipeline.yaml (comment)
      Methodology: updated: config/cleaning/cps/pipeline.yaml (comment only)
      **Done (2026-12-25):** round 1, text only: the D-81 rule in `ARCHITECTURE.md`; the `college_gap` view descriptions; the crosswalk is named by `crosswalk_key` in the cleaning specification; `CLAUDE.md` gives `dbt build` in place of `dbt run`, whose missing tests would hide years left on the old columns. No tests changed.
