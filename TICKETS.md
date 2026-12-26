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

## Phase EP-88 — Configurable silver contract

Commit prefix: `EP-88`. Tests: written by the agent (`TESTS=agent`).

Decisions: D-92 (config per research), D-93 (general silver check), D-94 (descriptions and config copy), D-95 (function over columns), D-96 (extraction request), D-97 (no leaks), D-98 (changed numbers), D-99 (staging). Katz-Murphy (KM) values stay the same in every ticket; silver is rebuilt once, by the user, after the last one.

- [x] **88.0** *(S)* Decisions and the ticket list.
      Files: DECISIONS.md, ARCHITECTURE.md, QUESTIONS.md, implementation-plan.md, TICKETS.md
      Methodology: unchanged

- [x] **88.1** *(M)* Let FunctionStep call a function over columns.
      Files: src/cleaning/steps/function_step.py, src/cleaning/custom_functions.py, src/cleaning/functions/__init__.py (new), config/cleaning/cps/pipeline.yaml
      Rules:
      - With `inputs: {arg: column}` and `output: <column>`, the function gets `pl.col(column)` per argument plus `params`, and returns a `pl.Expr` written to `output`. Required and produced columns follow from these keys; giving them as well is an error. So is only one of the two keys, an unknown or missing argument, or a result that is not a `pl.Expr`.
      - `potential_experience(age, educ_years, *, school_offset, earliest_work_age)` returns max(min(age - educ_years - school_offset, age - earliest_work_age), 0), Float64; null `educ_years` gives null (D-51). The YAML comment with the formula stays word for word.
      - `as_float(column)` casts to Float64.
      - `function:` may also point into `src.cleaning.functions.` (D-95).
      Tests: the D-51 cases of test_custom_functions.py with the same expected values, null included; other input and output names work; each error case; `inputs`, `output` and `params` change the hash; the table form still works.
      Methodology: updated: config/cleaning/cps/pipeline.yaml (D-95), form only, same values.
      **Done (2026-12-26):** the column form is `ColumnFunctionStep`, a subclass, so table-form fingerprints keep their keys. Arguments are checked when the pipeline is built, a result that is not a `pl.Expr` when the step runs. Null `age` gives null `pexp`, as before; the two offsets have no defaults. A column function written in the table form fails at the run, not at the build. Hand mutations, each caught by a test: the null `educ_years` rule, the ban on giving both forms, the argument check, `inputs` in the hash, the second allowed package.

- [x] **88.2** *(M)* Reduce the silver check to what every research has.
      Files: src/schemas/silver/cps_silver.py, dbt/models/staging/_stg__models.yml, dbt/models/sources.yml
      Rules:
      - Required: `survey_year`, `SERIAL`, `PERNUM`, `weight`. The first three are non-null and unique together in a file. Any other schema column is checked only if present, and so is `income_year = survey_year - 1`. The case-insensitive name check stays (D-36).
      - Limits: `usual_hours` 0-99, `age` >= 0 and nullable, `educ_years` >= 0 (D-93).
      - Descriptions give meaning, unit, codes and what null means: no formula, threshold, deflator, base year or D-n. `_stg__models.yml` has the same text; its `_prov_*` texts are neutral too (D-94).
      - KM limits stay on real data in sources.yml: `age` 17-90 (exists), `usual_hours` 1-98 (new).
      Tests: a missing required column, a null key and a duplicate key fail; a frame with only the four columns passes; a present optional column with a bad value fails; schema and staging texts are equal. New KM config test: it produces all 35 columns described today, caps age at 90 and hours at 98, and holds `split_sample_weight` (2014, 0.625, 0.375) and `wage_rate_topcode`. Bronze fixtures gain SERIAL and PERNUM.
      Methodology: updated: src/schemas/silver/cps_silver.py (D-93, D-94).
      **Done (2026-12-26):** as in the rules. `educ_scheme` and `income_year` stay non-null when present. `SERIAL` and `PERNUM` are the only schema columns `_stg__models.yml` does not list yet (88.7). The `usual_hours` test in sources.yml has no `not_null`, hours are nullable. Removed tests: the base year in the deflator descriptions and the wage descriptions without a provisional mark; the cases for 91 years, 18.5 years of schooling, 99 and 0 hours became the general limits. Hand mutations, each caught by a test: the required columns, the duplicate key, hours up to 100, a D-n in a description, the hours ceiling of the KM config.

- [x] **88.3** *(M)* Describe the extraction request in YAML.
      Files: config/cleaning/cps/extract.yaml (new), src/extractors/ipums/ipums_request.py (new), src/jobs/extract_ipums.py (new), src/jobs/ipums_bronze.py, src/pipelines/ipums_extract_pipeline.py, src/config/sources.py
      Rules:
      - Keys: `collection`, `samples`, `variables`, optional `description` and `data_quality_flags` (default true). An unknown key, an empty or repeated entry, a sample without a year, or two samples of one year is an error.
      - The KM file lists cps1962_03s..cps2025_03s and 37 variables (`CPS_VARS` plus `ACTNLFLY`). `CPS_VARS` and `IPUMS_EXTRACTS` go; `extracts` becomes a required argument (D-96).
      - `extract_ipums --config <name>` prints the plan without network; `--submit` downloads. A new sample whose year the collection already holds is refused before submission.
      - `ipums_bronze parse` runs the existing parser with the declared contract.
      Tests: each loader error; the KM file has 64 samples and 37 variables and no HFLAG; full coverage plans nothing; a new variable plans one delta; cps2006_09s is refused; without `--submit` the client is never called. A fake delta with a variable outside the contract is merged, and the other columns are unchanged.
      Methodology: updated: config/cleaning/cps/extract.yaml, src/config/sources.py (D-96).
      **Done (2026-12-26):** as in the rules; docs/ipums_cps_extraction.md follows. On real coverage the plan of the KM file is empty (0 of 64 samples lack data). Variable names are upper-cased, so `AGE` and `age` count as a repeat. The refusal of a second sample in a year is in `plan_ipums_extract`, which the job always calls; a direct Python call to `extract_ipums_extracts` skips it. `ipums_bronze parse` takes only `--collection`. tests/unit/config/test_sources.py is deleted, its D-59 check moved to the test of the KM file. Hand mutations, each caught by a test: two samples of one year, the unknown key, the refusal, the plan-only return, the declared contract in `parse`.

- [x] **88.4** *(M)* Run a config that is not KM.
      Files: src/pipelines/cps_silver_pipeline.py, src/cleaning/context.py, src/cleaning/steps/function_step.py, config/cleaning/cps/pipeline.yaml
      Rules:
      - Donors are read only if a step has the param `donor_key`; without one, pre-1976 years use the ordinary context and `with_donors` adds no years. Donor columns are the union of those steps' `required_columns`; `DONOR_COLUMNS` goes. `hours_bridge` declares `weeks_worked` (D-97).
      - The context loads only the crosswalks named by the pipeline's `CrosswalkMap` steps.
      - Without `years`, the run takes the bronze years named in `extract.yaml`, or every bronze year if the file is absent (D-96); requested years without bronze are logged.
      Tests: for KM the donor columns equal today's ten; an unrelated new CSV does not change KM's `context_hash`; an extra bronze year is not cleaned. End to end, a fixture config `health` on synthetic bronze for 1970 and 2010: survey year, `weight` through `as_float`, a weight filter, and a `MembershipFlag` on an unfamiliar `HEALTH` column; no sex, age, pexp, wages, education, topcode or deflator files. Both years are written with the flag, no donors are asked for, and dropped rows are counted.
      Methodology: updated: config/cleaning/cps/pipeline.yaml (D-97), a declaration only.
      **Done (2026-12-26):** as in the rules; the `health` config runs for 1970 and 2010. Both KM hashes change (`cps_educ_educ4` is no longer loaded, `hours_bridge` declares `weeks_worked`), so the stored 1976-78 donors are stale until the full rebuild. The donor columns are the same ten. `from_config` got `crosswalk_names`; None loads all, as before. `DONOR_KEY` and `DONOR_YEARS` stay constants. Without `years`, `with_donors` adds 1976-78 to the years of extract.yaml. A second config still needs a `source_profile.yaml` of the kind `ipums_cps_asec`. Hand mutations, each caught by a test: donors without a `donor_key`, crosswalk names not passed, extract.yaml not read, `with_donors` only for explicit years, donor columns overwritten instead of joined (a test was added for it).

- [x] **88.5** *(S)* Give each research its own silver folder and config copy.
      Files: src/jobs/clean_cps_silver.py, src/pipelines/cps_silver_pipeline.py
      Rules:
      - `--config <name>` (default `cps`) reads `config/cleaning/<name>/` and writes `silver/<name>/`. A name without a pipeline.yaml is an error that lists the valid names; `bea` is refused, since that folder holds the BEA panel. The donor error names `--config`.
      - Before the first year is written, the config folder is copied to `silver/<name>/_config/<pipeline hash>_<context hash>/` (12 characters each); each year's record gets the key `config` (D-94).
      - After a run, `cps_silver_mixed_versions` names the years whose `config` differs from the current one or is missing.
      - `cps_silver_columns.json` holds only columns that are in the data and in the schema.
      Tests: two configs do not touch each other's folder; a `--year` run after a YAML edit keeps both copies and names exactly the older years; a full run gives no warning; both name errors.
      Methodology: unchanged
      **Done (2026-12-26):** as in the rules. The folder name uses the donor-free context hash, so a run has one copy for all its years. A copy of the same name is overwritten, because the hashes do not cover YAML comments or extract.yaml. The columns file takes the columns of every year file in the folder, so a `--year` run does not drop any. Bronze and the source stay CPS for every config. Hand mutations, each caught by a test: the columns filter, a record without `config`, the folder name without the pipeline hash, a fixed output folder, the refusal of `bea`.

- [x] **88.6** *(S)* Report changed numbers on a rebuild.
      Files: src/pipelines/silver_changes.py (new), src/pipelines/cps_silver_pipeline.py
      Rules:
      - Before a year's file is replaced, old and new are compared: row count and, per column, null share and unweighted mean (numeric and Boolean). Means are equal within a relative 1e-9. Added and removed columns count as changes (D-98).
      - The details go to the year's record as `changes`; the run ends with one warning, `cps_silver_values_changed`, listing columns with their years. The file is still replaced.
      Tests: an identical rebuild is silent; dropping `split_sample_weight` reports `weight` for 2014 only; a changed null share, a lost column and a changed row count are reported; NaN equals NaN; a first build is silent.
      Methodology: unchanged
      **Done (2026-12-26):** as in the rules; a dtype change also counts. An unchanged year and a first build have no `changes` key. Means have no absolute tolerance, so 0 against 1e-12 is a change. `changes` describes only the latest rewrite of a year: after a failed run read it in the report, because the warning comes at the end and a rerun is silent for the years already replaced. Hand mutations, each caught by a test: the comparison after the file is replaced, NaN, the tolerance, lost columns, the row count.

- [x] **88.7** *(S)* Pass every silver column through staging.
      Files: dbt/models/staging/stg_cps_asec.sql, dbt/models/staging/_stg__models.yml
      Rules:
      - The view is `select *, current_timestamp as transformed_at` over the silver source (D-99).
      Tests: in in-memory DuckDB, int_cps_wage_sample gives the same rows over the new view as over the old column list, with source columns in UPPERCASE; every column in `STG_COLUMNS` is produced by the KM config or is a known input (replaces test_fixture_columns_exist_in_staging).
      Methodology: unchanged
      **Done (2026-12-26):** as in the rules. `_stg__models.yml` documents `SERIAL` and `PERNUM` and no other source code: dbt-duckdb would drop a comment whose case differs, and dbt warns about a documented column that is absent. The warning that ASECWT counts 2014 twice moved to the model description. A column missing in only some years is still null there (union_by_name). Hand mutations, each caught by a test: the explicit list restored, the int model not reading `wage_low_wk_km`, a source code documented, `SERIAL` not documented, an unknown column in the test fixture.

- [x] **88.8** *(M)* Bring the pipeline and model notebooks up to date. Asked for by the user on 2026-12-26.
      Files: notebooks/pipeline_get_ipums.ipynb, notebooks/katz_murphy_model.ipynb (gitignored, D-15: changed on the user's disk only)
      Rules:
      - pipeline_get_ipums: a `RESEARCH` setting selects the config and silver folder; the request comes from extract.yaml, the plan is always shown and a download needs a flag that is off by default; the freshness check uses the same crosswalks, donor columns and years as the runner; new reports show the config version of each year and the `changes` of the last rebuild; `educ4` becomes `educ_group` with five groups; the reports on wages, samples and labour supply run only for `cps`.
      - katz_murphy_model: the freshness check compares only the hashes of `silver/cps`.
      Tests: none in the repository; every code cell compiles, every imported project name exists, and the read-only cells run on the data on disk where they do not need the rebuild.
      Methodology: unchanged
      **Done (2026-12-26):** as in the rules. Every code cell ran read-only on the data on disk with the build flags off, and the general part ran to the end on a small synthetic research. dbt, downloads, the silver rebuild and the models were not run. The college / high-school gap joins groups 4 and 5 through src/models/college_gap.py with common cell shares, as the notebook did before; the `college_gap` run uses own shares (D-87). The previous versions are in notebooks/backup_ep88/.

- [x] **88.R** *(S)* Review fixes of phase EP-88.
      Files: src/pipelines/cps_silver_pipeline.py, src/input_output/parquet.py, src/jobs/extract_ipums.py, ARCHITECTURE.md
      Rules:
      - A run that fails midway still warns about the years it replaced and about mixed versions; the error propagates.
      - A Parquet file is written beside the old one and renamed, so a killed process leaves no truncated file.
      - The pre-1976 context is built from the run's own context, not read from disk again.
      - A `collection` other than `cps` in extract.yaml is an error in the silver run, also with explicit years.
      - `extract_ipums --submit` with nothing missing ends before the extractor, without a key.
      Tests (added): test_failed_rebuild_still_warns_about_the_years_it_replaced, test_pre1976_context_ignores_a_config_edit_during_the_run, test_config_of_another_collection_is_refused, test_failing_write_leaves_the_old_file_intact, test_full_coverage_with_submit_builds_no_client.
      Methodology: unchanged
      **Done (2026-12-26):** as in the rules; both KM hashes stay the same. Second round: each changed year is also warned about before its file is replaced, so a killed process loses no warning, and a run that wrote nothing no longer warns of mixed versions (tests test_changed_year_is_warned_before_its_file_is_replaced, test_run_that_writes_nothing_does_not_warn_of_mixed_versions). Each rule has a hand mutation caught by its test.
