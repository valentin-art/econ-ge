# CPS: wages

All years are survey years unless the text says income year. Earnings are those of the year before the survey.

## Annual wage

| Survey years | `wage_annual_nom` |
|---|---|
| 1962–1987 | `INCWAGE`, wage and salary income |
| 1988–2025 | `INCLONGJ`, earnings of the longest job, if that job was a wage job (`SRCEARN` = 1), plus `OINCWAGE`, other wage and salary income |

- **Why two components from 1988** (D-59). The survey asks for them separately from that year, and each has its own topcode.
  `aa_clean` builds the wage in the same way. Using `INCWAGE` in every year was rejected.
- **A longest job that is not a wage job** contributes 0, and only `OINCWAGE` counts. A missing `SRCEARN` is treated as not
  a wage job; no decision was recorded for this case.
- **Missing codes** 99999998 and 99999999 give a null wage and a flag (D-59). The wage is null if a component it needs is
  null.
- **Losses of the self-employed.** `INCLONGJ` can be negative, down to −9,999, for business and farm losses: 13,197
  civilians aged 17 and over in 1988–2025. They are kept in `earn_longest_job_nom`, which for this reason is not called a
  wage (D-70), and never enter the annual wage.
- **Topcoded values** are adjusted before the components are added: see [cps-top-values.md](cps-top-values.md).

## Allocated earnings

`_prov_wage_allocation_allocated` marks wages that the Census Bureau filled in for a person who did not answer.

| Survey years | Allocated if |
|---|---|
| 1962–1987 | `QINCWAGE` is 1, 2 or 3 (D-41) |
| 1988–2025 | `SRCEARN` = 1 and `QINCLONG` is 1, 2 or 3 or `QOINCWAGE` is 1 (D-66) |

- `QINCWAGE` is empty from 1988, so the flag has to come from the components, as in `aa_clean`. Codes 2 and 3 are
  added for agreement with the earlier years.
- From 1988 the flag is False where the longest job was not a wage job. It is null where the job was a wage job, one
  component flag is unknown and the other is not True.
- A survey without the variable gives a null flag (D-42).
- The final tables drop allocated wages by default; a null flag keeps the person.

**Known problem.** The allocated share of wage workers falls from 17% to 9% at survey year 1988, where the source of the
flag changes. The cause is not known.

## Real wages

Nominal wages are multiplied by $P_{2008} / P_t$, where $P$ is the price index of personal consumption expenditures (PCE) and
$t$ the income year (D-60).

- **Source:** FRED series `DPCERG3A086NBEA`, which is BEA NIPA Table 1.1.4, line 2, downloaded on 2026-12-25, income years
  1961–2024 (D-63, D-65). A year outside the table is an error.
- **Base year 2008,** the base of `aa_clean`.
- **One vintage.** The whole table was replaced instead of adding the missing years to the values of `aa_clean`, which
  would mix two vintages. The old values moved by at most 2.2%.
- **The CPI is in the data but is not used.** The column `cpi_deflator` still has the values of `aa_clean`, without income
  year 1962 and after 2008.

## Weekly and hourly wages

$$
w^{\text{week}} = \frac{\text{annual wage}}{\text{weeks worked}},
\qquad
w^{\text{hour}} = \frac{w^{\text{week}}}{\text{usual weekly hours}}
$$

Both exist, nominal and real, for everybody with a positive annual wage and positive weeks (and hours), whatever the class of
worker (D-61). Which workers count is decided in the [final tables](cps-gold-tables.md). Before survey year 1976 weeks and hours
are [imputed](cps-labour-supply.md#before-survey-year-1976).

The columns are `wage_nom_wk`, `wage_nom_hr`, `wage_real_wk` and `wage_real_hr`. The hourly wage may be capped:
[in `cps` always](cps-top-values.md#weekly-and-hourly-wages), [in `inequality` by a setting](cps-top-values.md#hourly-cap).

## Low wages

Two pairs of flags mark very low wages. The limits are in 1982 dollars, converted with the PCE index, and are the same in
every year (D-61, D-62).

| Flags | Weekly limit | Hourly limit |
|---|---|---|
| `wage_low_wk`, `wage_low_hr` | $40 | $1.00 |
| `wage_low_wk_km`, `wage_low_hr_km` | $67 | $1.675 |

- $67 a week is the limit of Katz and Murphy (1992); $1.675 is the same over 40 hours. In 2008 dollars the weekly limits
  are $79.67 and $133.44.
- The flags are null where the wage is null. The hourly limit is compared with the wage before any cap.
- `aa_clean` has a typing error in the survey years 1976–78 (3.615 for 53.615 in the conversion), which is corrected here
  (D-62).
- The final tables use the second pair. In `inequality` a setting can choose the first (D-110).
