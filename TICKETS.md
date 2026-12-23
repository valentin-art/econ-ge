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

## Phase EP-79 — CPS wage sample

Commit prefix: `EP-79`. Decisions: D-20, D-27, D-28, D-33, D-39..D-43 (79.0 recorded them).

- [x] **79.1** *(S)* `AllocationConfig` sub-context loaded from `allocation/*.yaml`.
      Files: `src/cleaning/context.py`, `config/cleaning/cps/allocation/wage.yaml`
      Rules:
      - `AllocationConfig` (frozen, `extra="forbid"`): `not_allocated_codes: tuple[int, ...]`; `bands: tuple[AllocationBand, ...]`, each `{start_year, end_year, allocated_codes}`, inclusive, on survey `YEAR`; `uncovered_years: UncoveredYears`.
      - Validation raises `ValueError` naming the file when `bands` is empty, a band has start > end, two bands overlap, `allocated_codes` is empty or intersects `not_allocated_codes`.
      - `CleaningContext.allocation` is a read-only mapping keyed by file stem (like `topcode`), `{}` when `config_dir/allocation/` is missing; it enters `compute_hash()`.
      - `wage.yaml` (D-41): `not_allocated_codes: [0]`, one band 1962–2025 `allocated_codes: [1, 2, 3]`, `uncovered_years: error`. Source: `aa_clean/` §5, IPUMS `QINCWAGE` dictionary.
      Tests: valid YAML loads; each invalid case raises; a changed code changes `compute_hash()`; no `allocation/` gives `{}`.
      Methodology: updated: `config/cleaning/cps/allocation/wage.yaml`, `src/cleaning/context.py` (D-41, D-42)
      Done when: `CleaningContext.from_config(config/cleaning/cps)` exposes `allocation["wage"]` with the agreed band.
      **Done (2026-12-23):** `AllocationBand`/`AllocationConfig` and `CleaningContext.allocation` (loaded via `_load_yaml_models`, hashed with `model_dump(mode="json")` like `topcode`) plus `wage.yaml`. Assumptions: file names come from the loader's ValidationError wrapper; overlap is checked on sorted spans after per-band checks. Tests written by `test-writer` at the user's request (5 tests in `test_context.py`). Hand mutations, each failing a test: codes `[1,2]` in `wage.yaml`; wrong load directory; each of the five validation checks disabled; path dropped from the loader error; `allocation` removed from `compute_hash`.

- [x] **79.2** *(M)* `AllocationFlag` step `wage_allocation` in `pipeline.yaml`.
      Files: `src/cleaning/steps/allocation_flag.py`, `src/cleaning/steps/registry.py`, `config/cleaning/cps/pipeline.yaml`
      Rules:
      - `AllocationFlag(name, flag_column="QINCWAGE", allocation_key="wage")`; `required_columns = {"YEAR"}` (the flag column deliberately not required); `produced_columns = {f"_prov_{name}_allocated"}`; `validate_context` reports a missing `allocation_key`; null `YEAR` raises (D-19).
      - Column present: a code in the year's band's `allocated_codes` → True, in `not_allocated_codes` → False, null → null (branch `flag_null`), other → null (branch `unknown_code`) plus a warning listing the codes.
      - Year in no band: `uncovered_years: error` raises; `warning` → null (branch `no_band_for_year`) plus a warning.
      - Column absent: all-null Boolean (branch `flag_column_absent`) plus a warning naming the column and years; never an error (D-42).
      - `n_out == n_in`; `INCWAGE`, `QINCWAGE`, `YEAR` unchanged. Branches `allocated`, `not_allocated`, `flag_null`, `unknown_code`, `no_band_for_year`, `flag_column_absent`. Docstring documents the `_prov_` column domain.
      - Registry `"AllocationFlag"`; `pipeline.yaml` step `name: wage_allocation, type: AllocationFlag, flag_column: QINCWAGE, allocation_key: wage` after `wage_topcode`, before `source_code_suffix`.
      Tests: `YEAR=1975`, `QINCWAGE=[0,1,2,3,null,7]` → `[F,T,T,T,null,null]`, branch counts 1/3/1/1; frame without `QINCWAGE` → all null + warning; `YEAR=2026` raises; null `YEAR` raises; `run_cps_silver_pipeline` on two synthetic years, one without `QINCWAGE`, shows different `branches_taken` per year in `_RUN_REPORT.json`.
      Methodology: updated: `config/cleaning/cps/pipeline.yaml` (D-40, D-41, D-42)
      Done when: the step runs from `pipeline.yaml` on synthetic data and `RunReport` shows the per-year branches.
      **Done (2026-12-23):** `AllocationFlag` in `allocation_flag.py`, registered, wired as `wage_allocation` after `wage_topcode` (before `deflator_merge`, hence before `source_code_suffix`). Mode switched to TESTS=agent by the user: `developer` wrote 9 tests in `test_allocation_flag.py` and a two-year pipeline test (2000 with `QINCWAGE`, 2005 without); `test_production_universe_filters_at_every_boundary` gained the new `_prov_` column. Assumptions: absent column reports only `flag_column_absent`; `no_band_for_year` counts rows and wins over a code's mapping; the flag column is not cast. Hand mutations, each failing a test: `in_band` dropped; fixed codes instead of the band's; flag column required; `error` policy never raising; null-`YEAR` check removed; unknown codes mapped to False.

- [x] **79.3** *(M)* `MembershipFlag` step and the class-of-worker flags.
      Files: `src/cleaning/steps/membership_flag.py`, `src/cleaning/steps/registry.py`, `config/cleaning/cps/pipeline.yaml`
      Rules:
      - `MembershipFlag(name, column, true_values, output_column, missing_values=())`; `required_columns={column}`, `produced_columns={output_column}`; empty `true_values` or overlap with `missing_values` raises at construction; `fingerprint` sorts both lists like `MembershipFilter`.
      - Value in `true_values` → True; in `missing_values` or null → null; else False. `n_out == n_in`; `column` unchanged. Branches `true`, `false`, `missing`.
      - `pipeline.yaml` after `core_demographics`, `known_input_columns` gains `CLASSWLY` (D-39): `wage_worker` {20,22,24,25,27,28} missing [99]; `self_employed` {10,13,14} missing [99]; `government_worker` {24,25,27,28} missing [20, 99]. 0 and 29 → False. No rows dropped (D-20, D-30).
      - Source: `aa_clean/` §9.1 (`wageworker`/`selfemp`), `src/harmonization/cps_tables.py:305-306`.
      Tests: `CLASSWLY=[0,10,13,14,20,22,24,25,27,28,29,99,null]` with each flag's expected values; construction errors; production-pipeline frames and `_bronze` gain `CLASSWLY`; the D-30 boundary test still drops nothing on `CLASSWLY`.
      Methodology: updated: `config/cleaning/cps/pipeline.yaml` (D-39, D-40)
      Done when: the flags run from `pipeline.yaml` on synthetic data and each code's value is pinned by a test.
      **Done (2026-12-23):** `MembershipFlag` in `membership_flag.py`, registered; three `CLASSWLY` flags after `core_demographics`, `CLASSWLY` in `known_input_columns`. Tests (TESTS=agent): `test_membership_flag.py` (7), a registry assertion, a production flag test in `test_pipeline_integration.py`; synthetic frames in `test_pipeline_integration.py`, `test_cps_silver_pipeline.py` and `tests/unit/jobs/test_clean_cps_silver.py` gained `CLASSWLY`. Assumption: the `missing` branch counts null and `missing_values` together. Hand mutations, each failing a test: `missing_values` ignored; empty `true_values` check off; overlap check off; `fingerprint` unsorted; `government_worker` missing `[99]` only. Dropping the explicit null test is an equivalent mutant (Polars `is_in` on null gives null).

- [x] **79.4** *(S)* Silver schema and dbt staging carry the new flags.
      Files: `src/schemas/silver/cps_silver.py`, `dbt/models/staging/stg_cps_asec.sql`, `dbt/models/staging/_stg__models.yml`
      Rules:
      - `CpsSilverRow` gains `wage_worker`, `self_employed`, `government_worker`: `bool | None`, `pl.Boolean`, each with a one-line description.
      - Staging selects them and `_prov_wage_allocation_allocated`, unquoted lowercase (D-37), each described in `_stg__models.yml`; `qincwage` stays.
      - `validate_cps_silver` rejects a non-Boolean flag.
      Tests: `tests/unit/schemas/test_cps_silver.py` (valid frame passes; string `wage_worker` fails); `dbt parse` in the gate.
      Methodology: updated: `src/schemas/silver/cps_silver.py` (D-40, D-28, D-32)
      Done when: `dbt parse` passes; the user materialises `cps_silver` and staging once on real data and records `QINCWAGE` counts by survey year (D-41).
      **Done (2026-12-23):** `CpsSilverRow` gained the three Boolean flags; staging selects them and `_prov_wage_allocation_allocated` with descriptions; `qincwage` kept. Tests (TESTS=agent): `_valid_df` carries the flags, `test_rejects_non_boolean_class_flag`. Assumptions: `_prov_` columns already pass as superfluous, so the allocation flag stays out of `CpsSilverRow`; `dbt/models/sources.yml` untouched. Hand mutation: `wage_worker` as `str` failed 5 schema tests. Left for the user: materialise `cps_silver` and staging on real data and count `QINCWAGE` by survey year.

- [x] **79.R** *(S)* Review fixes of phase EP-79.
      Files: `src/cleaning/steps/membership_flag.py`, `src/cleaning/steps/allocation_flag.py`, `src/cleaning/context.py`, `src/schemas/silver/cps_silver.py`, `config/cleaning/cps/pipeline.yaml`, `dbt/models/staging/_stg__models.yml`
      Rules: `MembershipFlag.false_values`; a non-null code in no list → False, branch `unexpected`, warning with the codes; overlap among the three lists raises; `fingerprint` includes `false_values` (D-44). CPS `false_values`: `wage_worker` [0,10,13,14,29], `self_employed` [0,20,22,24,25,27,28,29], `government_worker` [0,10,13,14,22,29]. Absent `QINCWAGE` reports all six branch keys.
      Methodology: updated: `config/cleaning/cps/pipeline.yaml` (D-44), `src/schemas/silver/cps_silver.py` (description only)
      **Done (2026-12-23):** round 1 (Sonnet medium, 1 must-fix, 8 cheap-fix, 1 decision → D-44). Updated tests: `test_pipeline_integration.py` (all 13 `CLASSWLY` codes through `pipeline.yaml`), `test_membership_flag.py` (`false_values`, `unexpected`, fingerprint), `test_allocation_flag.py` (production config 1975 and 2026, six keys when absent), `test_registry.py`, `test_context.py` (code change alters hash). Descriptions of `wage_worker` and the allocation flag corrected; `context.py` docstrings name `allocation`. Hand mutations, each failing a test: `unexpected` fixed at 0; `false_values` out of `fingerprint`; `flag_column_absent` at 0.
      **Round 2 (2026-12-23, Opus):** review of the fixes had 1 must-fix, 2 cheap-fix. The production class-of-worker test now asserts `unexpected == 0` and no warnings for the three flags, pinning the D-44 `false_values`; docstring wrap in `context.py`; import order and a `PRODUCTION` constant in `test_allocation_flag.py`; a comment that `unexpected` is a subset of `false`. Hand mutation: 29 removed from `wage_worker` `false_values` failed the production test.
