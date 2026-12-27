# CPS: sample and weights

## Source and years

The microdata are the March CPS (ASEC) in the harmonized version of IPUMS, survey years 1962–2025, which is income
years 1961–2024. A research lists its samples and variables in its own request and cleans the years listed there
(D-96); `cps` and `inequality` request the same years.

Cleaning follows `aa_clean`, the Stata code of Acemoglu and Autor for survey years 1962–2009, whose errors are
corrected rather than repeated. The differences are listed in
[departures-from-aa-clean.md](departures-from-aa-clean.md).

One research uses one source. Files of the Census Bureau and of the NBER may feed researches of their own, and
series from different sources are compared, not spliced (D-106). At present the NBER files serve only to check IPUMS
(D-25), and Census files supply one thing, the swap values of [cps-top-values.md](cps-top-values.md#inequality).

### Variables

Which IPUMS variable stands for each field of `aa_clean`:

| `aa_clean` | IPUMS | Used for |
|---|---|---|
| `_year` | `YEAR` | survey year |
| `wgt` | `ASECWT` | person weight |
| `_popstat` | `POPSTAT` | universe |
| `age`, `sex`, `_race` | `AGE`, `SEX`, `RACE` | demographics |
| `_grdhi` with `grdcom` to 1991, `grdatn` from 1992 | `EDUC` | education |
| `clslyr` | `CLASSWLY` | class of worker, longest job last year |
| `_wkslyr` | `WKSWORK1`, before 1976 `WKSWORK2` (brackets) | weeks worked last year |
| `hrslyr` | `UHRSWORKLY` | usual weekly hours last year, from 1976 |
| `hours` | `AHRSWORKT` | hours last week, for the years before 1976 |
| `ftpt` | `FULLPART` | full-time or part-time last year |
| `_esr` | `EMPSTAT` | not in the labour force |
| `_incwag` | `INCWAGE` | annual wage through survey year 1987 |
| `incer1` | `INCLONGJ` | earnings of the longest job, from 1988 |
| `incwg1` | `OINCWAGE` | other wages, from 1988 |
| `ernsrc` | `SRCEARN` | whether the longest job was a wage job |
| `aincwag`; `aincer1`, `aincwg1` | `QINCWAGE`; `QINCLONG`, `QOINCWAGE` | allocated earnings |
| `occ` | `OCCLY` | occupation of the longest job |

`OCC`, the current occupation, and `HFLAG`, the part of the 2014 sample, have no counterpart in `aa_clean`. Hispanic
origin (`HISPAN`) is requested but no rule reads it.

## Universe

A person is kept if all three hold (D-30):

| Condition | Meaning |
|---|---|
| `POPSTAT` = 1 | civilian adult. The armed forces are not asked some of the questions |
| `AGE` ≥ 17 at the survey | at least 16 in the income year |
| `ASECWT` present and ≥ 0 | a valid record |

There is no upper age limit and no restriction on work or class of worker. These are choices of a sample, made in
the [final tables](cps-gold-tables.md).

## Weights

`weight` is the ASEC person weight `ASECWT`, not normalised (D-27).

**Survey year 2014 is a split sample.** Five eighths of the households answered the traditional income questions
(`HFLAG` 0) and three eighths the redesigned ones (`HFLAG` 1). `ASECWT` makes each part sum to the whole population
(313.4 million each), so a pooled total counts everyone twice. Both parts are kept, with weights multiplied by 5/8
and 3/8 (D-71). The factors are the shares of the sample design, a practice from the IPUMS forum and not an official
rule. IPUMS and the Census Bureau advise using one part per comparison: `HFLAG` 0 with earlier years, 1 with later.

**The 1966 weights are not halved**, although `aa_clean` halves them. The IPUMS weights of 1966 already sum to the
population: 137 million, between 134 and 139 million in the neighbouring years.

Weights multiplied by weeks and hours are in [cps-labour-supply.md](cps-labour-supply.md#labour-supply-weights).

## Sex, age and race

- **`sex`**: 1 male, 2 female; any other code is null and flagged (D-32).
- **`age`**: age at the survey, with 90 for everyone above 90 (D-33); `aa_clean` does this only before 1992. The top
  code of age in the source differs between years. Where it is below 90, the ceiling does not make years comparable, so
  the oldest ages should not be compared over time. The final tables end at 65.
- **`race3`**: 1 white (`RACE` 100), 2 black (200), 3 every other code, including all multiracial codes used from
  2003 (D-51). Race enters only years of schooling and the imputation of hours before 1976.
- **`RACE` 999 ("Blank")** gives a null `race3`, and with it null schooling and experience, and before 1976
  null imputed weeks and hours. This is provisional
  (D-55); the alternative, group 3 as in `aa_clean`, is open question Q-9 in [QUESTIONS.md](../../QUESTIONS.md).

## Class of worker

Three flags describe the longest job of the income year (`CLASSWLY`; D-39, D-44). Nobody is dropped by them.

| Flag | True | False | Null |
|---|---|---|---|
| `wage_worker` | 20, 22, 24, 25, 27, 28: wage and salary, private or government | 0, 10, 13, 14, 29 | 99, missing |
| `self_employed` | 10, 13, 14: incorporated or not | 0, 20, 22, 24, 25, 27, 28, 29 | 99, missing |
| `government_worker` | 24, 25, 27, 28 | 0, 10, 13, 14, 22, 29 | 20, 99, missing |

Code 0 is a person without a job last year and 29 an unpaid family worker. Code 20 is a wage worker whose sector is
not given, so `government_worker` is unknown for them. A code in none of the lists counts as False and raises a
warning; IPUMS also defines 21, 23 and 26.

## Gaps in coverage

- **Survey year 1963 has no education.** Income year 1962 is therefore in no final table (D-73). `aa_clean` skips the
  year too.
- **Survey year 1962** lacks `INCWAGE` for a quarter of the weighted sample. It counts 45 million wage workers against
  65 million in 1964, so total hours of income year 1961 are about 30% too low. The labour-supply table starts at
  income year 1963; the wage tables keep 1961 (D-73).
- **Hours a week last year** exist only from survey year 1976, and exact weeks likewise. Earlier values are
  imputed: see [cps-labour-supply.md](cps-labour-supply.md#before-survey-year-1976).
