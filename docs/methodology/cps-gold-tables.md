# CPS: samples and final tables

The final tables aggregate persons into cells of income year, sex, education, experience and, in one table, race. The
cleaned data only mark persons; who counts is decided here (D-101). A setting changes these tables without a new cleaning
of the data.

Years here are income years unless the text says survey year.

## Experience in cells

Potential experience is rounded to the nearest whole year, halves up (D-88). It takes whole numbers of years through survey
year 1991 but not after, when years of schooling become averages. Rounding down instead made the college gap step up
against the published series from income year 1991 (mean difference 0.014, against 0.004 with rounding to the nearest).

- **Single years** (`pexp_year`): 0–48. More than 48 years is possible only for ages the tables leave out (D-83).
- **Ten-year groups** (`pexp_bin`): 0–9, 10–19, 20–29, 30–39. Forty years and more are left out, as in Autor, Katz and
  Kearney (2008) and Acemoglu and Autor (2011) (D-67).

## Wage samples

There are two samples, for weekly and for hourly wages (D-67). A person belongs to both under the common conditions:

| Condition | Default | Setting |
|---|---|---|
| sex, education group and experience known, experience at most 48 | – | – |
| positive weight | – | – |
| age at the survey | 17–65, so 16–64 in the income year | `cps_age_min`, `cps_age_max` |
| wage and salary worker | private and government | `cps_worker_class` |
| allocated earnings | dropped | `cps_allocated` |

and each sample adds its own:

| | Weekly | Hourly |
|---|---|---|
| Work | full-time full-year | everybody |
| Wage | real weekly wage known | real hourly wage known |
| Low wages dropped | below $67 a week | below $1.675 an hour |
| Weight | `wgt_wks`, person weight × weeks | `wgt_hrs`, person weight × weeks × hours |

- **Unknown values.** A condition that cannot be checked is not met, with one exception: a person whose allocation flag is
  unknown stays.
- **Kept on purpose:** topcoded wages, wages from imputed weeks or hours, and persons who are not in the labour force at the
  survey but worked the year before (D-67).
- **Low wages** are described in [cps-wages.md](cps-wages.md#low-wages).

## Hours sample

The hours sample describes quantities, not prices, so it has no condition on wages, low wages or allocated earnings (D-69):

- sex, education group and experience known, experience at most 48;
- the same limits of age;
- positive annual hours (`wgt_hrs`);
- wage and salary workers and the self-employed;
- income year 1963 or later, because the survey of 1962 [misses a quarter of the workers](cps-sample-and-weights.md#gaps-in-coverage)
  (D-73).

A worker with unknown hours is not counted: at most 0.01% in any year.

## Settings

The settings are in `dbt/dbt_project.yml` and hold for both researches; the last one is for `inequality` alone. An unknown
value stops the build (D-68).

| Setting | Values, the default first | Effect |
|---|---|---|
| `cps_weekly_sample` | `ftfy`, `all_workers` | work condition of the weekly sample |
| `cps_hourly_sample` | `all_workers`, `ftfy` | the same for the hourly sample |
| `cps_full_time_flag` | `self`, `hours_from_1976`, `hours` | full-time by the person's answer; by 35 hours from survey year 1976 and the answer before; by 35 hours in all years, which leaves no full-time workers before 1976 |
| `cps_worker_class` | `private_and_government`, `private` | `private` drops government workers and those whose sector is unknown (`CLASSWLY` 20) |
| `cps_age_min`, `cps_age_max` | 17, 65 | age at the survey, for all three samples |
| `cps_allocated` | `drop_earnings`, `drop_earnings_weeks_hours`, `keep` | the second also drops allocated weeks or hours, in both wage samples |
| `cps_weights` | `akk`, `person` | weights of Autor, Katz and Kearney as above, or the person weight, as Acemoglu and Autor (2011) |
| `cps_labor_sample` | `wage_and_self_employed`, `all_workers` | the second adds unpaid family workers (`CLASSWLY` 29) to hours |
| `cps_experience_rounding` | `nearest`, `floor` | rounding of experience (D-88) |
| `inequality_low_wage` | `usd_67`, `usd_40` | low-wage limits of `inequality`: $67 and $1.675, or $40 and $1 (D-110) |

*Full-time full-year* is `full_year` (40 weeks or more) together with the chosen full-time flag; see
[cps-labour-supply.md](cps-labour-supply.md#full-year-and-full-time-work). The default is the person's own answer, as in `aa_clean`.

## Tables

The first two tables exist for `cps` only.

| Table | Cells | Contents |
|---|---|---|
| `cps_wages_weekly` | year, sex, education, ten-year experience | mean and mean log of the real weekly wage |
| `cps_wages_hourly` | the same | the same for the hourly wage |
| `cps_wage_cells`, `inequality_wage_cells` | year, sex, education, race, single year of experience | mean log weekly and hourly wage; input of the wage regression |
| `cps_labor_supply`, `inequality_labor_supply` | year, sex, education, single year of experience | total annual hours, with the mean and mean log of both wages beside them |

- **Means** are weighted with the weight of the sample. Every statistic has its number of persons and sum of weights.
- **Wage cells feed a regression.** Weighted least squares on the cell means gives the same coefficients as a regression on
  persons, because every regressor is constant within a cell (D-83).
- **Hours decide the rows of the labour-supply table.** A cell appears if somebody in it worked; its wages can be empty. In
  `cps_labor_supply` the column `ftfy_equivalent` is total hours divided by 2080 (52 weeks of 40 hours; D-49).
- **Thin cells stay**, with their number of persons, and an empty cell has no row (D-67). Smoothing belongs to the
  models. Of 19,840 cells by single year of experience, 420 had fewer than 30 persons at the first build, when experience
  still stopped at 39.
- **What belongs here and what to a model** (D-102). A statistic that needs the persons of a cell (mean, median, percentile) is
  computed here; one that needs only the finished table (a ratio, a gap, an index) belongs to the model.

## Tables declared in a file

The tables of `inequality`, and two copies of the `cps` tables made to test the method (`cps_wage_cells_yaml`,
`cps_labor_supply_yaml`), are declared in `config/gold/` instead of being written by hand (D-100). Their rules (D-104):

- an unknown value in a cell variable is an error, not a dropped row;
- a person whose weight is null or zero, or with any value of a block unknown, leaves that whole block, so one number of
  persons describes all its statistics;
- a condition is met only if its flag is true, and an exclusion applies only if its flag is true, so an unknown flag fails
  the first and passes the second (D-101);
- a variable missing from the data of some year is an error, since otherwise the year would leave the table silently (D-101).
