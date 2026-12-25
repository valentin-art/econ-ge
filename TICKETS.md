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

## Phase EP-87 — Trial Katz-Murphy model

Commit prefix: `EP-87`. Tests: written by the agent (`TESTS=agent`).

Decisions: D-82 (gap settings), D-83 (experience to 48, wage cells), D-84 (relative supply), D-85 (two runs), D-86 (17-year boundary), D-87 (own cell shares), D-88 (experience rounding), D-89 (`EDUC` 73), D-90 (differences kept).

- [x] **87.0** *(S)* Decisions and the ticket list.
      Files: DECISIONS.md, QUESTIONS.md, implementation-plan.md, TICKETS.md, docs/reports/EP-86.md
      Rules:
      - D-82 to D-86. D-82 states that D-81 wrongly lists four experience groups as a difference from the papers: the gap already has them (D-67).
      - The same claim is removed from docs/reports/EP-86.md (lines 61 and 81) and from the phase draft in implementation-plan.md (line 220).
      Methodology: unchanged

- [x] **87.1** *(S)* Carry experience up to 48 years in the wage sample and the labour-supply mart.
      Files: dbt/models/intermediate/int_cps_wage_sample.sql, dbt/models/intermediate/_int__models.yml, dbt/models/marts/labor/cps_wages_weekly.sql, dbt/models/marts/labor/cps_wages_hourly.sql, dbt/models/marts/_marts__models.yml, tests/unit/dbt/test_int_cps_wage_sample.py, tests/unit/dbt/test_cps_wage_marts.py, tests/unit/dbt/test_cps_labor_supply.py
      Rules:
      - `pexp_year` is floor(pexp) for 0 <= pexp < 49, else null. `pexp_bin` does not change: null from 40.
      - The weekly and hourly samples require `pexp_year` not null, in place of `pexp_bin`; the labour sample already does.
      - `cps_wages_weekly` and `cps_wages_hourly` add `pexp_bin is not null`: same rows and values as before (D-67).
      - `cps_labor_supply` has rows for 0 to 48; rows 0 to 39 keep their values (D-83, amends D-69). The accepted range and the descriptions follow.
      Tests: pexp 39.9, 40, 48.9, 49 and null give pexp_year 39, 40, 48, null, null; a row at 40 is in all three samples and at 49 in none; a row at 40 adds nothing to either wage mart; the supply mart has a row for 40.
      Methodology: unchanged (no config/ file; samples to 48, D-83; the cps_* vars keep their values)
      **Done (2026-12-25):** as ticketed. Assumption: `pexp` is never negative, because the cleaning step clips it at 0; a negative value would now leave the wage samples. Hand mutations, each caught by a test: limit back to 40; `<= 49`; samples back on `pexp_bin`; the `pexp_bin` filter removed from each wage mart.

- [x] **87.2** *(S)* Add the wage-cell mart the regression reads.
      Files: dbt/models/marts/labor/cps_wage_cells.sql (new), dbt/models/marts/_marts__models.yml, tests/unit/dbt/conftest.py (`race3` in STG_COLUMNS and BASE_ROW), tests/unit/dbt/test_cps_wage_cells.py (new)
      Rules:
      - One row per income_year x sex x educ_group x educ_scheme x race3 x pexp_year (0-48) of `int_cps_wage_sample` with at least one row in the weekly or hourly sample (D-83).
      - Columns `ln_wage_real_wk_mean`, `n_obs_wk`, `weight_sum_wk` over `in_weekly_sample` with `weekly_weight`; `ln_wage_real_hr_mean`, `n_obs_hr`, `weight_sum_hr` over `in_hourly_sample` with `hourly_weight`. A mean and its weight sum are null, with count 0, where that sample is empty.
      - dbt tests, severity error: unique key; key columns not_null; race3 in 1-3; pexp_year 0-48; mean null exactly when the count is 0.
      Tests: hand-computed means of logs; two races and two pexp values inside one ten-year bin stay apart; pexp 16.83 falls in year 16; a row only in the hourly sample; weekly rows below 40 years, aggregated over race and pexp_year, reproduce `cps_wages_weekly`.
      Methodology: unchanged (new mart, D-83)
      **Done (2026-12-25):** as ticketed. Added to the file list: the year-coverage test `dbt/tests/singular/cps_marts_cover_silver_years.sql` checks the new mart (known gap 1962 only), with its cases in `tests/unit/dbt/test_cps_labor_supply.py`. The unique key leaves out `educ_scheme`, as in the other marts. Hand mutations, each caught by a test: no sample filter; race left out of the key; `n_obs_wk` counted over all rows.

- [x] **87.3** *(M)* Predict composition-adjusted wages by regression.
      Files: src/models/predicted_wages.py (new), tests/unit/models/test_predicted_wages.py (new)
      Rules:
      - `predict_wages(cells, *, ln_column, weight_column, quartic_groups, max_experience)`: for each income_year x sex, weighted least squares of the cell's mean log wage, weighted by `weight_column`, on cells with pexp_year <= `max_experience`; null wages are left out. Regressors: a dummy per educ_group, a quartic in `pexp_year` per group of `quartic_groups`, dummies for race3 = 2 and 3; a race absent from that year and sex gets no dummy (AA 2011 fig. 1; AKK 2005 app. D; no region, D-82). Experience may be rescaled for precision.
      - `quartic_groups` lists the educ_group codes that share a quartic: AA [[1],[2],[3],[4],[5]], AKK [[1],[2],[3],[4,5]]. It must cover every code in the data exactly once, else ValueError. `max_experience` is 39 or 48, else ValueError.
      - Returns `income_year, sex, educ_group, pexp_bin, ln_wage, weight_sum` for every code and pexp_bin 0/10/20/30, plus 40 when the limit is 48: the prediction for race3 = 1 at experience 5/15/25/35/45. `weight_sum` is the bin's summed `weight_column` over races, 0 when empty.
      - A rank-deficient regression raises ValueError naming the year and sex.
      Tests: cells built from known coefficients return the hand-computed value at each point; with 39 there is no bin 40 and cells at 40+ do not move the result; a black-white difference does not move the prediction; one row per person and the aggregated cells give equal predictions (1e-9); the AA and AKK groupings differ when groups 4 and 5 have different profiles; a missing education code, a code listed twice, an unlisted code and a limit of 45 raise.
      Methodology: unchanged (function only, D-82)
      **Done (2026-12-25):** as ticketed. Experience is scaled by 48, because a quartic in years looks rank-deficient to the solver. Assumptions: the coverage check reads the codes before the experience cut; a year and sex without any wage raises the rank error. Hand mutations, each caught by a test: unit weights; no race dummies; no experience cut; a weaker coverage check; no rank check.

- [x] **87.4** *(M)* Give `college_gap` settings for wages, weights and the experience limit.
      Files: src/models/college_gap.py, config/models/college_gap.yaml, tests/unit/models/test_college_gap.py, tests/unit/jobs/test_run_model.py
      Rules:
      - `wage_method: cell_means | predicted`, default `cell_means`. `predicted` passes `data["wages"]` (the `cps_wage_cells` mart) through `predict_wages` with new params `weight_column` and `quartic_groups`.
      - `weights: wage_sample | hours`, default `wage_sample`. `hours` takes the shares of D-74 and D-81 from `hours_total` of input `supply` (`cps_labor_supply`), up to `max_experience`, summed to pexp_bin = pexp_year // 10 * 10. `weight_years: [first, last]` or null (all years of the weight source): shares are averaged over those years, both ends included; a year missing from the source raises ValueError.
      - `max_experience: 39 | 48`, default 39; 48 adds the group 40-48 with its own hours weight. 48 with `cell_means` raises ValueError, because that mart stops at 39.
      - With the defaults every result is as today. `gap_raw` keeps the wage sample's own weights of the year. An unknown value, `predicted` without `quartic_groups`, or `hours` without `supply` raises ValueError.
      - `college_gap.yaml`: inputs `wages: cps_wage_cells`, `supply: cps_labor_supply`; `predicted`, `hours`, `weight_years: null`, `max_experience: 39`, AA quartic groups.
      Tests: existing numbers unchanged on the defaults; a hand-computed gap where hours and wage weights differ; hours at 9 and 10 years land in different bins; the same data at 39 and 48, where only 48 counts the fifth group; `weight_years` excludes a year; wages for 1961 with hours from 1963 only; each ValueError. The job test uses its own small YAML.
      Methodology: updated: config/models/college_gap.yaml (D-82)
      **Done (2026-12-25):** as ticketed. Settings a chosen variant does not use are ignored, so a variant is switched in place; `cell_means` also needs `wages: cps_wages_weekly`. A cell where the chosen codes have no weight in any year is left out and counted in `n_missing_cells`, otherwise the gap is NaN. Hand mutations, each caught by a test: a shifted hours bin; supply cut at 48 always; the last weight year excluded; 48 allowed with `cell_means`; the zero-share filter removed.

- [x] **87.5** *(S)* Compute relative supply in efficiency units.
      Files: src/models/relative_supply.py (new), tests/unit/models/test_relative_supply.py (new)
      Rules:
      - `relative_supply(supply, *, wage_column, efficiency, college_share, max_experience, wage_years=None)` returns `income_year, ln_supply, hours_share_no_wage`. ln_supply = ln(sum of share x unit x hours / sum of (1 - share) x unit x hours) over sex x educ_group x pexp_year cells with pexp_year <= `max_experience` (39 or 48).
      - A cell's relative wage is its wage divided by that year's wage of men (sex 1), educ_group 2, pexp_year 10. `efficiency: average` takes as unit the unweighted mean of the relative wage over the `wage_years` (null = all) in which the cell has a wage (AA do-file effunit-supplies-exp-byexp, lines 32-35); `annual` takes the relative wage of the year (AKK app. E). A year that is used but has no base wage raises ValueError naming it (D-84).
      - `college_share` maps every educ_group code to [0, 1]: 1 and 2 -> 0, 3 -> 0.5, 4 and 5 -> 1. A missing or extra code raises ValueError.
      - Cells without a unit are left out; `hours_share_no_wage` is their share of the year's hours.
      Tests: male base cell with wages 100 and 200, male college cell with 200 and 300, hours 10 throughout: `average` gives ln(1.75) in both years (a ratio of average wages would give ln(5/3)), `annual` gives ln(2) and ln(1.5); wages 1-5 in the five groups give ln(7/3); multiplying one year's wages by a constant changes nothing in either mode; `wage_years` excludes a year; cells at 40+ count only at 48; a null wage; a missing base; a missing code.
      Methodology: unchanged (function only, D-84)
      **Done (2026-12-25):** as ticketed. Assumptions: `college_share` must match the codes present in the data; an unknown `efficiency` or a limit other than 39 or 48 raises; the share without a wage is of the hours within the experience limit. Hand mutations, each caught by a test: the last value in place of the mean; `wage_years` not applied; no experience cut; no base-wage check; extra codes accepted.

- [x] **87.6** *(M)* Estimate the Katz-Murphy equation and add the two runs.
      Files: src/models/katz_murphy.py (new), config/models/katz_murphy_aa.yaml (new), config/models/katz_murphy_akk.yaml (new), tests/unit/models/test_katz_murphy.py (new)
      Rules:
      - `run(data, *, max_experience, gap, supply, regressions)`: `gap` holds the other params of `college_gap.run`, `supply` those of `relative_supply`; the one `max_experience` goes to both, and the two series join on income_year. Each regression has `name`, `years: [first, last]`, `trend`, optional `published` (term -> number). A year of the window absent from either series, a repeated name, or an unknown trend or term raises ValueError.
      - OLS of the gap on `constant`, `supply` and the trend, time = income_year - 1962: `linear` (`time`); `post1992` adds `time_post_1992` = max(income_year - 1992, 0); `quadratic` adds `time_sq_100` = time^2/100; `cubic` adds to that `time_cu_1000` = time^3/1000 (AA do-file for Table 8, lines 41-64). Conventional standard errors, n - k degrees of freedom.
      - Tables: `katz_murphy_estimates` (regression, first_year, last_year, trend, term, estimate, std_error, published, n_obs, r_squared); `katz_murphy_fit` (regression, income_year, gap, ln_supply, fitted, in_window) for every joined year, so 1963-1987 is also projected forward. Diagnostics: `sigma_<name>` = -1 / supply estimate, `max_hours_share_no_wage`.
      - Runs (D-85), both with predicted wages, hours weights and `efficiency: average`. AA: limit 48, weight and wage years 1963-2008, five quartics. AKK: limit 39, weight years 1967-2002, wage years 1963-2003, quartic groups [[1],[2],[3],[4,5]]. Both add `linear` and `post1992` for 1963-2024 without published numbers. `weight_years` and `wage_years` take null for all years, so either run can be extended to the full period in YAML only, and a comment says so. YAML comments name the known differences from each paper, for AKK also region and `average` in place of the text's yearly wages.
      - Published numbers, in the order supply, time, further trend terms, constant. AA (replication package, 5 digits): 1963-1987 linear -0.61153, 0.02676, -0.21661; 1963-2008 linear -0.33902, 0.01645, 0.05936; post1992 -0.64425, 0.02848, -0.01014, -0.25435; quadratic -0.56227, 0.02908, -0.01278, -0.18890; cubic -0.55643, 0.01957, 0.03595, -0.00687, -0.14460. AKK Table 2: 1963-1987 linear -0.638, 0.026, -0.165; 1963-2003 linear -0.462, 0.020, -0.004; post1992 -0.612, 0.025, -0.007, -0.142.
      Tests: years 1963-1966, ln_supply (1,-1,-1,1), gap = 0.5 + 0.02t - 0.6s + 0.01 x (-1,3,-3,1): estimates 0.5, 0.02, -0.6; standard errors 0.054772, 0.02, 0.022361; R-squared 0.998615. Also `time_post_1992` is 0 in 1992 and 1 in 1993; the scaling of the square and cube; fitted values outside the window; `max_experience` reaches both the gap and the supply; each ValueError; both YAMLs load and pin their settings and published numbers.
      Methodology: updated: config/models/katz_murphy_aa.yaml, config/models/katz_murphy_akk.yaml (D-85)
      **Done (2026-12-25):** as ticketed. On the series of the Acemoglu-Autor package the regression returns all five published columns of table 8 (largest difference 4e-6, checked by the orchestrator outside the repository). Assumption: `max_hours_share_no_wage` is over the years with both series. Hand mutations, each caught by a test: the post-1992 term from 1991; the square scaled by 10; 39 hardcoded for the supply; no missing-year check; errors with n in place of n - k.

- [x] **87.7** *(S)* Read the estimates back in dbt.
      Files: dbt/models/sources.yml, dbt/models/model_outputs/katz_murphy_estimates.sql (new), dbt/models/model_outputs/_model_outputs__models.yml, tests/unit/dbt/test_katz_murphy_view.py (new), docs/models.md
      Rules:
      - One source table `katz_murphy_estimates` reads `outputs/models/katz_murphy_*/katz_murphy_estimates.parquet`; `asset_key` ["models", "katz_murphy_aa"]. Only one source table may carry a given key, so `katz_murphy_fit` stays Parquet without a view.
      - The view (tag `model_outputs`) returns the table's columns with `run_name`, plus `difference` = estimate - published, null without a published number.
      - Tests, severity error: unique run_name x regression x term; estimate and std_error not_null.
      - docs/models.md: the settings, how to add a variant, and that the folder of a deleted run stays in the view until removed by hand.
      Tests: columns and `difference` with and without a published number, for two run names.
      Methodology: unchanged
      **Done (2026-12-25):** as ticketed. The guard keeps `developer` out of `docs/`, so the orchestrator edited `docs/models.md` from its draft. Dagster shows only `katz_murphy_aa` behind the view, because a source table has one `asset_key`. Hand mutations, each caught by a test: the difference reversed; the glob narrowed to one run.

- [x] **87.R** *(S)* Review fixes of phase EP-87.
      Files: ARCHITECTURE.md, dbt/models/model_outputs/_model_outputs__models.yml, src/models/predicted_wages.py, tests/unit/models/test_college_gap.py, tests/unit/models/test_katz_murphy.py
      Rules:
      - The description of `n_missing_cells` says what it counts with predicted wages.
      - `predict_wages` sums the weights without an intermediate frame; no change of behaviour.
      Tests: the end-to-end test of both YAMLs runs on Int32 keys, the marts' type; `_run` in the gap tests uses the shared helper.
      Methodology: unchanged
      **Done (2026-12-25):** as listed. The review expected that removing an integer cast would break a real run; it does not, because polars joins integer keys of different widths.
      **Round 2 (2026-12-25):** a test now tells the share of the whole year from the share within an education group under `own` (87.8); a mutation of that branch alone makes it fail. Descriptions and comments follow D-87, D-89 and D-90, and the `HIGRADE` item left BACKLOG, because D-89 does what it was for.

- [x] **87.8** *(S)* Let `college_gap` average each education group with its own cell shares.
      Files: src/models/college_gap.py, config/models/college_gap.yaml, config/models/katz_murphy_aa.yaml, config/models/katz_murphy_akk.yaml, tests/unit/models/test_college_gap.py, tests/unit/models/test_katz_murphy.py
      Rules:
      - New param `cell_shares: common | own` of `college_gap.run`, function default `common`: every result as today. An unknown value raises ValueError.
      - `own`: the weight of an educ_group x sex x pexp_bin cell is its own share of the year's `weight_sum` over all education groups, averaged over the years of the weight source (an absent row counts as zero); a side of the gap is the mean over the cells of its codes, rescaled as today to the cells with a wage (D-87).
      - `gap_raw` does not change. `weights`, `weight_years` and `max_experience` act as before under both values.
      - All three YAMLs set `cell_shares: own`; the comments name both values.
      Tests: a hand-computed gap where college and high school have different sex mixes, so `own` and `common` differ; with equal mixes they agree; an absent row counts as zero; the unknown value; the YAMLs pin `own`.
      Methodology: updated: config/models/college_gap.yaml, config/models/katz_murphy_aa.yaml, config/models/katz_murphy_akk.yaml (D-87)
      **Done (2026-12-25):** as ticketed. A cell without weight in any year counts as missing under both values. Checked later against the cell weights in the authors' package: own shares return their published gap within 7e-7. Hand mutations, each caught by a test: `own` disabled; no zero-share filter; no check of the value; absent rows left out of the mean; one YAML on `common`.

- [x] **87.9** *(S)* Round experience to the nearest year in the marts.
      Files: dbt/dbt_project.yml, dbt/models/intermediate/int_cps_wage_sample.sql, dbt/models/intermediate/_int__models.yml, dbt/models/marts/_marts__models.yml, tests/unit/dbt/test_int_cps_wage_sample.py, tests/unit/dbt/test_cps_wage_cells.py and other dbt tests whose fractional `pexp` rows change
      Rules:
      - New var `cps_experience_rounding: nearest | floor`, default `nearest`; another value fails the build like the other settings (D-68, D-88).
      - `nearest`: `pexp_year` = floor(pexp + 0.5); `floor`: floor(pexp). Null outside 0-48 after rounding. `pexp_bin` is the ten-year bin of `pexp_year`, null from 40.
      - With `floor` every mart is as before this ticket. Descriptions follow.
      Tests: under both values pexp 9.4, 9.5, 39.4, 39.5, 48.4, 48.5 and null give the expected year and bin; the unknown value fails; a row at 9.5 lands in different bins of the weekly mart.
      Methodology: updated: dbt/dbt_project.yml (D-88)
      **Done (2026-12-25):** as ticketed. The orchestrator added the variable, because `dbt_project.yml` is closed to agents. Older tests with fractional experience now set `floor` and keep their values. Hand mutations, each caught by a test: no half added; the bin from unrounded experience; the limit before rounding; no check of the value.

- [x] **87.10** *(S)* Put pre-1992 `EDUC` 73 in some college.
      Files: config/cleaning/crosswalks/cps_educ_educ5.csv, config/cleaning/crosswalks/cps_educ_educ4.csv, tests/unit/cleaning/test_education_crosswalk.py and other tests that pin the old group
      Rules:
      - Survey years 1962-1991: code 73 -> group 3 in both crosswalks, label unchanged. No other row changes; 1992-2025 code 73 stays 2 (D-89, replaces D-72).
      - `cps_educ_years.csv` does not change: 12 years.
      Tests: 73 gives 3 at 1962 and 1991 and 2 at 1992, in both crosswalks; 72 stays 2; 73 still has 12 years.
      Methodology: updated: config/cleaning/crosswalks/cps_educ_educ5.csv, config/cleaning/crosswalks/cps_educ_educ4.csv (D-89)
      **Done (2026-12-25):** as ticketed. Only `test_education_crosswalk.py` pinned the old group. Silver has to be rebuilt before the change reaches the marts. Hand mutations, each caught by a test: the old group back in each of the two files.
