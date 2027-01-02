# Index of rules

Every cleaning and sample rule, with the section that describes it, its decision and its place in the code. "—" means
that no decision was recorded (D-131). Paths are relative to the root of the repository.

## BEA capital

| Rule or constant | Section | D-n | Code |
|---|---|---|---|
| `YEAR_START`, `YEAR_END`, `YEARS`, `EFF_START` | [Sources and window](bea-capital.md#sources-and-window) | D-131 | `src/config/sources.py` |
| `REF_YEAR` | [Sources and window](bea-capital.md#sources-and-window) | D-131 | `src/config/sources.py` |
| `FA_TABLE_21`, `FA_TABLE_24`, `FA_TABLE_25`, `FA_TABLE_26` | [Sources and window](bea-capital.md#sources-and-window) | D-131 | `src/config/sources.py` |
| `NIPA_TABLE_1_14`, `NIPA_TABLE_1_16`, `NOS_LINE_TOTAL` | [Sources and window](bea-capital.md#sources-and-window) | D-131 | `src/config/sources.py` |
| `VA_TABLE_NOMINAL`, `VA_TABLE_REAL`, `VA_LINE_NONFARM` | [Sources and window](bea-capital.md#sources-and-window) | D-131 | `src/config/sources.py` |
| Asset list, depreciation rates, IT group, residential assets | [Assets](bea-capital.md#assets-depreciation-and-the-it-group) | D-131 | `src/parsers/bea/asset_dim.py` |
| Aggregation to two groups in silver | [Sources and window](bea-capital.md#sources-and-window) | D-24 | `src/pipelines/bea_silver_pipeline.py` |
| Investment price, real net stock | [Prices and real stocks](bea-capital.md#prices-and-real-stocks) | D-131 | `src/transforms/bea/deflators.py` |
| `PI_SMOOTH_WINDOW`, `PI_FLOOR` | [Expected price changes](bea-capital.md#expected-price-changes) | D-131 | `src/config/sources.py`, `src/transforms/bea/deflators.py` |
| Internal rate of return | [Internal rate of return](bea-capital.md#internal-rate-of-return) | D-131 | `src/transforms/bea/internal_return.py` |
| User cost, capital income, shares in a group | [User cost](bea-capital.md#user-cost-and-capital-income) | D-131 | `src/transforms/bea/rental_prices.py` |
| Depreciation rate of a group | [User cost](bea-capital.md#user-cost-and-capital-income) | D-131 | `src/transforms/bea/capital_services.py` |
| Törnqvist index | [Capital services](bea-capital.md#capital-services) | D-131 | `src/transforms/bea/capital_services.py` |
| Output, its price and inflation | [Columns of the panel](bea-capital.md#columns-of-the-panel) | D-131 | `src/transforms/bea/output_value.py` |
| Growth rates | [The gold table](bea-capital.md#the-gold-table) | — | `dbt/models/marts/economy/bea_capital_services.sql` |
| `capital_deepening` | [The gold table](bea-capital.md#the-gold-table) | — | `dbt/models/staging/stg_bea_nipa.sql` |

## CPS

Step names are those of `config/cleaning/cps/pipeline.yaml` and `config/cleaning/inequality/pipeline.yaml`.

### Sample and weights

| Rule or step | Section | D-n | Code |
|---|---|---|---|
| Years, variables, one source per research | [Source and years](cps-sample-and-weights.md#source-and-years) | D-25, D-96, D-106 | `config/cleaning/<name>/extract.yaml` |
| `age_band_filter`, `civilian_filter`, `valid_weight_filter` | [Universe](cps-sample-and-weights.md#universe) | D-30 | pipeline.yaml |
| `survey_income_year` | [Conventions](README.md#conventions) | D-27, D-31 | `src/cleaning/custom_functions.py` |
| `source_code_suffix`: the source columns `AGE` and `SEX` are kept as `AGE_SRC` and `SEX_SRC` | [Conventions](README.md#conventions) | D-36 | `src/cleaning/custom_functions.py` |
| `core_demographics`: `sex` | [Sex, age and race](cps-sample-and-weights.md#sex-age-and-race) | D-32 | `src/cleaning/custom_functions.py` |
| `core_demographics`: `weight`; 1966 not halved | [Weights](cps-sample-and-weights.md#weights) | D-27; — for 1966 | `src/cleaning/custom_functions.py` |
| `split_sample_weight` | [Weights](cps-sample-and-weights.md#weights) | D-71 | `src/cleaning/custom_functions.py` |
| `race_bridge` | [Sex, age and race](cps-sample-and-weights.md#sex-age-and-race) | D-51, D-55 | `config/cleaning/crosswalks/cps_race_race3.csv` |
| `age_topcode` | [Sex, age and race](cps-sample-and-weights.md#sex-age-and-race) | D-33 | pipeline.yaml |
| `wage_worker`, `self_employed`, `government_worker` | [Class of worker](cps-sample-and-weights.md#class-of-worker) | D-39, D-40, D-44 | pipeline.yaml |
| Income years 1961 and 1962 | [Gaps in coverage](cps-sample-and-weights.md#gaps-in-coverage) | D-73 | `dbt/models/marts/labor/cps_labor_supply.sql` |

### Education and experience

| Rule or step | Section | D-n | Code |
|---|---|---|---|
| `education_bridge` | [Education groups](cps-education-experience.md#education-groups) | D-45, D-46, D-47, D-79, D-86, D-89 | `config/cleaning/crosswalks/cps_educ_educ5.csv`, `cps_educ_educ4.csv` |
| `schooling_years` | [Years of schooling](cps-education-experience.md#years-of-schooling) | D-51 | `config/cleaning/crosswalks/cps_educ_years.csv` |
| `potential_experience` | [Potential experience](cps-education-experience.md#potential-experience) | D-51 | `src/cleaning/custom_functions.py` |

### Weeks, hours and labour supply

| Rule or step | Section | D-n | Code |
|---|---|---|---|
| `weeks_worked`, `usual_hours` | [Weeks and hours from 1976](cps-labour-supply.md#weeks-and-hours-from-1976) | D-48 | pipeline.yaml |
| `hours_topcode` | [Weeks and hours from 1976](cps-labour-supply.md#weeks-and-hours-from-1976) | D-48 | pipeline.yaml |
| `full_year`, `full_time_self` | [Full-year and full-time work](cps-labour-supply.md#full-year-and-full-time-work) | D-49, D-58 | pipeline.yaml |
| `full_time` | [Full-year and full-time work](cps-labour-supply.md#full-year-and-full-time-work) | D-49, D-53 | pipeline.yaml |
| `nilf` | [Not in the labour force](cps-labour-supply.md#not-in-the-labour-force) | D-53, D-56 | pipeline.yaml |
| `weeks_bridge` | [Weeks](cps-labour-supply.md#weeks) | D-53, D-56 | `src/cleaning/pre1976.py` |
| `hours_bridge` | [Hours](cps-labour-supply.md#hours) | D-53, D-56, D-57, D-58 | `src/cleaning/pre1976.py` |
| `weeks_allocation`, `hours_allocation` | [Allocated weeks and hours](cps-labour-supply.md#allocated-weeks-and-hours) | D-42, D-50 | `config/cleaning/cps/allocation/weeks.yaml`, `hours.yaml` |
| `labor_supply_weights` | [Labour-supply weights](cps-labour-supply.md#labour-supply-weights) | D-52 | `src/cleaning/steps/derived_weights.py` |

### Wages

| Rule or step | Section | D-n | Code |
|---|---|---|---|
| `wage_annual_from_components`; `INCWAGE` to 1987 | [Annual wage](cps-wages.md#annual-wage) | D-59, D-70; — for a missing `SRCEARN` | `src/cleaning/wages.py` |
| `wage_allocation`, `longest_job_allocation`, `other_wage_allocation`, `wage_allocation_from_components` | [Allocated earnings](cps-wages.md#allocated-earnings) | D-41, D-42, D-66 | `src/cleaning/wages.py`, `config/cleaning/cps/allocation/` |
| `deflator_merge` | [Real wages](cps-wages.md#real-wages) | D-60, D-63, D-65 | `config/cleaning/cps/deflators/` |
| `wage_rates` | [Weekly and hourly wages](cps-wages.md#weekly-and-hourly-wages) | D-61 | `src/cleaning/wages.py` |
| `wage_low`, `wage_low_km` | [Low wages](cps-wages.md#low-wages) | D-61, D-62, D-110 | `src/cleaning/wages.py` |

### Top values of `cps`

| Rule or step | Section | D-n | Code |
|---|---|---|---|
| Thresholds and factor in `wage_topcode`, `longest_job_topcode`, `other_wage_topcode` | [Annual wage](cps-top-values.md#annual-wage) | D-33, D-59, D-63, D-64, D-107, D-132 | `config/cleaning/cps/topcode/` |
| `wage_rate_topcode` | [Weekly and hourly wages](cps-top-values.md#weekly-and-hourly-wages) | D-62, D-132 | `src/cleaning/wages.py` |

### Top values of `inequality`

| Rule or step | Section | D-n | Code |
|---|---|---|---|
| Thresholds in `wage_topcode`, `longest_job_topcode`, `other_wage_topcode` | [Thresholds](cps-top-values.md#thresholds) | D-64, D-109 | `config/cleaning/inequality/topcode/` |
| `wage_topcode_mark`, `longest_job_topcode_mark`, `other_wage_topcode_mark` | [`inequality`](cps-top-values.md#inequality) | D-107, D-109 | `src/cleaning/functions/top_values.py` |
| `pareto_tail` | [Pareto tail](cps-top-values.md#pareto-tail) | D-108 | `src/cleaning/functions/top_values.py` |
| `census_swap` | [Census swap values](cps-top-values.md#census-swap-values) | D-107; — for `PERNUM` + 40 and 3% | `src/cleaning/functions/top_values.py` |
| `hourly_cap` | [Hourly cap](cps-top-values.md#hourly-cap) | D-110 | `src/cleaning/functions/top_values.py` |

### Samples and final tables

| Rule or step | Section | D-n | Code |
|---|---|---|---|
| `cps_experience_rounding`; single years to 48, ten-year groups to 39 | [Experience in cells](cps-gold-tables.md#experience-in-cells) | D-67, D-83, D-88 | `dbt/macros/cps_wage_sample.sql` |
| `int_cps_wage_sample`, `int_inequality_wage_sample`: weekly and hourly samples | [Wage samples](cps-gold-tables.md#wage-samples) | D-67, D-68, D-101 | `dbt/macros/cps_wage_sample.sql` |
| The same: hours sample | [Hours sample](cps-gold-tables.md#hours-sample) | D-69, D-73 | `dbt/macros/cps_wage_sample.sql` |
| `cps_weekly_sample`, `cps_hourly_sample`, `cps_full_time_flag`, `cps_worker_class`, `cps_age_min`, `cps_age_max`, `cps_allocated`, `cps_weights`, `cps_labor_sample` | [Settings](cps-gold-tables.md#settings) | D-68 | `dbt/dbt_project.yml` |
| `inequality_low_wage` | [Settings](cps-gold-tables.md#settings) | D-110 | `dbt/dbt_project.yml` |
| `cps_wages_weekly`, `cps_wages_hourly` | [Tables](cps-gold-tables.md#tables) | D-67 | `dbt/models/marts/labor/` |
| `cps_wage_cells` | [Tables](cps-gold-tables.md#tables) | D-83 | `dbt/models/marts/labor/cps_wage_cells.sql` |
| `cps_labor_supply` | [Tables](cps-gold-tables.md#tables) | D-49, D-69, D-83 | `dbt/models/marts/labor/cps_labor_supply.sql` |
| `inequality_wage_cells`, `inequality_labor_supply`, `cps_wage_cells_yaml`, `cps_labor_supply_yaml` | [Tables declared in a file](cps-gold-tables.md#tables-declared-in-a-file) | D-100, D-101, D-102, D-104 | `config/gold/` |

### Occupation codes and categories

| Rule or step | Section | D-n | Code |
|---|---|---|---|
| `occ1990dd`, `occ1990dd_ly` | [The common classification](occupations.md#the-common-classification) | D-112, D-116, D-117, D-122 | `src/transforms/occupations/crosswalk.py` |
| `occ_class` | [The common classification](occupations.md#the-common-classification) | D-116 | `src/cleaning/functions/occupation.py` |
| Persons without a job, military, codes in no table | [Persons without an occupation](occupations.md#persons-without-an-occupation) | D-116; — for the codes without a job | `src/transforms/occupations/crosswalk.py` |
| `occ_group`, `occ_group_ly` | [Five categories](occupations.md#five-categories) | D-113, D-119 | `src/transforms/occupations/crosswalk.py` |
| `occ_group_coarse`, `occ_group_ly_coarse` | [Five categories](occupations.md#five-categories) | D-119 | `config/cleaning/crosswalks/cps_occ_coarse_group.csv`, `cps_occly_coarse_group.csv` |
| `occ_ambiguous`, `occ_ambiguous_ly`; `tp59_min_share` | [Ambiguous codes](occupations.md#ambiguous-codes) | D-118, D-123 | `config/cleaning/occupations/crosswalk.yaml` |
| Mobility | [Coverage and mobility](occupations.md#coverage-and-mobility) | D-120 | `src/transforms/occupations/mobility.py` |

### Measures of occupations

| Rule or step | Section | D-n | Code |
|---|---|---|---|
| Routineness; `floor_year`, `floor_percentile` | [Routineness](occupations.md#routineness) | D-114, D-125 | `src/transforms/occupations/tasks.py`, `config/cleaning/occupations/tasks.yaml` |
| Task distance; `task_domains`, `onet_scale` | [Task distance](occupations.md#task-distance) | D-114, D-124; — for suppressed values | `src/transforms/occupations/distance.py`, `src/transforms/occupations/onet.py` |
| Required education, Job Zone | [Entry requirements](occupations.md#entry-requirements) | D-126 | `src/transforms/occupations/onet31.py` |
| Knowledge distance | [Knowledge distance](occupations.md#knowledge-distance) | D-126 | `src/transforms/occupations/onet31.py` |
| Successors; `successor_min_share` | [How O*NET 31.1 reaches the occupations](occupations.md#how-onet-311-reaches-the-occupations) | D-126, D-127 | `src/transforms/occupations/successors.py` |
| Checks | [Checks against other sources](occupations.md#checks-against-other-sources) | D-125 | `src/pipelines/occupation_task_report_pipeline.py` |
| Place and form of the tables | [Part 2](occupations.md#part-2-measures-of-an-occupation) | D-128 | `src/pipelines/occupation_tasks_pipeline.py` |

## PSID

| Rule or constant | Section | D-n | Code |
|---|---|---|---|
| Files; layout from the setup file | [Files](psid-sources.md#files) | D-136 | `src/parsers/psid/setup_file.py` |
| Variables kept | [Variables](psid-sources.md#variables) | D-136 | `config/parsing/psid/variables.yaml` |
| Types, blanks, codes kept | [Types and missing values](psid-sources.md#types-and-missing-values) | D-137 | `src/parsers/psid/records.py` |
| Decimals not scaled; `decimal_point` | [Types and missing values](psid-sources.md#types-and-missing-values) | D-137 | `config/parsing/psid/variables.yaml`, `src/parsers/psid/records.py` |
| Checks before a file is written | [Checks](psid-sources.md#checks) | D-136, D-137, D-161, D-162 | `src/parsers/psid/`, `src/pipelines/psid_bronze_pipeline.py` |
| Person key, family join, `V3` in 1968, `income_year` | [Key and join](psid-panel.md#key-and-join) | D-141 | `config/parsing/psid/panel.yaml`, `src/cleaning/psid_panel.py` |
| `fu_status`; who has a row | [Rows and status](psid-panel.md#rows-and-status) | D-141 | `src/cleaning/psid_panel.py` |
| `role` | [Reference person and spouse](psid-panel.md#reference-person-and-spouse) | D-142, D-147, D-164 | `config/parsing/psid/panel.yaml`, `src/cleaning/psid_panel.py`, `config/cleaning/<name>/pipeline.yaml` |
| `sample` | [Samples](psid-panel.md#samples) | D-139 | `config/parsing/psid/panel.yaml` |
| `weight_long`, `weight_cross` | [Weights](psid-panel.md#weights) | D-140 | `config/parsing/psid/panel.yaml` |
| Options of a PSID research | [Options of a research](psid-panel.md#options-of-a-research) | D-163, D-164 | `config/cleaning/<name>/pipeline.yaml`, `src/config/psid_options.py` |
| Repair between waves | [Repair between waves](psid-panel.md#repair-between-waves) | D-146 | `src/cleaning/psid_repair.py`, `src/pipelines/psid_panel_pipeline.py` |
| Age of the PSID from one birth year | [Age](psid-demographics.md#age) | D-148, D-154, D-164 | `src/cleaning/psid_repair.py`, `config/parsing/psid/panel.yaml`, `config/cleaning/<name>/pipeline.yaml` |
| `race3` of the PSID: value of the wave, and one a person | [Race](psid-demographics.md#race) | D-151, D-155, D-164 | `src/cleaning/psid_demographics.py`, `src/cleaning/psid_repair.py`, `config/parsing/psid/panel.yaml`, `config/cleaning/<name>/pipeline.yaml` |
| Years and groups of education; the code 0 is missing; who gets 0 years | [Education](psid-demographics.md#education) | D-149, D-158, D-164 | `src/cleaning/psid_demographics.py`, `src/cleaning/psid_repair.py`, `config/cleaning/<name>/pipeline.yaml` |
| Answers and copies of education; GED holders; the module of 1995; unknown checkpoint codes | [Education](psid-demographics.md#education) | D-156, D-159, D-160 | `src/cleaning/psid_demographics.py`, `src/cleaning/psid_repair.py`, `config/parsing/psid/panel.yaml` |
| Repair of education: nearest series, filling, school dates | [Education](psid-demographics.md#education) | D-150, D-157, D-164 | `src/cleaning/psid_repair.py`, `src/cleaning/psid_demographics.py`, `config/cleaning/<name>/pipeline.yaml` |
| `marital_status`, `children_in_family` | [Marital status and children](psid-demographics.md#marital-status-and-children) | D-152, D-153, D-154, D-164 | `src/cleaning/psid_demographics.py`, `config/parsing/psid/panel.yaml`, `config/cleaning/<name>/pipeline.yaml` |
| Shares of the demographic variables, and of the repaired values | [Report](psid-demographics.md#report) | D-139, D-140, D-146 | `src/cleaning/psid_reports.py` |
| `annual_hours` of the PSID: source, limit, wild codes, assigned values | [Annual hours](psid-labour-supply.md#annual-hours) | D-165, D-166, D-171, D-175 | `src/cleaning/psid_labor.py`, `config/parsing/psid/panel.yaml`, `config/cleaning/<name>/pipeline.yaml` |
| `weeks_worked`, `usual_hours`, `hours_scheme` of the PSID; check of the total, `hours_identity` | [Weeks and weekly hours](psid-labour-supply.md#weeks-and-weekly-hours) | D-167, D-172, D-174, D-175 | `src/cleaning/psid_labor.py`, `config/parsing/psid/panel.yaml`, `config/cleaning/<name>/pipeline.yaml` |
| `full_time_year`, `full_time`, `full_year` of the PSID | [Full-time and full-year](psid-labour-supply.md#full-time-and-full-year) | D-168 | `src/cleaning/psid_labor.py`, `config/cleaning/<name>/pipeline.yaml` |
| `employment_status`, `nilf` of the PSID | [Employment status](psid-labour-supply.md#employment-status) | D-169 | `src/cleaning/psid_labor.py`, `config/parsing/psid/panel.yaml` |
| `self_employment` of the PSID | [Self-employment](psid-labour-supply.md#self-employment) | D-170 | `src/cleaning/psid_labor.py`, `config/parsing/psid/panel.yaml` |
| `labor_supply.csv`, `labor_provenance.csv`, `hours_without_spouse` | [Reports and the check of spouses](psid-labour-supply.md#reports-and-the-check-of-spouses) | D-142, D-165, D-166, D-175 | `src/cleaning/psid_reports.py`, `src/cleaning/psid_labor.py` |
| Checks before silver is written | [Checks](psid-panel.md#checks) | D-141, D-142, D-143, D-145, D-160, D-161, D-162 | `src/cleaning/psid_panel.py`, `src/parsers/psid/messages.py`, `src/pipelines/psid_panel_pipeline.py` |
