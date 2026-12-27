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
