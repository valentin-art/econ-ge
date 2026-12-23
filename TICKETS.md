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

## Phase EP-80 — CPS education bridge

Commit prefix: `EP-80`. Decisions: D-45 (four `educ4` levels from IPUMS `EDUC` alone), D-46
(year-ranged CSV crosswalks, generic `CrosswalkMap`, unmapped → null + flag + warning).

- [x] **80.0** *(S)* Recorded the phase and its decisions.
- [x] **80.1** *(M)* Added the `CrosswalkMap` step.
      **Done (2026-12-23):** `src/cleaning/steps/crosswalk_map.py` (158 src lines), registered in `STEP_BUILDERS`; 23 tests. Assumptions: the crosswalk code column is cast to the frame code's dtype before a row-index left join; `validate_context` reports only missing columns when columns are absent; one start>end issue per crosswalk; `output_dtype` resolved by `getattr(pl, name)`; missing_values in issue messages sorted by `repr`. Hand mutations: exclusive range end → test_range_ends_are_inclusive failed; missing_values ignored → test_branches_warning_and_unchanged_rows failed; overlap check removed → test_validate_overlapping_ranges failed.
      Files: src/cleaning/steps/crosswalk_map.py (new), src/cleaning/steps/registry.py,
      tests/unit/cleaning/steps/test_crosswalk_map.py (new), tests/unit/cleaning/steps/test_registry.py
      Rules:
      - Parameters: `crosswalk_key` (key in `context.crosswalks`), `code_column`, `output_column` (the crosswalk's value column), `missing_values` (default []), `output_dtype` (Polars dtype name; default the crosswalk's dtype). `required_columns` = {`YEAR`, code_column}; `produced_columns` = {output_column, `_prov_{name}_missing`}; `is_idempotent` = True.
      - A row maps to the crosswalk row with the same code and `start_year` <= `YEAR` <= `end_year`, inclusive; a null `YEAR` raises ValueError (D-19).
      - Null code or a code in `missing_values` → null output, flag True; no matching row → null output, flag True, a warning with the sorted (YEAR, code) pairs; otherwise flag False. Rows, order and the source column unchanged (D-20).
      - `branches_taken` = {`mapped`, `missing_code`, `null_code`, `unmapped`}, summing to n_in.
      - `validate_context`: the crosswalk exists; has `start_year`, `end_year`, code_column, output_column; start_year <= end_year; no code with overlapping ranges; no `missing_values` code in the crosswalk. One issue string per violation.
      - Docstring names `_prov_{name}_missing`, its values and meaning.
      Tests: synthetic crosswalk with two ranges: both ends of each range; a code mapped in one era and unmapped in the other; missing, null and unmapped codes with branch counts and warning text; each validate_context issue; registry builds it from YAML. Hand mutations: exclusive range end, missing_values ignored, overlap check removed.
      Methodology: unchanged
- [x] **80.2** *(M)* Bridged CPS `EDUC` to `educ4` in silver.
      **Done (2026-12-23):** 38-row CSV with IPUMS labels; `education_bridge` step in pipeline.yaml; `crosswalks_dir` passed by the job and the `cps_silver` asset; `educ4` in the silver schema (66 src lines). Assumptions: `_prov_education_bridge_missing` passes the schema as a superfluous column; tests/unit/schemas/test_cps_silver.py also updated (educ4 in the valid frame, 0 and 5 rejected); pre-1992 code 70 (Grade 12) is not listed and would be unmapped (to check on real data, Q-I). Hand mutations: 1992+ 71 → 1 → test_71_is_high_school_and_0_is_below_high_school failed; boundary moved to 1993 → test_72_and_73_swap_at_1992 failed; EDUC dropped from known_input_columns → test_production_pipeline_config_builds_and_is_internally_consistent failed.
      Files: config/cleaning/crosswalks/cps_educ_educ4.csv (new), config/cleaning/cps/pipeline.yaml,
      src/pipelines/cps_silver_pipeline.py, src/jobs/clean_cps_silver.py, orchestration/assets/cps.py,
      src/schemas/silver/cps_silver.py, tests/unit/cleaning/test_education_crosswalk.py (new),
      tests/unit/cleaning/test_pipeline_integration.py, tests/unit/pipelines/test_cps_silver_pipeline.py,
      tests/unit/jobs/test_clean_cps_silver.py
      Rules:
      - CSV columns `start_year,end_year,EDUC,educ4,label`. 1962–1991 (grade completed; aa_clean/clean7909km.do:69-77): 0, 2, 11–14, 21, 22, 31, 32, 40, 50, 60 → 1; 72 → 2; 80, 90, 100 → 3; 110, 120, 121, 122 → 4. 1992–2025 (aa_clean/clean7909km.do:455-459 via IPUMS↔grdatn): 0, 2, 10, 20, 30, 40, 50, 60 → 1; 71, 73 → 2; 81, 91, 92 → 3; 111, 123, 124, 125 → 4 (D-45).
      - pipeline.yaml: step `education_bridge`, `type: CrosswalkMap`, `crosswalk_key: cps_educ_educ4`, `code_column: EDUC`, `output_column: educ4`, `missing_values: [1, 999]`, `output_dtype: Int8`, after `core_demographics`; `EDUC` in `known_input_columns`.
      - `run_cps_silver_pipeline` gains a required keyword `crosswalks_dir: Path`, passed to `CleaningContext.from_config`; the job and the `cps_silver` asset pass `settings.cleaning_config_root / "crosswalks"`.
      - Silver schema: `educ4: int | None`, `pl.Int8`, 1..4, with a description.
      Tests: every CSV row checked against a hand-written table; 72 maps in 1991 and is unmapped in 1992, 73 the reverse; 1/999 null with flag; the production pipeline runs with `EDUC` and `crosswalks_dir`; `context_hash` changes with the CSV; the schema rejects `educ4` = 5. Hand mutations: 71 → 1, boundary moved to 1993, `EDUC` left out of `known_input_columns`.
      Methodology: updated: config/cleaning/crosswalks/cps_educ_educ4.csv (new), config/cleaning/cps/pipeline.yaml, src/schemas/silver/cps_silver.py (D-45, D-46)
- [x] **80.3** *(S)* Added `educ4` to the CPS staging model.
      **Done (2026-12-23):** both columns selected and documented; `accepted_values` [1..4] on `educ4` (nulls pass by default); `dbt parse` green. No hand mutations (config only; the test runs on real data with `dbt test`).
      Files: dbt/models/staging/stg_cps_asec.sql, dbt/models/staging/_stg__models.yml
      Rules: select `educ4` and `_prov_education_bridge_missing` (lowercase, D-37) with descriptions; `accepted_values` [1, 2, 3, 4] on `educ4`.
      Tests: `dbt parse` (gate.sh).
      Methodology: unchanged
- [x] **80.R** *(S)* Review fixes of phase EP-80.
      **Done (2026-12-23):** round 1 (Sonnet, must-fix 0, cheap-fix 4, decision 1 → D-47). Pre-1992 CSV rows 10, 20, 30 → 1 and 70 → 2; `maintain_order="left"` on the join; `validate_context` rejects an `output_dtype` that is not a Polars dtype; explicit adjacency test; dbt flag column after the sex flag. Updated tests: test_education_crosswalk.py (BEFORE_1992 table), test_crosswalk_map.py::test_validate_adjacent_ranges_do_not_overlap, ::test_validate_output_dtype_not_a_polars_dtype (new). Hand mutations: 70 → 1 → test_csv_has_exactly_the_written_rows failed; dtype check disabled → test_validate_output_dtype_not_a_polars_dtype failed.
      Methodology: updated: config/cleaning/crosswalks/cps_educ_educ4.csv (D-47)
