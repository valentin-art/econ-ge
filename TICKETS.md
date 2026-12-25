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

## Phase EP-84 — CPS wage marts

Commit prefix: `EP-84`. Tests: written by the agent (`TESTS=agent`).

Decisions: D-65 (PCE vintage), D-66 (1988+ allocation flag), D-67 (wage marts), D-68 (settings),
D-69 (labour supply), D-70 (longest-job earnings), D-71 (2014 split sample), D-72 (`EDUC` 73),
D-73 (labour supply from 1963).

- [x] **84.1** *(S)* PCE deflator for income years 1961–2024.
      Files: config/cleaning/cps/deflators/gdp_pce.yaml, config/cleaning/cps/pipeline.yaml (comment), src/schemas/silver/cps_silver.py (description), dbt/models/staging/_stg__models.yml (description), tests/unit/cleaning/{test_context,test_wages,test_pipeline_integration}.py
      Rules:
      - All values are index[2008] / index[year] from FRED DPCERG3A086NBEA, 1961–2024, 1962 included, unrounded; 2008 = 1.0. The header names series, source and download date; the TODO goes.
      - `uncovered_years: error`: an income year outside the table raises.
      - The `gdp_pce_deflator` descriptions no longer say "null after 2008". The CPI table is unchanged.
      Tests: 1962 = 89.170/15.886 = 5.613118; 1982 = 89.170/44.771 = 1.991691; 2024 = 89.170/123.662 = 0.721078; exactly the 64 years; survey year 2026 raises. The yaml-equals-cps_tables assert is dropped for PCE only.
      Hand mutations: drop 1962; invert one tested ratio; policy back to `warning`.
      Methodology: updated: config/cleaning/cps/deflators/gdp_pce.yaml, config/cleaning/cps/pipeline.yaml (comment), src/schemas/silver/cps_silver.py (description) (D-60, D-63, D-65)
      **Done (2026-12-25):** the 64 values are generated from the downloaded series and equal it exactly. The low-wage thresholds read the 1982 value from the table, so they moved with it ($40 is now 79.67 in 2008 dollars, was 81.34). `cps_tables.GDP_PCE_DEFLATOR` and `KM_1982_DEFLATOR_REF` stay as the aa_clean transcription. Outside the file list: a stale docstring phrase in `src/cleaning/steps/deflator_merge.py`.
      Mutations: 1962 dropped, the 1982 ratio inverted, the policy back to `warning`; each failed `test_production_pce_deflator_is_the_d65_vintage` and one more test.

- [x] **84.2** *(M)* Wage allocation flag from the components, survey year 1988+.
      Files: src/cleaning/{wages,custom_functions}.py, config/cleaning/cps/{pipeline,source_profile}.yaml, config/cleaning/cps/allocation/{wage,wage_longest_job,wage_other}.yaml, config/parsing/ipums/cps.yaml, dbt/models/staging/{stg_cps_asec.sql,_stg__models.yml}, tests/unit/cleaning/{test_wages,test_pipeline_integration}.py, tests/unit/config/test_parsing.py
      Rules:
      - Two `AllocationFlag` steps after `wage_allocation`: `longest_job_allocation` (`QINCLONG`, allocated [1, 2, 3]) and `other_wage_allocation` (`QOINCWAGE`, allocated [1]); not allocated [0], one band 1962–2025, `uncovered_years: error`.
      - A FunctionStep `wage_allocation_from_components` (`first_year: 1988`, `wage_srcearn_codes: [1]`) overwrites `_prov_wage_allocation_allocated` from survey year 1988. `SRCEARN` = 1: True if either component is True, else null if either is null, else False. `SRCEARN` other than 1 or null: False. Earlier years keep the `QINCWAGE` flag.
      - `expected_columns` gains `OINCWAGE`, `QOINCWAGE`, `QOINCWAGED` (present in all 64 bronze years, checked 2026-12-25; closes 83.1). `available_flags` gains `QINCLONG`, `QOINCWAGE`.
      - Staging exposes the two new flags, `qinclong` and `qoincwage`; the wage flag's description is updated.
      Tests: `SRCEARN` 1 with (QINCLONG, QOINCWAGE) = (0,0) False, (1,0) (2,0) (3,0) (0,1) True, (null,1) True, (null,0) null; `SRCEARN` 2 and null with (3,1) False; survey 1987 with `QINCWAGE` 1 stays True, survey 1988 ignores `QINCWAGE`; the full-window run has a non-null flag in 1988+; the parsing contract holds the new columns.
      Hand mutations: `first_year` 1989; drop code 3; `|` to `&`; remove the `SRCEARN` condition; null filled with False.
      Methodology: updated: config/cleaning/cps/{pipeline,source_profile}.yaml, config/cleaning/cps/allocation/{wage,wage_longest_job,wage_other}.yaml, config/parsing/ipums/cps.yaml (D-66; D-41, D-42, D-59, D-63); src/schemas/silver/cps_silver.py if a description needs it
      **Done (2026-12-25):** as specified; `wage.yaml` and `cps_silver.py` needed no change. The `wage_allocation` step report still counts the `QINCWAGE` branches, so from 1988 it shows nulls, not the final flag. Outside the file list: `tests/unit/pipelines/test_cps_silver_pipeline.py`, whose survey-2000 fixture gained the two flags with the expected values unchanged. Not run on real data: silver has to be rebuilt.
      Mutations: `first_year` 1989, code 3 dropped, `|` to `&`, the `SRCEARN` condition removed, null filled with False; each failed a test in `test_wages.py`.

- [x] **84.3** *(M)* Sample model with settings, and the SQL test harness.
      Files: dbt/dbt_project.yml (`vars:`, protected, by the orchestrator, D-68), dbt/models/intermediate/{int_cps_wage_sample.sql,_int__models.yml}, dbt/models/staging/_stg__models.yml, tests/unit/dbt/{conftest,test_int_cps_wage_sample}.py
      Rules:
      - View, `schema='intermediate'`, one row per `stg_cps_asec` row, none dropped. `pexp_bin` (integer) = 0/10/20/30 for [0,10)/[10,20)/[20,30)/[30,40); 40+ or null gives null.
      - `in_weekly_sample`, `in_hourly_sample` (Boolean, never null; an unknown condition gives False, except allocation). Common: `sex`, `educ4`, `pexp_bin` not null; `weight` > 0; age range; `wage_worker`, and for `private` also `government_worker` is false; `cps_allocated`, null flags stay in. Weekly: `wage_real_wk` not null, `wage_low_wk_km` false. Hourly: `wage_real_hr` not null, `wage_low_hr_km` false. `ftfy` adds `full_year` and the full-time flag of `cps_full_time_flag`.
      - `weekly_weight`, `hourly_weight` by `cps_weights`. `nilf`, topcode and imputation flags are not read.
      - Every text setting raises on an unknown value: `case ... else error(...)`, proved first; fallback: cast to an enum of the allowed names. Jinja: only `config`, `ref`, `var`.
      - Description fix: `usual_hours` and `weeks_worked` are bridged before 1976 (D-53).
      Tests: the harness runs the SQL in in-memory DuckDB, takes defaults from dbt_project.yml with overrides, and fails if any `{{` or `{%` is left. `pexp` 0, 9.7, 10, 39.9, 40, null; a passing base row and one row per condition that breaks only it; `nilf` True stays in; every value of every setting changes some row; unknown values raise; the defaults equal D-68; fixture columns exist in stg_cps_asec.sql.
      Hand mutations: bin edge `<` to `<=`; "not True" to `= false` for allocation; 1976 to 1977; swap the low-wage flags; remove one `else error(...)`.
      Methodology: unchanged (settings: D-68; D-20, D-39, D-49, D-67)
      **Done (2026-12-25):** with the enum fallback: in DuckDB 1.5.5 `else error(...)` does not raise on an empty table, a pruned column or a branch not taken; `case cast('<value>' as enum (...))` at the top level of a condition does, on read. So an unknown value fails when a schema test or a mart table reads the column, not when the view is created, and the error names the bad value, not the setting. `cps_labor_sample` is not checked until 84.5. Age bounds are inclusive. The view passes through every staging column. The `full_time` description was fixed too.
      Mutations: `pexp < 10` to `<= 10`, `is not true` to `= false`, 1976 to 1977, the low-wage flags swapped, one enum cast removed; each failed a test in `test_int_cps_wage_sample.py`.

- [x] **84.4** *(S)* Weekly and hourly wage marts.
      Files: dbt/models/marts/labor/{cps_wages_weekly,cps_wages_hourly}.sql, dbt/models/marts/_marts__models.yml, tests/unit/dbt/test_cps_wage_marts.py
      Rules:
      - Tables, one row per `income_year` × `sex` × `educ4` × `pexp_bin` over the mart's sample; an empty cell has no row, a thin cell stays.
      - Weekly: `wage_real_wk_mean` = sum(weekly_weight × wage_real_wk) / sum(weekly_weight); `ln_wage_real_wk_mean`, the same on ln(wage_real_wk); `n_obs`; `weight_sum`. Hourly: the same with `_hr` and `hourly_weight`. No rounding.
      - Schema tests, `severity: error`: unique key, not_null, accepted_values for `sex`, `educ4`, `pexp_bin`, > 0 for the mean, `n_obs`, `weight_sum`.
      Tests: weekly 500 and 1000 with weights 10 and 30 give 875 and (10 ln 500 + 30 ln 1000)/40; hourly 10 and 20 with weights 1 and 3 give 17.5; `person` gives another hand-worked mean; a row outside the sample does not count; two survey years give two income years.
      Hand mutations: unweighted avg; ln of the mean; hourly mart on `weekly_weight`; drop the sample filter.
      Methodology: unchanged (D-67)
      **Done (2026-12-25):** the unique key and the > 0 checks use `dbt_utils`, already installed. The marts filter on the sample flag only; a null or zero mart weight would still count in `n_obs` (not expected where the wage is non-null, not checked on data). No `domain:labor` tag. Not built on real data.
      Mutations: unweighted avg, ln of the mean, the hourly mart on `weekly_weight`, the sample filter dropped; each failed a test in `test_cps_wage_marts.py`.

- [x] **84.5** *(M)* Labour-supply mart and the coverage test.
      Files: dbt/models/intermediate/{int_cps_wage_sample.sql,_int__models.yml}, dbt/models/marts/labor/cps_labor_supply.sql, dbt/models/marts/_marts__models.yml, dbt/tests/singular/cps_marts_cover_silver_years.sql, tests/unit/dbt/{test_int_cps_wage_sample,test_cps_labor_supply}.py
      Rules:
      - Sample model gains `pexp_year` = floor(pexp), 0–39, else null, and `in_labor_sample` (never null): by `cps_labor_sample`, `wage_worker` or `self_employed`, or every worker with a class of work, unpaid family included; `wgt_hrs` > 0; age range; `sex`, `educ4`, `pexp_year` not null. The other settings, wage, low-wage and allocation conditions do not apply.
      - `cps_labor_supply`: one row per `income_year` × `sex` × `educ4` × `pexp_year` with at least one `in_labor_sample` row. `hours_total` = sum(wgt_hrs); `ftfy_equivalent` = hours_total / 2080 (D-49); `n_obs_hours`.
      - Prices in the same cell from `in_weekly_sample` and `in_hourly_sample` with their weights: `wage_real_wk_mean`, `ln_wage_real_wk_mean`, `n_obs_wk`, `weight_sum_wk`, and the same with `_hr`. A cell with hours but no wage keeps its row: means and weight sum null, count 0.
      - `cps_marts_cover_silver_years`: each (mart, `income_year`) in staging with no row in one of the three marts; `severity: warn`.
      - Schema tests, `severity: error`: unique key; `hours_total` > 0; `pexp_year` 0–39; a mean is null exactly when its count is 0.
      Tests: `wgt_hrs` 2080 and 4160 give 6240 and 3.0; a self-employed row adds hours but no wage; an unpaid family row adds hours only under `all_workers`; allocated and low-wage rows add hours only; `pexp` 9.7 goes to 9 and 40 is out; `private` leaves hours unchanged and a narrower age range does not; the coverage SQL returns exactly the missing year.
      Hand mutations: drop `self_employed`; `wgt_hrs` to `wgt_wks`; 2080 to 2000; round for floor; allocation condition added to the labour sample.
      Methodology: unchanged (D-69, D-49)
      **Done (2026-12-25):** an unpaid family worker is read from raw `classwly` = 29, because every harmonized flag is False for both 29 and a non-worker. Class 99 (unknown) stays out; codes 21/23/26 do not occur in any CPS file on disk. `weight_sum_*` has no schema test. The harness also renders singular tests from `dbt/tests`. Not built on real data.
      Mutations: `self_employed` dropped, `wgt_hrs` to `wgt_wks`, 2080 to 2000, round for floor, an allocation condition in the labour sample, the coverage anti join turned into a semi join; each failed a test in `test_int_cps_wage_sample.py` or `test_cps_labor_supply.py`.

- [x] **84.R** *(S)* Review fixes of phase EP-84.
      Files: tests/unit/dbt/test_cps_labor_supply.py, src/cleaning/steps/deflator_merge.py (docstring)
      Rules: no rule changed. The tests now pin that each price of `cps_labor_supply` reads its own sample, that `cps_weights` leaves hours unchanged, and that an unknown setting fails the build of each mart that reads it, on an empty and on a one-row staging table.
      Methodology: unchanged
      **Done (2026-12-25):** first review: grade B, 3 must-fix (all tests), 1 cheap-fix, 3 deferred. Every mart already raised on an unknown setting, so no model changed.
      Mutations: `in_hourly_sample` to `in_weekly_sample`, `hours_total` on `hourly_weight`, the `cps_worker_class` enum cast removed; each failed a new test.
      **Second round (2026-12-25, Opus):** the second review found 1 must-fix and 1 cheap-fix, again in the tests: the log means, weight sums and `ftfy_equivalent` were not pinned to their own sample and weight. A sweep swapped every filter and weight of `cps_labor_supply.sql` one at a time: all 68 swaps fail a test.
      **Last fix (2026-12-25):** the third review (grade A, no must-fix) asked to pin `n_obs_hours` to its filter; mutation: the filter removed, `test_unpaid_family_hours` fails.

- [x] **84.6** *(S)* Longest-job earnings may be negative (found by the user's silver rebuild, which stopped at 1988).
      Files: config/cleaning/cps/pipeline.yaml, src/cleaning/wages.py, src/schemas/silver/cps_silver.py, dbt/models/staging/{stg_cps_asec.sql,_stg__models.yml}, tests/unit/cleaning/{test_wages,test_pipeline_integration}.py, tests/unit/schemas/test_cps_silver.py
      Rules:
      - `wage_longest_job_nom` is renamed `earn_longest_job_nom` everywhere; no lower bound in the schema. `wage_other_nom` and `wage_annual_nom` keep >= 0.
      - The annual wage does not change: `SRCEARN` 2 or 3 with a loss gives the other wages only; `SRCEARN` = 1 adds the value as it is.
      - Descriptions say that the column holds earnings, for the self-employed a profit or a loss.
      Tests: through the production pipeline and `validate_cps_silver`: `SRCEARN` 2 with `INCLONGJ` -5085 and `OINCWAGE` 0 gives earnings -5085 and wage 0; `SRCEARN` 1 with -9999 and 20000 gives wage 10001 (a real 1998 row); the schema still rejects a negative `wage_annual_nom` and `wage_other_nom`.
      Hand mutations: put `ge=0` back; drop the `SRCEARN` condition from the annual wage.
      Methodology: updated: config/cleaning/cps/pipeline.yaml, src/schemas/silver/cps_silver.py (D-70)
      **Done (2026-12-25):** as specified. Checked in memory on real bronze: survey years 1988, 1998, 2003 and 2025 pass the schema, with `wage_annual_nom` >= 0; before the fix all of 1962-1975 and 1988-2025 passed with only this bound relaxed. Silver on disk has the old column name and has to be rebuilt before dbt runs.
      Mutations: `ge=0` put back, the `SRCEARN` condition dropped; each failed `test_longest_job_loss_passes_silver_and_enters_only_a_wage_code_wage`.

- [x] **84.7** *(M)* CPS notebook from raw to marts, with diagnostic reports.
      Files: notebooks/pipeline_get_ipums.ipynb (local, not tracked, D-15)
      Rules (the user's choices, 2026-12-25): CPS only; all report code in the notebook; sections by stage; one full run builds every stage; four report groups: completeness and freshness, silver cleaning, wages and samples, labour supply.
      Tests: none (notebook); the report code is run on synthetic data by the developer and on real data by the user.
      Methodology: unchanged
      **Done (2026-12-25):** 53 cells: setup with one switch per stage, raw, bronze, silver, gold, diagnostics A to D, summary (ok / look / fail). The developer ran the report cells on synthetic data. The orchestrator ran the reports that need no marts (A1 to silver, A2, A3, B1 to B3) read-only on the real files; B4 needs the rebuilt silver. The build stages and the reports C and D have not run on real data: that is the user's run.
      Assumptions: a gap or a stale year is `fail`, thin cells (below 30) and partly null allocation flags are `look`; C4 repeats the conditions of `int_cps_wage_sample.sql` and its `matches` column catches drift.

- [x] **84.8** *(M)* Fixes from the first real build: 2014 weights, `EDUC` 73, labour supply from 1963.
      Files: config/cleaning/cps/pipeline.yaml, config/cleaning/crosswalks/{cps_educ_educ4,cps_educ_years}.csv, src/cleaning/custom_functions.py, src/schemas/silver/cps_silver.py (description), dbt/models/staging/_stg__models.yml (description), dbt/models/intermediate/{int_cps_wage_sample.sql,its yml}, dbt/models/marts yml of cps_labor_supply (description), dbt/tests/singular/cps_marts_cover_silver_years.sql, tests/unit/{cleaning,dbt}
      Rules:
      - Silver `weight` = `ASECWT` × 5/8 for `HFLAG` 0 and × 3/8 for `HFLAG` 1 in survey year 2014; every other year is `ASECWT` unchanged. The scaling comes before every step that reads `weight`. The year and the factors are parameters in `pipeline.yaml`. In 2014 a missing `HFLAG` column, a null or another value raises: the weight would silently double.
      - `wgt_wks` and `wgt_hrs` follow `weight`; the source `ASECWT` column does not change.
      - Pre-1992 `EDUC` 73 gives `educ4` 2 and `educ_years` 12, for both sexes and all `race3`; 1992+ rows do not change.
      - `in_labor_sample` is False for income years before 1963, whatever the settings; the wage samples do not change.
      - The coverage test no longer lists the known gaps: income year 1962 in all three marts, 1961 in `cps_labor_supply`. Any other missing year still warns.
      Tests: a 2014 frame with `HFLAG` 0 and 1 and `ASECWT` 800 gives weights 500 and 300; the same frame in 2013 and 2015 with null `HFLAG` gives 800; the three raising cases; 73 in 1991 and 1992 for both crosswalks; an income-1961 row out of the labour sample and in both wage samples, 1963 in; the coverage SQL with a known and an unknown gap.
      Hand mutations: swap 5/8 and 3/8; scale every year; drop the raise; remove the 73 rows; 1963 to 1961; widen the coverage exclusion.
      Methodology: updated: config/cleaning/cps/pipeline.yaml, src/schemas/silver/cps_silver.py (D-71), config/cleaning/crosswalks/*.csv (D-72)
      **Done (2026-12-25):** as specified. The scaling is a `FunctionStep` function `split_sample_weight` right after `core_demographics`; `DerivedWeightsStep` read `ASECWT` and now reads `weight` (src/cleaning/steps/derived_weights.py, not in the Files list, which makes 16 files against the limit of 15). Checked in memory on real bronze: 2014 has 242.8 million civilians 17+ (240.6 in 2013, 245.7 in 2015) and half the former hours; 1976, 1991, 1992, 2013 and 2015 keep their hours; no wage worker of 1976 or 1991 lacks `educ4`.
      Assumptions: the household weight `ASECWTH` is not scaled, nothing reads it.
      Mutations: the shares swapped, every year scaled, the raises dropped, the 73 rows removed, 1963 to 1961, the coverage exclusion widened; each failed at least one new test.
      **Review (2026-12-25):** 84.6 and 84.8 together: grade A, no must-fix, 5 cheap-fix, 1 deferred. Added a 2014 test through the production pipeline (mutation: `DerivedWeightsStep` back on `ASECWT`, the test fails), the `asecwt` description, and a simpler scaling expression with the same behaviour.
