# Data methodology

How the data of this project are cleaned and turned into the tables that the models read: which rows are used, how
each variable is built, why, and from what source. The reader is an economist who knows the March CPS and the
method of Katz and Murphy (1992); knowledge of the code is not needed. How the software works is in
[ARCHITECTURE.md](../../ARCHITECTURE.md), the models are in [models.md](../models.md).

## Documents

| Document | Covers |
|---|---|
| [cps-sample-and-weights.md](cps-sample-and-weights.md) | CPS source and years, universe, weights, sex, age, race, class of worker, gaps in coverage |
| [cps-education-experience.md](cps-education-experience.md) | education groups, years of schooling, potential experience |
| [cps-labour-supply.md](cps-labour-supply.md) | weeks, hours, full-year and full-time work, the years before 1976, weights by weeks and hours |
| [cps-wages.md](cps-wages.md) | annual wage, allocated earnings, deflators, weekly and hourly wages, low wages |
| [cps-top-values.md](cps-top-values.md) | topcoded wages, separately for the two researches |
| [cps-gold-tables.md](cps-gold-tables.md) | samples and settings of the final tables, their cells and statistics |
| [occupations.md](occupations.md) | occupation codes over time, five categories, routineness, distances, entry requirements |
| [psid-sources.md](psid-sources.md) | PSID files, the variables kept, types and checks of bronze |
| [psid-panel.md](psid-panel.md) | PSID persons by wave: rows, reference person and spouse, samples, weights |
| [psid-demographics.md](psid-demographics.md) | PSID age, race, education, marital status, children; their repair between waves |
| [psid-labour-supply.md](psid-labour-supply.md) | PSID annual hours, weeks, full-time work, employment status, self-employment |
| [bea-capital.md](bea-capital.md) | IT and non-IT capital, user cost, output |
| [departures-from-aa-clean.md](departures-from-aa-clean.md) | where the CPS cleaning differs from the Stata code it is based on |
| [rule-index.md](rule-index.md) | every rule, with its section, decision and place in the code |

## Two CPS researches

The CPS is cleaned twice, under two names, each with its own settings and its own output (D-92). `cps` replicates Katz and Murphy with the cleaning of Acemoglu and
Autor. `inequality` differs only in the treatment of high and low wages. Every rule holds for both unless the text
names one of them.

| | `cps` | `inequality` |
|---|---|---|
| Topcode thresholds | those of `aa_clean`; a year without one passes with a warning | official IPUMS values; a year without one is an error |
| Topcoded wage | threshold × 1.5 through survey year 2009, then as delivered | Pareto tail through 1993, Census swap values 1994–2010, then as delivered |
| Flags of topcoded weekly and hourly wages | yes | no; the threshold and the method are kept instead |
| Cap on the hourly wage | in every year with a threshold | a setting, off by default |
| Low-wage limit in the final tables | $67 a week or $1.675 an hour, 1982 dollars | the same by default; a setting offers the pair with $40 |

Details: [cps-top-values.md](cps-top-values.md), [cps-wages.md](cps-wages.md),
[cps-gold-tables.md](cps-gold-tables.md).

## Conventions

- **Survey year and income year.** The March CPS of year $t$ asks about earnings, weeks and the longest job of
  year $t-1$. A *survey year* is the year of the interview, an *income year* the one before. Each rule says which
  one its years are.
- **Stages.** *Bronze* is the source as delivered (for the PSID, only the listed variables, D-136); *silver* is the cleaned data, one row per person; *gold* holds
  the samples and the aggregated tables. Real wages and experience are built in silver, beside the nominal values (D-26).
- **Rows are flagged, not dropped.** Silver drops only persons outside the universe. Every other restriction is a
  flag, applied in gold (D-20).
- **Missing values** are null, never a code, from silver on; bronze keeps the codes of the source. A flag that begins with `_prov_` records what a rule did to the row.
- **Names.** Variables in capitals (`INCWAGE`) are the source's own; those in lower case (`wage_annual_nom`) are built
  here. The source's `AGE` and `SEX` are kept as `AGE_SRC` and `SEX_SRC`, because the database does not tell `AGE` from
  `age` (D-36).
- **`aa_clean`** is the Stata code of Acemoglu and Autor for the March CPS, the main source of the CPS rules.
- **`D-n`** is an entry of [DECISIONS.md](../../DECISIONS.md), with the reason and the rejected options. A rule
  without an entry has its place in the code in [rule-index.md](rule-index.md) (D-131).

A rule is described once, with its years, reason, source and, where it was measured, its effect. Figures on the
effect come from the phase reports in [docs/reports/](../reports/) and are not recomputed when the data change.

## Where the old documents went

| Removed file | Now in |
|---|---|
| `docs/bea_silver_derivations.md` | [bea-capital.md](bea-capital.md) |
| `docs/aa_clean_ipums_variables.md` | [cps-sample-and-weights.md](cps-sample-and-weights.md#variables), corrected |
| `docs/harmonization_cleaning_plan.md` | the CPS documents above; it was a plan, now carried out |
| `docs/cleaning_known_issues.md` | [departures-from-aa-clean.md](departures-from-aa-clean.md); open items are in [BACKLOG.md](../../BACKLOG.md) and [QUESTIONS.md](../../QUESTIONS.md) |
