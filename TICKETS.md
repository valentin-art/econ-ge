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

## Phase EP-81 — CPS hours, full-time full-year and experience

Commit prefix: `EP-81`. Decisions: D-48..D-52, D-54 (D-53 for EP-82). Shared files: `config/cleaning/cps/pipeline.yaml`, `src/schemas/silver/cps_silver.py`, `dbt/models/staging/stg_cps_asec.sql` + `_stg__models.yml`, `tests/unit/pipelines/test_cps_silver_pipeline.py` (`_bronze` fixture), `src/cleaning/steps/registry.py` + its test.

- [x] **81.1** *(M)* `RangeCheck` step: `usual_hours`, `weeks_worked`, hours topcode.
      Files: `src/cleaning/steps/range_check.py` (new), registry, `pipeline.yaml`, `cps_silver.py`, dbt staging + yml, `tests/unit/cleaning/steps/test_range_check.py` (new), `test_registry.py`, `test_cps_silver_pipeline.py`, `tests/unit/schemas/test_cps_silver.py`.
      Rules:
      - `RangeCheck(name, column, output_column, bands, missing_values=(), uncovered_years="warning"|"error", output_dtype)`; `bands` = list of `{start_year, end_year, min_value, max_value}`, inclusive against survey `YEAR`; bands are constructor parameters (enter `pipeline_hash`, D-18). Overlapping bands or start > end rejected in `validate_context`; null `YEAR` raises (D-19).
      - Output = value inside its year's band, else null. `_prov_{name}_missing` True for null source or a `missing_values` code; `_prov_{name}_out_of_bounds` True for a non-missing value outside the band; both False in range. Year in no band: output and flags null, branch `uncovered`, warning (raise under `error`). Branches `in_range`, `missing`, `out_of_bounds`, `uncovered`; out-of-bounds warns listing (year, value). No rows dropped, source column kept (D-20, D-33).
      - YAML: `usual_hours` from `UHRSWORKLY`, band 1976–2025 [1, 99], `missing_values: [999]`; `weeks_worked` from `WKSWORK1`, 1976–2025 [0, 52]; both Float64, `uncovered_years: warning`; `hours_topcode` = `TopcodeCapStep` on `usual_hours`, ceiling 98, in place (`aa_clean/clean7909km.do:60`). `known_input_columns` + `UHRSWORKLY`, `WKSWORK1`.
      Tests: 1975 `UHRSWORKLY` 40 → null, flags null, `uncovered`, warning; 1976 999 → null missing True; 0 → null out_of_bounds True; 35 → 35.0 both False; 99 → 98.0; `WKSWORK1` 0 → 0.0, 53 → null out_of_bounds, null → missing True; `error` raises; overlap rejected; another band changes `pipeline_hash`; real `pipeline.yaml` on synthetic bronze writes both.
      Methodology: updated: `config/cleaning/cps/pipeline.yaml`, `src/schemas/silver/cps_silver.py` (D-48).
      **Done (2026-12-23):** `RangeCheck` in `src/cleaning/steps/range_check.py`, registered; `usual_hours`, `weeks_worked`, `hours_topcode` wired before `deflator_merge`; schema bounds `usual_hours` [1, 98], `weeks_worked` [0, 52]; dbt staging gains the two columns and four `_prov_` flags. Assumptions: the topcode runs in place with no `_hit` flag; `validate_context` also rejects a bad `uncovered_years`, a non-Polars dtype and malformed band keys; fixtures of `test_pipeline_integration.py` and `tests/unit/jobs/test_clean_cps_silver.py` gained `UHRSWORKLY`/`WKSWORK1`, no expected value changed. Mutations: `missing_values` ignored, exclusive band end, weakened overlap check, `error` not raising, out_of_bounds True for missing — each failed a test.

- [x] **81.2** *(S)* Weeks and hours allocation flags.
      Files: `config/cleaning/cps/allocation/weeks.yaml`, `config/cleaning/cps/allocation/hours.yaml` (new), `pipeline.yaml`, dbt staging + yml, `test_cps_silver_pipeline.py`.
      Rules: `weeks_allocation` (`AllocationFlag`, `flag_column: QWKSWORK`, `allocation_key: weeks`) → `_prov_weeks_allocation_allocated`; `hours_allocation` (`QUHRSWORKLY`, `allocation_key: hours`) → `_prov_hours_allocation_allocated`; `not_allocated_codes: [0]`, one band 1962–2025 `allocated_codes: [1]`, `uncovered_years: error`; absent column → null flag + warning (D-42).
      Tests: from the real YAML, 1 → True, 0 → False, 7 → null with warning, absent column → all null.
      Methodology: updated: the two allocation YAMLs, `config/cleaning/cps/pipeline.yaml` (D-50).
      **Done (2026-12-23):** Steps `weeks_allocation` and `hours_allocation` after `wage_allocation`, reading `allocation/weeks.yaml` and `allocation/hours.yaml`; dbt staging carries both flags. Assumptions: `QWKSWORK`/`QUHRSWORKLY` stay out of `known_input_columns` (as `QINCWAGE`); the silver schema lists no `_prov_` columns; `source_profile.yaml` `available_flags` unchanged. Mutations: code 7 added to `allocated_codes`, hours step pointed at `QWKSWORK` — each failed a test.

- [x] **81.3** *(S)* `race3` from `RACE`.
      Files: `config/cleaning/crosswalks/cps_race_race3.csv` (new), `pipeline.yaml`, `cps_silver.py`, dbt staging + yml, `tests/unit/cleaning/test_race_crosswalk.py` (new), `test_cps_silver_pipeline.py`.
      Rules: step `race_bridge` (`CrosswalkMap`, `code_column: RACE`, `output_column: race3`, `Int8`); one band 1962–2025: 100 → 1, 200 → 2, every other code of the IPUMS `RACE` dictionary (`data/reference/ipums/cps/` extract dictionary, post-2003 multiracial codes included) → 3; `HISPAN` not read; null → null + `_prov_race_bridge_missing`; unmapped warns (D-46). `known_input_columns` + `RACE`.
      Tests: 100 → 1, 200 → 2, 300/651/801 → 3, null → null + flag, unknown code warns; every listed code maps to 1..3.
      Methodology: updated: `config/cleaning/crosswalks/cps_race_race3.csv`, `pipeline.yaml`, `cps_silver.py` (D-51).
      **Done (2026-12-23):** race3 via CrosswalkMap `race_bridge` and `config/cleaning/crosswalks/cps_race_race3.csv` (28 IPUMS RACE codes from the codebook: 100→1, 200→2, others→3); 999 is missing per D-55 (provisional, Q-9), null race3 with the missing flag; dbt accepted_values [1, 2, 3]. Mutations: CSV 651→2, deleted 830 row, output_dtype Int64, schema le=9, removed missing_values [999] — each failed a test.

- [x] **81.4** *(M)* Multi-key `CrosswalkMap` and the full `educ_years` table.
      Files: `src/cleaning/steps/crosswalk_map.py`, `config/cleaning/crosswalks/cps_educ_years.csv` (new), `pipeline.yaml`, `cps_silver.py`, dbt staging + yml, `tests/unit/cleaning/steps/test_crosswalk_map.py`, `tests/unit/cleaning/test_education_crosswalk.py`.
      Rules:
      - Optional `key_columns: list[str] = []` on `CrosswalkMap` (D-31): match on `code_column` + `key_columns` within the year range; `missing_values` apply to `code_column` only; a null key → null output, flag True, branch `key_missing`, no warning; overlap check per (code, keys); with no `key_columns` behaviour unchanged.
      - CSV `start_year,end_year,EDUC,sex,race3,educ_years,label`, all 6 sex × race3 cells listed (no wildcards). 1962–1991: 0/2 → 0, 11–14 → 1–4, 21/22 → 5/6, 31/32 → 7/8, 40 → 9, 50 → 10, 60 → 11, 70/72 → 12, 80 → 13, 90 → 14, 100 → 15, 110 → 16, 120/121 → 17, 122 → 18; group codes 10/20/30 → 2.5/5.5/7.5; same in every cell. 1992–2025: `aa_clean/cps_exper_post92.do:8-101`, per cell, with IPUMS↔grdatn map 0/2=00/31, 10=32, 20/30=33/34, 40=35, 50=36, 60=37, 71=38, 73=39, 81=40, 91/92=41/42, 111=43, 123=44, 124=45, 125=46; `female==0` → sex 1; `_race` 1/2/3 → race3 1/2/3.
      - Step `schooling_years` (`code_column: EDUC`, `key_columns: [sex, race3]`, `output_column: educ_years`, `missing_values: [1, 999]`, Float64) → `_prov_schooling_years_missing`. `educ4` unchanged.
      Tests: 2000 EDUC 111 sex 1/race3 1 → 16.17 and the do-file's value for sex 2/race3 2; EDUC 125 one more cell from the do-file; 1985 EDUC 110 → 16.0 in every cell; null `race3` → null + flag; completeness: every EDUC code with an `educ4` value has all 6 cells in both eras; existing `CrosswalkMap` tests unchanged.
      Methodology: updated: `config/cleaning/crosswalks/cps_educ_years.csv`, `pipeline.yaml`, `cps_silver.py` (D-51).
      **Done (2026-12-23):** CrosswalkMap gained optional key_columns (null key → null, flag True, branch key_missing, no warning; overlap per (code, keys)); `cps_educ_years.csv` has 252 rows, all 6 sex × race3 cells in both eras; post-92 values checked against `cps_exper_post92.do`; codes sharing a grdatn line (0/2, 20/30, 91/92) use it; step `schooling_years` after `race_bridge`; silver `educ_years` Float64 0–18. Mutations: join on code only, key_missing branch removed, overlap by code only, CSV 111/2/2 16.04→16.14 — each failed a test.

- [x] **81.5** *(S)* Potential experience `pexp`.
      Files: `src/cleaning/custom_functions.py`, `pipeline.yaml`, `cps_silver.py`, dbt staging + yml, `tests/unit/cleaning/test_custom_functions.py`, `test_cps_silver_pipeline.py`.
      Rules: `potential_experience(df, ctx, school_offset=7, earliest_work_age=17)`: `pexp = max(min(age − educ_years − school_offset, age − earliest_work_age), 0)` (`aa_clean/clean7909km.do:103`, `cps_exper_post92.do:104`); `age` after `age_topcode`; null `educ_years` → null; no rounding; `FunctionStep` `potential_experience`, `required_columns: [age, educ_years]`, `produced_columns: [pexp]`, after `age_topcode` and `schooling_years`.
      Tests: (30, 16) → 7; (18, 0) → 1; (17, 12) → 0; (25, 11.99) → 6.01; (90, 17.83) → 65.17; null → null.
      Methodology: updated: `pipeline.yaml`, `cps_silver.py` (D-51).
      **Done (2026-12-23):** FunctionStep `potential_experience` after `age_topcode` and `schooling_years`; a null educ_years is restored explicitly because min_horizontal skips nulls; silver `pexp` Float64, nullable, ge=0, no upper bound. Mutations: offset 7→6, min with age−17 removed, floor lowered to −100, null → 0.0 — each failed a test.

- [x] **81.6** *(M)* FTFY flags `full_year`, `full_time`, `full_time_self`.
      Files: `src/cleaning/steps/band_flag.py` (new), `src/cleaning/steps/membership_flag.py`, registry, `pipeline.yaml`, `cps_silver.py`, dbt staging + yml, `tests/unit/cleaning/steps/test_band_flag.py` (new), `test_membership_flag.py`, `test_registry.py`, `test_cps_silver_pipeline.py`, `test_cps_silver.py`.
      Rules:
      - `full_year`: `MembershipFlag` on `WKSWORK2`, true [4,5,6], false [0,1,2,3], missing [9], all years.
      - `BandFlag(name, column, min_value=None, max_value=None, output_column)`: True inside, False outside, null for null source; branches `true`, `false`, `missing`; no rows dropped. `full_time`: `BandFlag` on `usual_hours`, `min_value: 35`.
      - `full_time_self`: `MembershipFlag` on `FULLPART`, true [1], false [0, 2], missing [9]. New optional `absent_column: "error"|"null"` on `MembershipFlag` (default `error`); under `null` the column is left out of `required_columns` and an absent column gives an all-null flag, branch `column_absent`, a warning (D-42 pattern).
      - No `ftfy` column, no `_prov_ftfy_years`; a `pipeline.yaml` comment says silver carries flags and weights only and gold computes the FTFY-equivalent as Σ`wgt_hrs` / 2080 per cell. `known_input_columns` + `WKSWORK2`, `FULLPART`.
      Tests: `WKSWORK2` 3 → False, 4 → True, 0 → False, 9 → null; hours 34 → False, 35 → True, null → null; `max_value` bound; `FULLPART` 1 → True, 2 → False, 9 → null, absent → null + warning, absent under `error` raises; a 1975 row: `full_year` set, `full_time` null.
      Methodology: updated: `pipeline.yaml`, `cps_silver.py` (D-49).
      **Done (2026-12-23):** New `BandFlag` step (inclusive bounds, rejects no bounds and min > max); `MembershipFlag` gained `absent_column` (YAML string "null"; branch `column_absent` only on that path); steps full_year, full_time (after hours_topcode), full_time_self with FULLPART absent → null + warning; dbt does not select FULLPART. Mutations: min > for >=, max < for <=, null → False, absent branch inverted, required_columns ignoring absent_column, full_year codes shifted — each failed a test.

- [x] **81.7** *(S)* Labour-supply weights.
      Files: `src/cleaning/steps/derived_weights.py`, `pipeline.yaml`, `cps_silver.py`, dbt staging + yml, `tests/unit/cleaning/steps/test_derived_weights.py`.
      Rules: optional `hours_column="UHRSWORKLY"`; step `labor_supply_weights` (`weeks_column: weeks_worked`, `hours_column: usual_hours`) → `wgt_wks`, `wgt_hrs`, `wgt_hrs_ft` (aa_clean §10, D-32), last of the labour steps; null input → null product with the existing warning.
      Tests: `ASECWT` 100, weeks 50, hours 40 → 5000 / 200000 / 4000; null hours → null `wgt_hrs`; default still reads `UHRSWORKLY`.
      Methodology: updated: `pipeline.yaml`, `cps_silver.py` (D-52).
      **Done (2026-12-23):** DerivedWeightsStep gained hours_column (default UHRSWORKLY; no prior pipeline user); `labor_supply_weights` sits after full_time_self and before deflator_merge (source_code_suffix stays last, D-36); weight column ASECWT, wgt_hrs_ft = ASECWT × hours; production-YAML test: pre-1976 and 999 hours give null weights. Mutations: hours_column ignored, null-warning branch disabled — each failed a test; null products follow from Polars null propagation and are asserted.
- [x] **81.R** *(S)* Review fixes of phase EP-81 (round 1, `reviews/EP-81-round-1.md`).
      Fixes: `RangeCheck` rejects `min_value > max_value`; tests for its `validate_context` branches (bad `uncovered_years`, non-Polars dtype, wrong band keys); `DerivedWeightsStep` default `hours_column` is `usual_hours` (user's decision, D-52) and its docstring is current; `CrosswalkMap.key_columns` is `Collection[str] = ()`; all 84 values of 1992+ `educ_years` pinned against a hand transcription of `cps_exper_post92.do`.
      Updated tests: `test_derived_weights.py` (`test_default_hours_column_is_usual_hours`, `test_derives_all_three_weighted_products`, `test_default_weeks_column_reads_the_bridged_column_not_wkswork1`), `test_range_check.py` (bad bands, uncovered_years, dtype, band keys), `test_education_crosswalk.py` (`test_educ_1_and_999_are_missing`, `test_post_1992_educ_years_match_the_do_file`), `test_cps_silver_pipeline.py` (allocation flags parametrized on step name).
      **Done (2026-12-23):** Mutations: min > max check weakened, default back to UHRSWORKLY, CSV 111/1/1 16.17→16.18 — each failed a test. Round 2 (`reviews/EP-81-round-2.md`, no must-fix): the educ_years tests also pin each era's end year and compare the whole table with `pytest.approx`; mutation end_year 2025→2024 failed two tests.
