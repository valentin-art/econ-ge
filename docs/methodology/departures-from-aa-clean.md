# Departures from `aa_clean`

Where the CPS cleaning differs from `aa_clean`, the Stata code of Acemoglu and Autor. Each line links to the rule, which
is described only there. The Stata code itself is described in
[aa_clean_cleaning_procedures.md](../aa_clean_cleaning_procedures.md); the numbers of its sections are in the last column.
Unless a line names one research, it holds for `cps` and `inequality`.

## Years and sample

| Departure | Rule | Stata |
|---|---|---|
| Survey years 2010–2025 are added; `aa_clean` ends in 2009 | [Source and years](cps-sample-and-weights.md#source-and-years) | §2 |
| The two parts of the 2014 sample are reweighted | [Weights](cps-sample-and-weights.md#weights) | none |
| Survey year 1963 is cleaned, although it has no education and enters no final table | [Gaps in coverage](cps-sample-and-weights.md#gaps-in-coverage) | §2 |
| Persons without work last year stay; `aa_clean` keeps only 1–52 weeks | [Universe](cps-sample-and-weights.md#universe) | §4 |
| Every class of worker stays, with flags; `aa_clean` keeps only wage workers and the self-employed | [Class of worker](cps-sample-and-weights.md#class-of-worker) | §4 |
| The weights of 1966 are not halved | [Weights](cps-sample-and-weights.md#weights) | §5 |
| The survey year stays next to the income year; `aa_clean` overwrites it | [Conventions](README.md#conventions) | §11 |

## Persons

| Departure | Rule | Stata |
|---|---|---|
| Race code 999 is missing, provisionally; `aa_clean` puts it in the third group | [Sex, age and race](cps-sample-and-weights.md#sex-age-and-race) | §7.1 |
| The age ceiling of 90 holds in every year; `aa_clean` has none from 1992 | [Sex, age and race](cps-sample-and-weights.md#sex-age-and-race) | §6.1 |
| Education before 1992 comes from `EDUC`, not from the highest grade and its completion | [Two definitions](cps-education-experience.md#two-definitions-of-education) | §8.1 |
| No age last year (`agely`), no student flag, no flag of private households (`phh`) | not built | §7.3, §8.1, §9.2 |

## Weeks and hours

| Departure | Rule | Stata |
|---|---|---|
| Hours last week of 99 mean 60 and more in every year; in 1964–67 `aa_clean` sets them to 0 | [Hours](cps-labour-supply.md#hours) | §6.1 |
| Imputed hours are cut to 1–98 | [Hours](cps-labour-supply.md#hours) | §6.4 |
| A missing regressor gives null hours | [Hours](cps-labour-supply.md#hours) | §6.4 |
| The constant is not added twice for men not in the labour force | [Hours](cps-labour-supply.md#hours) | §6.4 |

## Wages

| Departure | Rule | Stata |
|---|---|---|
| Allocation codes 2 and 3 count in every survey year, not only in 1976–87 | [Allocated earnings](cps-wages.md#allocated-earnings) | §5 |
| Before 1968 the allocation flag is read from the file; `aa_clean` sets it to 0 | [Allocated earnings](cps-wages.md#allocated-earnings) | §5 |
| One recent vintage of the PCE index | [Real wages](cps-wages.md#real-wages) | §11 |
| Weekly and hourly wages exist for every class of worker, not only for wage workers | [Weekly and hourly wages](cps-wages.md#weekly-and-hourly-wages) | §12.3 |
| The typing error 3.615 in the low-wage limits of 1976–78 is corrected | [Low wages](cps-wages.md#low-wages) | §12.3 |
| Flags of low wages are null where the wage is null; Stata makes them false | [Low wages](cps-wages.md#low-wages) | §12.3 |
| Losses in the earnings of the longest job are kept | [Annual wage](cps-wages.md#annual-wage) | none |
| `cps`: the cap on the hourly wage holds also in 1962 and 1964–67 | [Weekly and hourly wages](cps-top-values.md#weekly-and-hourly-wages) | §12.4 |
| `cps`: in 1962–64 the limits of weekly and hourly wages use the threshold 90,000, not 99,900 | [Weekly and hourly wages](cps-top-values.md#weekly-and-hourly-wages) | §12.2 |
| `inequality`: other thresholds and other replacement values | [`inequality`](cps-top-values.md#inequality) | §12.1 |
