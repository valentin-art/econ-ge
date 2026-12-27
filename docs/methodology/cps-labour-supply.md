# CPS: weeks, hours and labour supply

All years are survey years; the variables describe the year before.

## Weeks and hours from 1976

| Variable | Source | Valid values | Missing |
|---|---|---|---|
| `weeks_worked` | `WKSWORK1`, weeks worked last year | 0–52; 0 is a value | outside the range |
| `usual_hours` | `UHRSWORKLY`, usual weekly hours last year | 1–99, then at most 98 | 999 (did not work), outside the range |

A value outside the range becomes null with a flag, and the person stays (D-48). The ceiling of 98 hours is that of
`aa_clean`.

## Full-year and full-time work

Three flags, kept apart so that each final table can choose its definition (D-49):

| Flag | True | Years |
|---|---|---|
| `full_year` | `WKSWORK2` 4, 5, 6: 40 weeks or more | all |
| `full_time` | `usual_hours` ≥ 35, as in Autor, Katz and Kearney (2008) | from 1976; null where hours are imputed |
| `full_time_self` | `FULLPART` 1: the person reports full-time work last year | all |

- Code 9 of `WKSWORK2` and of `FULLPART` is missing. A person who did not work (code 0) is False in `full_year` and
  `full_time_self`, and null in `full_time`.
- **`full_time` is null before 1976** (D-53). Imputed hours are averages of a group, so a threshold on them would sort
  groups, not persons. `aa_clean` uses the answer in `FULLPART` in all years, and so do the final tables by default.
- There is no full-time full-year column in the cleaned data, and no conversion to full-time equivalents. Final
  tables combine the flags and, where they need equivalents, divide hours by 2080.

## Not in the labour force

`nilf` is True for `EMPSTAT` 30–36, False for 1, 10, 12, 20, 21 and 22, and null for 0 (D-53, D-56). It describes the week of
the survey, not the year before, and serves the imputation of hours below. Such persons stay in the data.

## Before survey year 1976

The survey then asked for weeks in brackets and did not ask for usual hours last year. Both are imputed from the
surveys of 1976–78, which have the old and the new question, by the methods of `aa_clean` (D-53). The donors are civilians
aged 17 and over with a valid weight and 1–52 weeks worked. A flag marks every imputed value
(`_prov_weeks_bridge_imputed`, `_prov_hours_bridge_imputed`).

### Weeks

The person gets the mean `weeks_worked` of the donors with the same sex, `race3` and bracket of `WKSWORK2`:

| `WKSWORK2` | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---|---|---|---|---|---|
| Weeks | 1–13 | 14–26 | 27–39 | 40–47 | 48–49 | 50–52 |

The means are not weighted, as in `aa_clean`. Code 0, did not work, gives 0 weeks and is not an imputation; code 9 gives
null (D-56). A person who worked but has no `race3`, or whose cell has no donors, gets null weeks.

### Hours

Usual hours are predicted by a regression, estimated separately for each sex and `race3` by least squares with the
person weights. Only persons who worked last year (`WKSWORK2` 1–6) receive a prediction. The regressors are:

- hours worked last week (`AHRSWORKT`) in brackets: 0, 15–29, 30–34, 35–39, 40, 41–48, 49–59, 60 and more; 1–14 is the
  base;
- `full_time_self`;
- `nilf`;
- the products of `full_time_self` with each bracket and with `nilf`.

Details:

- **Code 999 of `AHRSWORKT`,** not at work, is 0 hours, and code 99 belongs to 60 and more in every year. Any other code
  above 99 is missing, with a warning (D-56). Persons not in the labour force have 0 hours whatever the code (D-58).
- **Predictions are cut to 1–98 hours,** the range of the reported variable (D-56).
- **A missing regressor gives null hours,** and donors with one are left out (D-56). `FULLPART` must be present in the
  file (D-58).
- **A regressor that does not vary in a group** gets the coefficient 0, as in Stata (D-53).
- **`aa_clean` adds the constant twice for men not in the labour force,** about 10–20 hours a week. This is treated as an
  error and not repeated (D-57).

The regressors cover every combination of the brackets, full-time status and labour-force status, so a prediction
equals the weighted mean of its cell wherever the cell has donors (D-57).

## Allocated weeks and hours

Two flags mark answers that the Census Bureau filled in: `_prov_weeks_allocation_allocated` from `QWKSWORK` and
`_prov_hours_allocation_allocated` from `QUHRSWORKLY`, both with 1 as allocated and 0 as not (D-50). Any other code gives null, and
so does a survey without the variable (D-42). By default the final tables do not use them; a
[setting](cps-gold-tables.md) can drop such persons.

## Labour-supply weights

| Weight | Definition | Use |
|---|---|---|
| `wgt_wks` | `weight` × `weeks_worked` | persons by weeks worked |
| `wgt_hrs` | `weight` × `weeks_worked` × `usual_hours` | annual hours |
| `wgt_hrs_ft` | `weight` × `usual_hours` | persons by weekly hours |

They use the cleaned and imputed values (D-52) and are null where a factor is null.

## Known problems

- Total hours rise by 8.5% in income year 1965. The survey of 1966 counts more wage workers (72.9 million after 66.5
  million) while the population grows by 2%. The cause is not known.
- Hours of income year 1961 are too low: see [Gaps in coverage](cps-sample-and-weights.md#gaps-in-coverage).
