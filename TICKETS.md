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

## Phase EP-83 — CPS real wages

Commit prefix: `EP-83`

Decisions: D-59 (annual wage from `INCLONGJ`+`OINCWAGE` from 1988; multiplier only on real
topcodes, none from 2010; missing codes → null), D-60 (PCE, base 2008, rebuilt 1961–2024),
D-61 (wage rates and flags in silver), D-62 (aa_clean quirks fixed). User inputs: `OINCWAGE`
backfill (83.1), per-year multiplier on/off lists and thresholds (83.2, 83.3), codebook codes
(83.3), deflator index values (83.4). Synthetic tests do not wait for them.

- [ ] **83.1** *(S)* `INCLONGJ` and `OINCWAGE` in the IPUMS request and the bronze contract.
      Files: src/config/sources.py, config/parsing/ipums/cps.yaml
      Rules:
      - Add `INCLONGJ` and `OINCWAGE` to `CPS_VARS` (`SRCEARN` is already there).
      - Add `OINCWAGE` to `expected_columns` only after the user confirms the backfill (a column is added once every year holds it).
      Tests: the parsing-config tests: a synthetic year lacking `OINCWAGE` is invalid.
      Methodology: updated: src/config/sources.py, config/parsing/ipums/cps.yaml (D-59).
      **Part 1 done (2026-12-23):** `INCLONGJ`, `OINCWAGE` added to `CPS_VARS`; `INCLONGJ` was already in `expected_columns`. Test tests/unit/config/test_sources.py; mutation: removing `OINCWAGE` from `CPS_VARS` fails it. Open: `OINCWAGE` in `expected_columns` after the user's backfill.

- [x] **83.2** *(M)* Topcode mechanics: missing codes, year range, multiplier per year; `INCWAGE` before 1988.
      Files: src/cleaning/steps/topcode_adjuster.py, src/cleaning/context.py, config/cleaning/cps/topcode/wage.yaml, config/cleaning/cps/pipeline.yaml, src/schemas/silver/cps_silver.py
      Rules:
      - `TopcodeConfig`: a `bands` entry may carry `multiplier`; a `per_year` value is a threshold or `{threshold, multiplier}`; the top-level `multiplier` is the default.
      - `TopcodeAdjuster(missing_values=[...])`: a listed code → null output, null `_prov_{name}_hit`, `_prov_{name}_missing` True, branch `missing_code`; otherwise `_prov_{name}_missing` False (D-59, D-27).
      - `TopcodeAdjuster(year_range={start_year, end_year})`: rows outside → null output and hit, branch `outside_year_range`, no uncovered warning.
      - Step `wage_topcode`: `year_range` 1962–1987, `missing_values` [99999998, 99999999]; `wage.yaml` keeps the 1962–1987 bands with multipliers per the user's list; its 1988+ MAXWG `per_year` block is removed.
      - The `wage_annual_nom` description loses "provisional (D-35)".
      Tests: a missing code under `exact` and `gte`; the 1987/1988 edge; a band with multiplier 1.0 hits but keeps the value; a malformed `per_year` rejected; the collapse test in tests/unit/cleaning/test_context.py replaced.
      Methodology: updated: config/cleaning/cps/topcode/wage.yaml, config/cleaning/cps/pipeline.yaml, src/schemas/silver/cps_silver.py (D-59).
      **Done (2026-12-23):** `TopcodeAdjuster` gained `missing_values` and `year_range` (branches `missing_code`, `outside_year_range`, always reported); bands and `per_year` entries carry an optional multiplier; unknown `per_year` keys are rejected. `wage_topcode` covers 1962–1987 with missing codes 99999998/99999999; the 1988+ MAXWG block left `wage.yaml`. Assumptions: `_prov_{name}_missing` is written only with both `output_column` and `missing_values`; it is not a schema field (`_prov_*` pass through); a missing code never matches; out-of-range rows have `_missing` False. The 1.5 stays on every pre-1988 band until the user's IPUMS check (user's call). The deliberate-failure collapse test was replaced by `test_wage_topcode_covers_1962_to_1987_only`, since the MAXWG anomaly came from applying MAXWG to all of `INCWAGE` (D-59). Mutations: missing match off, year range off, band multiplier ignored, unknown-key check removed, per_year multiplier ignored — each failed its test.

- [x] **83.3** *(M)* Annual wage from components from survey year 1988.
      Files: src/cleaning/wages.py (new), src/cleaning/custom_functions.py, config/cleaning/cps/topcode/wage_longest_job.yaml (new), config/cleaning/cps/topcode/wage_other.yaml (new), config/cleaning/cps/pipeline.yaml, src/schemas/silver/cps_silver.py
      Rules:
      - Step `longest_job_topcode` (TopcodeAdjuster): `INCLONGJ` → `wage_longest_job_nom`, key `wage_longest_job`, `gte`; MAXER 99999 (1988–95), 150000 (1996–2002), 200000 (2003–09) (`clean7909km.do:526-547`), the user's values for 2010–2025; `year_range` 1988–2025; `missing_values` per the codebook.
      - Step `other_wage_topcode`: `OINCWAGE` → `wage_other_nom`, key `wage_other`, MAXWG (`clean7909km.do:549-570`) plus the user's 2010–2025 values; same parameters otherwise.
      - Multipliers per year from the user's list; 2010+ is 1.0 by rule (D-59).
      - FunctionStep `wage_annual_from_components`, params `{first_year: 1988, wage_srcearn_codes: [...]}`. For survey year ≥ 1988: `wage_annual_nom` = `wage_longest_job_nom` if `SRCEARN` is a wage code (else 0) + `wage_other_nom` (`clean7909km.do:588`); null if a needed component is null; `_prov_wage_topcode_hit` and `_prov_wage_topcode_missing` are the needed components' flags OR'd. Rows before 1988 unchanged.
      - `known_input_columns` gains `INCLONGJ`, `OINCWAGE`, `SRCEARN`. New schema columns `wage_longest_job_nom`, `wage_other_nom` (Float64 ≥ 0, nullable).
      Tests: hand-worked rows for 1988, 1996, 2003, 2010; a self-employed longest job contributes 0; a missing code in either component; a 1987 row unchanged.
      Methodology: updated: config/cleaning/cps/topcode/wage_longest_job.yaml, config/cleaning/cps/topcode/wage_other.yaml, config/cleaning/cps/pipeline.yaml, src/schemas/silver/cps_silver.py (D-59).
      **Done (2026-12-23):** steps `longest_job_topcode`, `other_wage_topcode` (MAXER/MAXWG checked against `clean7909km.do:526-570`) and `wage_annual_from_components` in `src/cleaning/wages.py`; schema columns `wage_longest_job_nom`, `wage_other_nom`. Placeholders until the user's data (user's call, TODO in yaml): no thresholds for 2010–2025 (warning), 1.5 on 1988–2009, `SRCEARN` wage code [1] and missing codes [99999998, 99999999] as IPUMS conventions not checked against the codebook. Assumptions: `INCLONGJ`, `OINCWAGE`, `SRCEARN` are required, so a bronze year without the `OINCWAGE` backfill raises; a null `SRCEARN` is not a wage code; the hit flag is null when the wage is null; a missing `INCLONGJ` with non-wage `SRCEARN` is not flagged. Mutations: non-wage job counted, missing flag dropped from the OR, first year 1980, null-wage guard removed (survived, test added), non-wage hit not ignored — each failed a test.

- [x] **83.4** *(S–M)* Deflator tables rebuilt for 1961–2024.
      Files: src/cleaning/context.py, config/cleaning/cps/deflators/cpi.yaml, config/cleaning/cps/deflators/gdp_pce.yaml, src/schemas/silver/cps_silver.py
      Rules:
      - `DeflatorTableConfig.base_year: int` required; a validator raises unless `values[base_year] == 1.0`.
      - Both tables cover income years 1961–2024, 1962 included; value = `index[2008] / index[year]` from the user's vintage; the yaml header names source and vintage; `uncovered_years: error`.
      - Schema descriptions say "base year 2008" and drop "null after 2008"; a test pins description == yaml `base_year` (D-26).
      Tests: the validator; lookup on `YEAR-1` for survey years 1963 and 2025; an uncovered year errors; the stored 1982 PCE value.
      Methodology: updated: config/cleaning/cps/deflators/cpi.yaml, config/cleaning/cps/deflators/gdp_pce.yaml, src/schemas/silver/cps_silver.py (D-26, D-60).
      **Done (2026-12-23):** `DeflatorTableConfig.base_year` is required and `values[base_year]` must be 1.0; both yamls have `base_year: 2008`. The values stay as they were, with `uncovered_years: warning` and a TODO for the user's one-vintage 1961–2024 values (user's call); then `uncovered_years: error` and "null after 2008" leaves the descriptions. Tests pin the validator, the description against `base_year` and the 1982 PCE value. Mutations: validator disabled, yaml `base_year` 2009 — each failed a test; the required field is pydantic's and was not mutated.

- [x] **83.5** *(M)* Nominal and real weekly and hourly wages.
      Files: src/cleaning/wages.py, src/cleaning/custom_functions.py, config/cleaning/cps/pipeline.yaml, src/schemas/silver/cps_silver.py
      Rules:
      - FunctionStep `wage_rates` after `deflator_merge`, before `source_code_suffix`; params `{deflator_column: gdp_pce_deflator}` (D-60).
      - `wage_nom_wk = wage_annual_nom / weeks_worked` where both > 0, any class of worker; else null. `wage_nom_hr = wage_nom_wk / usual_hours`, null when hours are null.
      - `wage_real_wk`, `wage_real_hr` = nominal × deflator, no rounding. New columns Float64 > 0, nullable.
      Tests: hand-worked values; weeks 0 → null; null hours → weekly but no hourly; a pre-1976 row with bridged weeks and hours; a self-employed row with a wage.
      Methodology: updated: config/cleaning/cps/pipeline.yaml, src/schemas/silver/cps_silver.py (D-26, D-61).
      **Done (2026-12-23):** FunctionStep `wage_rates` in `src/cleaning/wages.py` after `deflator_merge`; schema columns `wage_nom_wk`, `wage_nom_hr`, `wage_real_wk`, `wage_real_hr` (Float64 > 0, nullable). Assumptions: hours null or ≤ 0 give no hourly wage but keep the weekly; a null deflator (income years after 2008 until the user's values) gives null real wages with no warning from this step; class of worker is not read. Mutations: wage > 0 dropped, hours > 0 → not null, real hourly without the deflator — each failed a test.

- [x] **83.6** *(M)* Rate topcode flags and the hourly cap (aa_clean §12.2, §12.4).
      Files: src/cleaning/wages.py, config/cleaning/cps/pipeline.yaml, src/schemas/silver/cps_silver.py
      Rules:
      - FunctionStep `wage_rate_topcode` after `wage_rates`, params `{topcode_keys: [wage, wage_longest_job, wage_other]}`.
      - Per survey year T = sum of thresholds of the keys covering that year (the `wage.yaml` value before 1988, 90000 for 1962–64; MAXER + MAXWG from 1988); m = the covering band's multiplier; keys disagreeing on m raise; an uncovered year raises.
      - `_prov_wage_rate_topcode_wk = wage_nom_wk > T·m/40`, `_prov_wage_rate_topcode_hr = wage_nom_hr > T·m/1400`, strict, null when the rate is null (`clean7909km.do:578-581`).
      - Where the hourly flag is True, `wage_nom_hr := T·m/1400` and `wage_real_hr` is recomputed, in every year on survey-year bands (D-62). Weekly is not capped.
      Tests: boundaries 1964/1965, 1967/1968, 1987/1988, 2009/2010; equal to threshold not flagged; the cap value; disagreeing multipliers raise.
      Methodology: updated: config/cleaning/cps/pipeline.yaml, src/schemas/silver/cps_silver.py (D-61, D-62).
      **Done (2026-12-23):** FunctionStep `wage_rate_topcode` writes `_prov_wage_rate_topcode_wk/_hr` and caps `wage_nom_hr` at T·m/1400 with `wage_real_hr` recomputed, in every survey year. Assumptions: m is the covering band's own multiplier, else the default; a year no key covers gives null flags, no cap and a warning (an `error` policy raises) — that is 2010+ until the user's thresholds; a year covered by only some keys uses those keys alone, with no partial-coverage check; a `deflator_column` kwarg defaults to `gdp_pce_deflator`. Mutations: weekly `>` → `>=`, real hourly not recomputed, multiplier-disagreement check off, uncovered default 1e12 — each failed a test; the hourly `>`, the error policy and the year boundaries were not mutated.

- [x] **83.7** *(S)* Bottom-code flags (aa_clean §12.3).
      Files: src/cleaning/wages.py, config/cleaning/cps/pipeline.yaml, src/schemas/silver/cps_silver.py
      Rules:
      - FunctionStep `wage_bottom_code` as two steps: `wage_low` `{deflator_key: gdp_pce, dollar_year: 1982, weekly: 40, hourly: 1.0, suffix: ""}` and `wage_low_km` `{..., weekly: 67, hourly: 1.675, suffix: _km}`.
      - Weekly flag = `wage_nom_wk × gdp_pce_deflator < weekly × deflators["gdp_pce"][1982]`; hourly uses the uncapped `wage_nom_wk / usual_hours`; the same thresholds every year (the 3.615 typo fixed, D-62); null when the rate or deflator is null (D-61).
      - New Boolean columns `wage_low_wk`, `wage_low_hr`, `wage_low_wk_km`, `wage_low_hr_km`.
      Tests: above, below and at the threshold; a survey-1977 row; null inputs.
      Methodology: updated: config/cleaning/cps/pipeline.yaml, src/schemas/silver/cps_silver.py (D-61, D-62).
      **Done (2026-12-23):** FunctionStep `wage_bottom_code` as steps `wage_low` and `wage_low_km` after `wage_rate_topcode`; Boolean nullable columns `wage_low_wk`, `wage_low_hr`, `wage_low_wk_km`, `wage_low_hr_km`. Assumptions: the step reads `gdp_pce_deflator` directly; strict `<` on base-year dollars (`clean7909km.do:588-604`); the hourly flag is null when hours are null or ≤ 0. Mutations: weekly `<` → `<=`, hourly from the capped `wage_nom_hr`, threshold without the 1982 deflator — each failed tests.

- [x] **83.8** *(S)* dbt staging and a synthetic run of the full window.
      Files: dbt/models/staging/stg_cps_asec.sql, dbt/models/staging/_stg__models.yml, dbt/models/sources.yml
      Rules:
      - Stage every new column in lowercase (D-37), plus `inclongj`, `oincwage`, `srcearn`; update the `wage_annual_nom` and deflator descriptions.
      - An integration test runs `pipeline.yaml` on synthetic survey years 1962, 1963, 1976, 1987, 1988, 1996, 2009, 2010, 2025 (donors for pre-1976); each yields non-null real wages and flags and passes `validate_cps_silver`.
      Tests: tests/unit/cleaning/test_pipeline_integration.py; `dbt parse` through gate.sh.
      Methodology: unchanged.
      **Done (2026-12-23):** staged the new wage columns, `_prov_` flags and `inclongj`, `oincwage`, `srcearn` in lowercase with descriptions; updated the `wage_annual_nom`, deflator and source descriptions. `test_production_pipeline_full_window_passes_silver_schema` runs `pipeline.yaml` on survey years 1962, 1963, 1976, 1987, 1988, 1996, 2009, 2010, 2025 and validates silver. Placeholder states are constants to flip when the user's data land: `UNDEFLATED_SURVEY_YEARS = {1963, 2010, 2025}` (no deflator for income year 1962 yet), `LAST_TOPCODE_SURVEY_YEAR = 2009`. No mutations: the test pins data states, not a new rule.

- [x] **83.R** *(M)* Review fixes of phase EP-83.
      Files: src/cleaning/steps/topcode_adjuster.py, src/cleaning/wages.py, config/cleaning/cps/pipeline.yaml, config/cleaning/cps/deflators/gdp_pce.yaml, tests
      Rules: round 1 (`reviews/EP-83-round-1.md`, on Sonnet): a `gte` hit becomes threshold × multiplier (D-63); the PCE source is T1.1.4 line 2; `wage_rate_topcode` takes `topcode_key_groups` and raises on a group covering a year only partly; `deflator_column` explicit in `wage_rate_topcode` and `wage_bottom_code`.
      Tests: updated tests/unit/cleaning/steps/test_topcode_adjuster.py (four `gte` expectations now threshold × m), tests/unit/cleaning/test_wages.py (a 2010 component row, the 2009 side of the boundary, partial coverage, `gte` replacement, the typo test renamed), tests/unit/cleaning/test_pipeline_integration.py (`INCWAGE` differs from the components; 51 weeks for `WKSWORK2` 6 before 1976).
      Methodology: updated: config/cleaning/cps/pipeline.yaml, config/cleaning/cps/deflators/gdp_pce.yaml (D-63).
      **Done (2026-12-23):** mutations: `gte` using the value → 5 tests failed; partial-coverage check off → its test failed.
      Round 2 (`reviews/EP-83-round-2.md`, on Opus): a `gte` hit with multiplier 1.0 keeps its value (D-64); the rule is in the `TopcodeAdjuster` docstring and the `wage.yaml` header; the multi-key test input is 150000 so a wrong key fails; partial coverage compares key sets (`TopcodeConfig` already rejects overlapping bands). Mutations: the m ≠ 1.0 condition dropped and `topcode_key='wage'` — each failed its test.
