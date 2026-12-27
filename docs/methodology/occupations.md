# Occupations

The first part describes how the occupation codes of the CPS, which change seven times, become one classification and five
categories. The second describes what is measured about an occupation: how routine it is, how far it is from others and how
hard it is to enter. All years are survey years. The descriptions of occupations come from the Dictionary of Occupational
Titles (DOT) and its successor, the database O*NET, both of the US Department of Labor; O*NET uses the Standard Occupational
Classification (SOC).

# Part 1. Codes and categories

## The common classification

Two variables are mapped in the same way: `OCC`, the current job, and `OCCLY`, the longest job of last year. The target is
`occ1990dd`, the 330 consistent occupations of Dorn (2009) and Autor and Dorn (2013) (D-112).

| Survey years | Source classification | Route to `occ1990dd` |
|---|---|---|
| 1962–1967 | 37 coarse groups for `OCC`, 25 for `OCCLY` | none: only the five categories below |
| 1968–1970 | Census 1960 | Dorn's table |
| 1971–1982 | Census 1970 | Dorn's table |
| 1983–1991 | Census 1980 | Dorn's table |
| 1992–2002 | Census 1990 | Dorn's table |
| 2003–2010 | Census 2000 | Dorn's table (code × 10) |
| 2011–2019 | Census 2010 | Dorn's table |
| 2020–2025 | Census 2018 | own table: 2018 code → `OCC10LY` → `occ1990dd` |

- **Columns** (D-116): `occ1990dd`, `occ_group` (category) and `occ_ambiguous` for the current job, the same with `_ly` for last
  year, and `occ_class`, the source classification.
- **Why this classification.** The codes present in every scheme since 1983 hold 99.1% of employment, against 96.0% and 92.1%
  in the harmonized IPUMS variables `OCC90LY` and `OCC10LY`, and the task data are keyed to it.
- **From 2020** no published table was available. Every 2018 code in the data has exactly one `OCC10LY`, the IPUMS recode to
  2010 codes, which then follows the table of 2011–19.
- **Gaps in Dorn's tables.** 34 codes in 2003–10 (0.13% of civilian employment) and 44 in 2011–19 (0.05%) are missing. They go
  through the IPUMS recode to 1990 codes, `OCC90LY`, and Dorn's table for 1990 (D-117).
- **Target 874** in Dorn's table for 1990 is not an `occ1990dd` code. It is taken for a slip of 873, production helpers, as the
  table for 1980 has it (D-122).
- **Reliability.** Detailed codes start in 1968 and are reliable from 1983. Before 1968 no detail is imputed.

### Persons without an occupation

The occupation is null, and flagged, for:

- persons without a job: code 999 through 1975, 0 from 1976, and 99 in 1962–67. In 1968–70 code 0 is a real occupation; no decision
  was recorded for these codes, which follow the source;
- the military: 905 in 1983–2002, 9840 from 2003. The persons stay in the data, since dropping them would change every wage sample,
  and a sixth category was not wanted (D-116);
- codes in no table: 659 and 775 (1971–82) and 994 (1968–82), about 30 persons in all.

## Five categories

| `occ_group` | Category | Occupations |
|---|---|---|
| 1 | Non-routine cognitive | managers, professionals, technicians |
| 2 | Routine cognitive | sales, office |
| 3 | Routine manual | production, operators, laborers |
| 4 | Non-routine manual | protective, food and cleaning, personal services |
| 5 | Agriculture | farm occupations |

The groups are those of Acemoglu and Autor (2011) (D-113, D-119), with these choices:

- **Agriculture is a category of its own.** Acemoglu and Autor drop it, but a general-equilibrium model needs all employment.
- **Protective services are non-routine manual,** as in Acemoglu and Autor. Cortes and Gallipoli put them in non-routine
  cognitive.
- **Animal caretakers except on farms** (472) are a service, not agriculture.
- **Teaching assistants** stay routine cognitive after 2019, as under the 2010 codes.
- **The category is not derived from task scores.** The highest of the three task scores gives the same group for only 41–54% of
  employment.

For 1962–67 the coarse codes are assigned directly (D-119):

| Category | `OCC` 1962–67 | `OCCLY` 1963–67 |
|---|---|---|
| 1 | 1–6, 8–10 | 1–6, 8–10 |
| 2 | 11–14 | 11–14 |
| 3 | 15–28, 35–37 | 15–20, 25 |
| 4 | 29–32 | 21–23 |
| 5 | 7, 33, 34 | 7, 24 |

**Breaks.** When the classification changes, the share of a category moves by at most 2.6 points, against 0.3 on average in other
years. The breaks are not corrected (D-113).

## Ambiguous codes

`occ_ambiguous` marks a code whose `occ1990dd` is not certain. It never changes the code and is meant for robustness checks, not
for the main sample (D-118). The criterion is a setting:

| Criterion | A code is ambiguous if | Years |
|---|---|---|
| `routes`, the default | the main route and the route through `OCC90LY` give different `occ1990dd` | from 1968 |
| `census2018` | the 2010 codes from which a 2018 code was formed have different `occ1990dd`; those without one are ignored | 2020–2025 |
| `tp59` | at least 20% of its workers would get another `occ1990dd`, or none, through their 1980 code | 1971–1982 |
| `any` | one of the above holds; it adds to `routes` only in 1971–82 and 2020–25 | from 1968 |

- **`tp59`** uses Census Technical Paper 59, in which the same workers have 1970 and 1980 codes. With the limit of 20%, 81 of 424
  codes are ambiguous, 22% of employment in 1971–82. The limit is a judgement: 50% would miss managers not elsewhere classified, with
  45%, and 10% would flag codes that hardly split (D-123). On average 14.2% of workers move to another `occ1990dd` and 3.9%
  to another category.
- **False means only that no disagreement was found.** In 1992–2002 `OCC90LY` is almost the source code itself. By `routes` the
  flagged share of employment is 11.5% in 1968–70, 3.0% in 1971–82, 2.0% in 1983–2002 and 5–6% later. These levels cannot be compared
  between classifications.
- The flag is null for filled codes and where a criterion has no source. Under `census2018`, codes 8000 and 9240 stay unflagged:
  their origins agree with each other but not with our table.

## Coverage and mobility

At least 99.99% of the employed have an `occ1990dd` by `OCC` and 99.79% by `OCCLY` from 1968, weighted, in `cps`.

Mobility is measured for all employed persons aged 17 and over (D-120), in two ways:

| | Pairs | Changed `occ1990dd` | Changed category |
|---|---|---|---|
| Between surveys, 1979–2025 | the same person in two adjacent March surveys: equal `CPSIDP` and sex, age up by 0–2 years; weight of the first survey | 36.9–50.6% | 16.1–22.9% |
| Within an interview, from 1970 | the job last year against the current job | 7.2–12.6% | 2.5–7.2% |

- **Coding errors are not corrected,** so the levels are too high, above all between surveys.
- **1983 and 2003:** the new classifications raise mobility between surveys for one year.
- **No linked pairs** end in 1963–78, 1986 or 1996, because `CPSIDP` does not link those surveys.
- **1968–69 cannot be used within an interview.** The two source codes disagree for 32.5% and 29.8% of the employed, against
  10.5% in 1970. This is already in the IPUMS data, in all occupations; the cause is not known. Categories in 1966–67 are
  high too (15.2% and 16.8%, against 10.5–11.1% in 1963–65).

# Part 2. Measures of an occupation

The measures are side tables keyed to `occ1990dd` (D-128). They describe occupations, not persons, are the same in all years, and
no table of the CPS uses them yet. Unlike other cleaned data they combine several sources; this is a known exception.

| Measure | Source | Occupations with a value, of 330 |
|---|---|---|
| Routineness, `rti` | DOT 1977 | 330 |
| Task distance, `task_distance` | O*NET, version archived by Acemoglu and Autor | 328 |
| Required education, `required_education` | O*NET 31.1 | 327 |
| Preparation, `job_zone` | O*NET 31.1 | 329 |
| Knowledge distance, `knowledge_distance` | O*NET 31.1 | 329 |

**The sources are never joined into one series** (D-114). The routine scores of DOT and O*NET correlate at only 0.26 (cognitive)
and 0.40 (manual), so a splice would look like technological change.

## Routineness

$$
\text{RTI} = \ln R - \ln M - \ln A
$$

with the routine, manual and abstract scores of Autor and Dorn (2013) from the Dictionary of Occupational Titles of 1977 (D-114).

- **Floor** (D-125). The manual score is zero for 19 occupations and the abstract one for one, and zero has no logarithm. As in
  Autor and Dorn, the scores of the lowest 5% of workers are raised to the score at the 5th percentile, separately for $M$ and $A$. The
  routine score has no zeros and no floor.
- **The percentile is weighted by employment** in the CPS of 1980 (`OCC`, `ASECWT`), in place of the 1980 Census of the paper. The
  floors are about 0.592 for abstract and 0.015 for manual. Without weights the manual one would be zero.
- **Weakness.** $\ln 0.015 = -4.2$, so an occupation with a floored manual score gets a very high RTI from this term alone. Most of the
  highest values are of this kind. 48 occupations have a floored score, marked by `floored_manual` and `floored_abstract`. Ranks or shares are
  safer than levels.
- **RTI is not standardized;** its user does this on their own sample.

## Task distance

$$
d_{ab} = \frac{1}{2}\left(1 - \frac{z_a' z_b}{\lVert z_a \rVert \, \lVert z_b \rVert}\right)
$$

where $z_a$ is the vector of standardized scores of occupation $a$ (D-114; Gathmann and Schönberg 2010, Cortes and Gallipoli 2018). It lies
between 0 and 1 and is 0 for an occupation with itself.

- **Features:** the importance of 93 items of O*NET, 52 Abilities and 41 Work Activities (D-124). With the five DOT scores alone, drivers
  and janitors come out almost identical (0.04).
- **Version:** the one in the archive of Acemoglu and Autor, with scores mostly of 2003–09. It covers the occupations that later
  classifications merged. The measure is one fixed version for all years and is interpreted from 2003, when the regular collection of O*NET
  starts.
- **Suppressed values.** O*NET recommends suppressing some estimates; the recommendation is not followed, and no decision was
  recorded for it.
- **Standardization** gives every occupation the same weight, so no base year is needed; finely divided groups of occupations count more.
- **Mapping,** each step a weighted mean:
  1. detailed O*NET occupations to six-digit SOC codes, equal weights;
  2. SOC to 2000 Census codes, weights of the archive;
  3. 2000 Census codes to `occ1990dd` by Dorn's table, with the employment weights of the archive. The archive's own mapping differs for 7
     of 471 codes (2.4% of the weight) and sends, among others, air traffic controllers and three groups of supervisors to "managers
     n.e.c."; it is not used.
- **No value** for 349 (other telecom operators) and 415 (supervisors of guards), whose only SOC is a residual one without scores. They
  hold less than 0.1% of employment and are not filled from similar occupations, because the distance to those would then be near zero by
  construction.

## Entry requirements

The task distance is symmetric, and entry is not: a physician can become a manager, the reverse is unlikely. Entry is therefore
measured separately, by levels of each occupation (D-126). A directed cost of moving is left to the model.

- **`required_education`**, the main measure: the mean of the 12 O*NET categories of required education, from 1, less than high
  school, to 12, post-doctoral training, weighted by the share of respondents.
- **`job_zone`**: the preparation needed, with education, experience and training on the job. Version 31.1 merges zones 1 and 2,
  so it has four levels, 2 to 5. Physicians and chief executives are both 5, so it is not enough alone.

Both scales are ordinal, and their means assume equal steps between levels.

## Knowledge distance

The formula of the task distance over the importance of the 33 Knowledge items of O*NET 31.1 (D-126). Physicians and registered nurses
are 0.02 apart; physicians and programmers 0.67.

## How O*NET 31.1 reaches the occupations

Required education, Job Zone and knowledge are mapped in the same way (D-126), each step a weighted mean:

1. detailed O*NET occupations to six-digit SOC codes, equal weights;
2. SOC to 2018 Census codes by the Census code list, equal weights;
3. 2018 Census codes to `occ1990dd` as in Part 1, weighted by employment in the CPS of 2020–25.

**Merged occupations** (D-127). 24 of the 330 occupations no longer exist among the 2018 codes, and one more (336) has no scores.
Together they hold 1.9% of employment in 1968–82 and 0.07% in 2020–25. Such an occupation takes the scores of its successor:

- the successor is the 2010 code (`OCC10LY`) most frequent among its workers in 1968–2019, if it holds at least half of them;
- the value is the mean over the 2018 codes of that 2010 code, weighted by their employment in 2020–25;
- for knowledge the whole set of 33 scores is taken from the successor, never a part of it;
- a flag marks every filled value (`required_education_filled`, `job_zone_filled`, `filled`).

This is an imputation: a filled occupation cannot be told from its successor in these measures. In the archive, where both have scores,
the median task distance between such an occupation and the one that absorbed it is 0.18, against 0.51 for a random pair. The limit of
one half is a judgement. In the standardization of knowledge a successor counts twice.

**No value** remains for 349 in all three measures, and for farmers (473) and farm managers (475) in required education, for whom 31.1 has
no data.

## Checks against other sources

Correlations over occupations, or over pairs for distances, without weights. No limit is applied to them (D-125).

| Measure | Compared with | Correlation |
|---|---|---|
| RTI | the same idea on the O*NET composites of Acemoglu and Autor (2011) | 0.48 |
| Routine score | O*NET routine cognitive, routine manual | 0.26, 0.40 |
| Abstract score | O*NET analytical, interpersonal | 0.70, 0.55 |
| Manual score | O*NET non-routine manual physical | 0.51 |
| Task distance | the same formula on five DOT scores | 0.48 |
| Task distance | the same formula on O*NET 31.1 | 0.86 |

The O*NET version of RTI is $z(\text{routine}) - z(\text{non-routine cognitive}) - z(\text{non-routine manual physical})$, without
logarithms, because the composites are already standardized.

## How to use the measures

- **The choice between DOT and O*NET matters far more than the version of O*NET.** A result that rests on RTI should be checked on
  O*NET too.
- **Distances do not give the direction of a move.** Physicians and nurses are close in knowledge, but need 11.3 and 7.0 in
  education.
- **A small task distance is not an easy entry.** Financial services sales are the nearest occupation to lawyers and judges in tasks
  (0.06), but much farther in knowledge (0.27).
