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

## Phase EP-78 — CPS silver end to end

Commit prefix: `EP-78`. Branch `EP-78-cps-silver`. Decisions: D-3, D-7, D-20, D-27, D-28,
D-30 (universe), D-31 (FunctionSteps allowed), D-32 (columns, lowercase derived names),
D-33 (topcode output column and `_prov_{step}_hit`), D-34 (per-file run, `_RUN_REPORT.json`),
D-35 (provisional wage topcode). Q-15 is settled by 78.1. One PR (the user's choice, over the
size limits).

- [x] **78.1** *(S)* Spike: DuckDB reads a silver Parquet with case-colliding columns.
      Files: `tests/unit/schemas/test_duckdb_case_collision.py` (new).
      Rules:
      - Write a Polars frame with `AGE`, `age`, `SEX`, `sex` to Parquet in `tmp_path`, read it
        back with in-memory `duckdb` `read_parquet`; pin what DuckDB does (error, rename, or
        two distinct columns).
      - Report sqlfluff (`--dialect duckdb`) CP02 on a draft select mixing `INCWAGE` and
        `survey_year`.
      Tests: the test is the deliverable.
      Methodology: unchanged.
      **Done (2026-12-23):** Polars writes `AGE`/`age`/`SEX`/`sex`; DuckDB `select *` renames the
      later duplicates (`age_1`, `sex_1`) and `select "age"` silently returns `AGE`'s values. Q-15 → D-36
      (`_SRC` suffix). sqlfluff 3.2.0 default fires CP02 on mixed case; staging quotes source codes.
      No hand mutations (spike, no production rule).

- [x] **78.2** *(S)* Universe filters (D-30).
      Files: `config/cleaning/cps/pipeline.yaml`, `tests/unit/cleaning/test_pipeline_integration.py`,
      `tests/unit/cleaning/fixtures/config/cps/pipeline.yaml`.
      Rules:
      - `age_band_filter`: `AGE` `min_value: 17` (16 dropped `below_min`, 17 kept).
      - New `civilian_filter` (MembershipFilter): `POPSTAT` in [1]; 2 → `not_in_allowed_values`,
        null → `missing`.
      - New `valid_weight_filter` (BandFilter): `ASECWT` `min_value: 0`; negative →
        `below_min`, null → `missing`.
      - Remove `wage_or_self_employed_filter`; `CLASSWLY`=29 is kept.
      - `known_input_columns`: add `POPSTAT`, `ASECWT`; remove `CLASSWLY` if nothing else needs it.
      Tests: production pipeline on synthetic rows at every boundary; StepReport counts per step.
      Methodology: updated: `config/cleaning/cps/pipeline.yaml` (D-30).
      **Done (2026-12-23):** universe filters in production `pipeline.yaml`; `CLASSWLY` left
      `known_input_columns`; the fixture pipeline is untouched (it tests the machinery, not production).
      Mutations: age min 17→16, weight min 0→1, POPSTAT [1]→[1, 2]: each failed the boundary test.

- [x] **78.3** *(M)* Topcode steps keep the source column and flag the row (D-33).
      Files: `src/cleaning/steps/topcode_adjuster.py`, `src/cleaning/steps/topcode_cap.py`,
      `config/cleaning/cps/pipeline.yaml`, their step tests, `test_pipeline_integration.py`.
      Rules:
      - Optional `output_column: str | None = None` (constructor and YAML); absent → in place as today.
      - Set → `column` unchanged; produces `output_column` and Boolean `_prov_{name}_hit`.
      - `TopcodeAdjuster` hit: True when the year band hits (`exact` before 1988, `gte` from
        1988), False when checked and not hit, null when the income is null or no band covers `YEAR`.
        Value `Float64` = source × multiplier, not rounded.
      - `TopcodeCapStep` hit: True when value > ceiling, False when ≤, null when null.
      - `pipeline.yaml`: `age_topcode` `output_column: age`; `wage_topcode`
        `output_column: wage_annual_nom`.
      Tests: 1987 `INCWAGE` 99999 → 149998.5 True, 99998 → unchanged False; 1988 100000 → True;
      survey year 2015 → null flag, value unchanged; `INCWAGE` identical before/after; `AGE` 95 →
      `age` 90 True, 90 → False, null → null; in-place default unchanged.
      Methodology: updated: `config/cleaning/cps/pipeline.yaml` (D-33, D-35).
      **Done (2026-12-23):** `output_column` on both topcode steps, no registry change; production
      bands match the ticket's values; no later step deflates the wage. Mutations: cap flag `>`→`>=`,
      adjuster uncovered-year flag null→False: each failed its test.

- [x] **78.4** *(M)* Core columns `survey_year`, `income_year`, `sex`, `weight` (D-27, D-32).
      Files: `src/cleaning/custom_functions.py`, `config/cleaning/cps/pipeline.yaml`,
      `tests/unit/cleaning/test_custom_functions.py`, `test_pipeline_integration.py`.
      Rules:
      - FunctionStep `survey_income_year` → `survey_and_income_year(df, context, income_year_lag)`,
        YAML `params: {income_year_lag: 1}`; `survey_year` = `YEAR` (`Int16`), `income_year` =
        `YEAR − lag`; null `YEAR` raises `ValueError` (D-19).
      - FunctionStep `core_demographics` → `asec_core_columns(df, context)`: `sex` `Int8` = `SEX`
        if in {1, 2} else null; `_prov_core_demographics_sex_missing` True when not in {1, 2};
        `weight` `Float64` = `ASECWT`, unnormalized.
      - Both right after the universe filters; `known_input_columns` gains `SEX`.
      Tests: `YEAR` 1976 → 1976/1975; lag 0 → equal; null `YEAR` raises; `SEX` 1/2/9 → 1/2/null with
      flag F/F/T; weight sum unchanged; production pipeline emits all four.
      Methodology: updated: `config/cleaning/cps/pipeline.yaml` (D-31, D-32, D-36).
      **Done (2026-12-23):** also the D-36 rename as the last step, `suffix_colliding_source_codes`
      with YAML `columns: [AGE, SEX]` → `AGE_SRC`, `SEX_SRC` (raises if a target exists). Null `SEX` →
      null `sex`, flag True; a lag larger than `YEAR` is not guarded; `validate_compatibility` does
      not model the removal of `AGE`/`SEX`. Mutations: sex codes widened to {1,2,9}, lag removed,
      null-`YEAR` check off, `_SRC` clash check off: each failed its test.

- [x] **78.5** *(S)* Rename the derived UPPERCASE columns (D-32).
      Files: `src/cleaning/steps/deflator_merge.py`, `src/cleaning/steps/derived_weights.py`,
      `src/cleaning/custom_functions.py`, their tests, `test_pipeline_integration.py`.
      Rules: `CPI_DEFLATOR` → `cpi_deflator`, `GDP_DEFLATOR` → `gdp_pce_deflator`, `WGT_WKS`/
      `WGT_HRS`/`WGT_HRS_FT` → `wgt_wks`/`wgt_hrs`/`wgt_hrs_ft`, `AGELY` → `agely`, `WEEKS_WORKED`
      → `weeks_worked` (and `DerivedWeightsStep`'s default `weeks_column`); values unchanged.
      Tests: existing value assertions under the new names; deflator regression (income year 2000 > 1.2) kept.
      Methodology: unchanged.
      **Done (2026-12-23):** renamed in the three step files, their tests and the fixture pipeline;
      the `CPI_DEFLATOR`/`GDP_PCE_DEFLATOR` lookup constants in `src/harmonization/cps_tables.py` stay
      (tables, not columns). `docs/instructions/cleaning_architecture.md` still uses the old names (for
      docs-keeper). No hand mutations (rename, no new rule).

- [x] **78.6** *(M)* CPS silver schema.
      Files: `src/schemas/silver/cps_silver.py` (new), `tests/unit/schemas/test_cps_silver.py`.
      Rules:
      - patito `CpsSilverRow`: `survey_year` int in [1962, 2100]; `income_year` = `survey_year − 1`;
        `sex` Int8 in {1, 2} nullable; `age` int in [17, 90]; `weight` float ≥ 0 not null;
        `wage_annual_nom` float ≥ 0 nullable, described provisional (D-35); `cpi_deflator`,
        `gdp_pce_deflator` float > 0 nullable (tables end at income year 2008); `_prov_*` Booleans
        and bronze UPPERCASE columns accepted.
      - `validate_cps_silver(df) -> pl.DataFrame` raises on failure; `column_descriptions()` as in BEA.
      - Names follow the 78.1 result (Q-15).
      Tests: a valid frame passes; age 91, `income_year` ≠ `survey_year − 1`, negative weight, `sex` 9
      each fail; extra `QINCWAGE` and `_prov_x_hit` pass.
      Methodology: updated: `src/schemas/silver/cps_silver.py` (D-28, D-32, D-33, D-36).
      **Done (2026-12-23):** patito `CpsSilverRow` with superfluous columns allowed (`_prov_*` and
      source codes are not type-checked); the case-insensitive name guard (D-36) and the
      `income_year` check are plain `ValueError` checks in `validate_cps_silver`; null weight is
      rejected. Mutations: case guard off, `income_year` check always true, age `le=90`→`91`: each
      failed its test.

- [x] **78.7** *(M)* CPS silver pipeline and job (D-34).
      Files: `src/pipelines/cps_silver_pipeline.py` (new), `src/jobs/clean_cps_silver.py` (new),
      `src/input_output/parquet.py`, `src/pipelines/ipums_cleaning_example.py` (deleted), tests.
      Rules:
      - `run_cps_silver_pipeline(bronze_dir, config_dir, out_dir, years=None)`, no `Settings` (D-3);
        `CleaningContext.from_config` + `Pipeline.from_config`; compatibility checks raise before any year.
      - Per bronze `{year}.parquet`: scan → `pipeline.apply` → `validate_cps_silver` →
        `out_dir/{survey_year}.parquet`. `YEAR` ≠ file name raises `ValueError`; a missing requested
        year raises `FileNotFoundError`.
      - `out_dir/_RUN_REPORT.json`: pipeline name, `context_hash`, `pipeline_hash`, timestamps, per
        year the bronze sha256 and StepReports; `out_dir/cps_silver_columns.json`.
      - `write_polars_parquet(df, path)` in `src/input_output/parquet.py`.
      - Job `uv run python -m src.jobs.clean_cps_silver [--year N ...]` with `Settings` paths.
      Tests: two synthetic bronze years in `tmp_path` with the production config; one file per year;
      universe counts in the sidecar; `INCWAGE` beside `wage_annual_nom`; sidecar hashes equal
      `compute_hash()`; mismatch and missing year raise; job via `CliRunner`.
      Methodology: unchanged.
      **Done (2026-12-23):** frozen `CpsSilverResult`; all checks (context, pipeline, requested
      files) run before any year, so a missing year writes nothing; bronze is read eagerly one year at
      a time (`apply` collects anyway); a null `YEAR` fails the file-name check; the sidecar keeps
      per-step `n_in`/`n_out`. `cleaning_architecture.md` still names the deleted example (for
      docs-keeper). Mutations: YEAR/file check off, requested-year check off: each failed its test.

- [x] **78.8** *(S)* Dagster asset `cps_silver`.
      Files: `orchestration/assets/cps.py` (new), `orchestration/definitions.py`, `orchestration/jobs.py`.
      Rules: `@asset(group_name="silver_cps", compute_kind="polars")` wraps
      `run_cps_silver_pipeline` with `Settings` paths; metadata `n_years`, `n_rows`, `context_hash`,
      `pipeline_hash`, `path`; no `deps`; job `cps_silver_refresh`; definitions load `[bea, cps]`.
      Tests: none in `tests/unit`; manual import of `orchestration.definitions` in `orchestration/.venv`.
      Methodology: unchanged.
      **Done (2026-12-23):** asset returns `Output(None, metadata=...)` like `bea_silver`, always all
      years; `path` is `silver/cps`. `import orchestration.definitions` passes in `orchestration/.venv`.
      No hand mutations (no unit tests for Dagster).

- [x] **78.9** *(M)* dbt source and staging model for CPS silver.
      Files: `dbt/models/sources.yml`, `dbt/models/staging/stg_cps_asec.sql` (new),
      `dbt/models/staging/_stg__models.yml`.
      Rules: source `silver.cps_asec` over `read_parquet('{{ env_var('DATA_ROOT') }}/silver/cps/*.parquet',
      union_by_name=true)`, `meta.dagster.asset_key: ["cps_silver"]`, tests on `survey_year`,
      `income_year`, `sex`, `weight`, `age`; view `stg_cps_asec` one-to-one with core, derived,
      `_prov_*` and named source codes plus `transformed_at`; casing per 78.1/Q-15 and sqlfluff.
      Tests: `dbt parse`; dbt code location imports.
      Methodology: unchanged.
      **Done (2026-12-23):** source `silver.cps_asec` with `not_null`, `accepted_values` and
      `dbt_utils.expression_is_true` (income year, age 17–90, weight ≥ 0); staging names are lowercase
      after sqlfluff RF06 (D-37); all 12 source codes exist in the extract config. `dbt parse` passes.
      No hand mutations (dbt tests run only on real data).
      Manual (user): materialise `cps_silver`, then `dbt build`; count `INCWAGE` ≥ 99999998,
      `ASECFLAG` ≠ 1 and `HFLAG` by year.

- [x] **78.R** *(S)* Review fixes of phase EP-78 (`reviews/EP-78-round-1.md`).
      Files: `src/pipelines/cps_silver_pipeline.py`, `src/schemas/silver/cps_silver.py`, `dbt/models/sources.yml`,
      `dbt/models/staging/stg_cps_asec.sql`, `dbt/models/staging/_stg__models.yml`, their tests.
      Rules: per-year `_RUN_REPORT.json` entries with their own hashes, merged and written after each
      year's file (D-38); null-safe YEAR mismatch error; only `NNNN.parquet` bronze files; `survey_year`
      pinned to `Int16`; dbt descriptions after D-37 and D-35.
      Tests updated: `test_cps_silver_pipeline.py` (sha256 against the file, merge across runs, failure
      midway, YEAR [2000, None], stray `notes.parquet`), `test_cps_silver.py` (patito
      `DataFrameValidationError`, Int16 `survey_year`).
      Methodology: updated: `src/schemas/silver/cps_silver.py` (dtype only).
      **Done (2026-12-23):** round 1 on Sonnet. Mutation: report merge replaced with an empty dict →
      `test_report_keeps_per_year_hashes_across_runs` failed.
      Round 2 on Opus (`reviews/EP-78-round-2.md`): the cross-run test rewrites bronze 2005 between
      runs; top-level report hashes dropped; bronze sha256 computed before the Parquet write. Mutation:
      `setdefault` keeping the stale entry → the cross-run test failed.
