# CPS: education and experience

## Two definitions of education

`EDUC` changes its meaning in survey year 1992. Through 1991 it is the highest grade completed; from 1992 it is the
highest attainment, with degrees. The years in this document are survey years.

Only `EDUC` is read (D-45). Before 1992 `aa_clean` uses two questions instead, the highest grade attended and whether it
was completed, which IPUMS has merged into one code.

Codes 1 and 999 and missing values give a null group and a flag. A code outside the table of its period also gives
null and raises a warning (D-46).

NIU ("not in universe") in the tables below marks a person who was not asked.

## Education groups

The group is `educ_group`, and `educ_scheme` names the grouping used (D-79). A research uses one grouping at a time.

| Group | Five groups, the default (`cps_educ_educ5`) | Four groups (`cps_educ_educ4`) |
|---|---|---|
| 1 | less than high school | less than high school |
| 2 | high school | high school |
| 3 | some college | some college |
| 4 | bachelor's degree, or 4–5 years of college | bachelor's degree or more |
| 5 | post-college degree, or 6 and more years of college | – |

### Survey years 1962–1991: grade completed

| `EDUC` | Meaning | Five groups | Four groups | Years of schooling |
|---|---|---|---|---|
| 0 | NIU or no schooling | 1 | 1 | 0 |
| 2 | None or preschool | 1 | 1 | 0 |
| 10 | Grades 1, 2, 3, or 4 | 1 | 1 | 2.5 |
| 11 | Grade 1 | 1 | 1 | 1 |
| 12 | Grade 2 | 1 | 1 | 2 |
| 13 | Grade 3 | 1 | 1 | 3 |
| 14 | Grade 4 | 1 | 1 | 4 |
| 20 | Grades 5 or 6 | 1 | 1 | 5.5 |
| 21 | Grade 5 | 1 | 1 | 5 |
| 22 | Grade 6 | 1 | 1 | 6 |
| 30 | Grades 7 or 8 | 1 | 1 | 7.5 |
| 31 | Grade 7 | 1 | 1 | 7 |
| 32 | Grade 8 | 1 | 1 | 8 |
| 40 | Grade 9 | 1 | 1 | 9 |
| 50 | Grade 10 | 1 | 1 | 10 |
| 60 | Grade 11 | 1 | 1 | 11 |
| 70 | Grade 12 | 2 | 2 | 12 |
| 72 | 12th grade, diploma unclear | 2 | 2 | 12 |
| 73 | 12th grade, under 1 year of college | 3 | 3 | 12 |
| 80 | 1 year of college | 3 | 3 | 13 |
| 90 | 2 years of college | 3 | 3 | 14 |
| 100 | 3 years of college | 3 | 3 | 15 |
| 110 | 4 years of college | 4 | 4 | 16 |
| 120 | 5+ years of college | null | 4 | 17 |
| 121 | 5 years of college | 4 | 4 | 17 |
| 122 | 6+ years of college | 5 | 4 | 18 |

- **Code 73 is some college** (D-89, which replaced D-72). These people finished grade 12 and less than one year of
  college, and `aa_clean` counts them as some college. The code holds about 3.5% of hours. When it was counted as high
  school, the log relative supply of college labour was 0.06 below the series of Acemoglu and Autor up to income
  year 1990; now the largest difference is 0.014.
- **Code 121, five years of college, is in group 4** (D-86), as in the cell program of Acemoglu and Autor. The appendix
  of Autor, Goldin and Katz (2020) instead words the post-college group as 17 years and more.
- **Code 120, five or more years of college,** cannot be split between groups 4 and 5 and is null in the five groups.
  The data contain no such row (D-79, D-86).
- **Codes 10, 20 and 30** cover several grades, and 70 is the general code of grade 12. They are listed in case they
  occur (D-47).

### Survey years from 1992: attainment

| `EDUC` | Meaning | Five groups | Four groups |
|---|---|---|---|
| 0 | NIU or no schooling | 1 | 1 |
| 2 | None or preschool | 1 | 1 |
| 10 | Grades 1, 2, 3, or 4 | 1 | 1 |
| 20 | Grades 5 or 6 | 1 | 1 |
| 30 | Grades 7 or 8 | 1 | 1 |
| 40 | Grade 9 | 1 | 1 |
| 50 | Grade 10 | 1 | 1 |
| 60 | Grade 11 | 1 | 1 |
| 71 | 12th grade, no diploma | 2 | 2 |
| 73 | High school diploma or equivalent | 2 | 2 |
| 81 | Some college but no degree | 3 | 3 |
| 91 | Associate's degree, occupational/vocational program | 3 | 3 |
| 92 | Associate's degree, academic program | 3 | 3 |
| 111 | Bachelor's degree | 4 | 4 |
| 123 | Master's degree | 5 | 4 |
| 124 | Professional school degree | 5 | 4 |
| 125 | Doctorate degree | 5 | 4 |

Code 71, grade 12 without a diploma, is high school (D-45), so that the group stays comparable with grade 12 completed
before 1992.

## Years of schooling

`educ_years` depends on `EDUC`, sex and `race3` (D-51).

- **Through 1991** it is the grade completed, in the last column of the first table. Codes that cover several grades take
  the midpoint.
- **From 1992** each attainment is given the average years of schooling of its sex and race group, the constants of
  `aa_clean` (`cps_exper_post92.do`):

| `EDUC` | White men | Black men | Other men | White women | Black women | Other women |
|---|---|---|---|---|---|---|
| 0 | 0.32 | 0.92 | 0.62 | 0.62 | 0 | 0.31 |
| 2 | 0.32 | 0.92 | 0.62 | 0.62 | 0 | 0.31 |
| 10 | 3.19 | 3.28 | 3.24 | 3.15 | 2.9 | 3.03 |
| 20 | 7.24 | 7.04 | 7.14 | 7.23 | 7.03 | 7.13 |
| 30 | 7.24 | 7.04 | 7.14 | 7.23 | 7.03 | 7.13 |
| 40 | 8.97 | 9.02 | 9 | 8.99 | 9.05 | 9.02 |
| 50 | 9.92 | 9.91 | 9.92 | 9.95 | 9.99 | 9.97 |
| 60 | 10.86 | 10.9 | 10.88 | 10.87 | 10.85 | 10.86 |
| 71 | 11.58 | 11.41 | 11.5 | 11.73 | 11.64 | 11.69 |
| 73 | 11.99 | 11.98 | 11.99 | 12 | 12 | 12 |
| 81 | 13.48 | 13.57 | 13.53 | 13.35 | 13.43 | 13.47 |
| 91 | 14.23 | 14.33 | 14.28 | 14.22 | 14.33 | 14.28 |
| 92 | 14.23 | 14.33 | 14.28 | 14.22 | 14.33 | 14.28 |
| 111 | 16.17 | 16.13 | 16.15 | 16.15 | 16.04 | 16.1 |
| 123 | 17.68 | 17.51 | 17.6 | 17.64 | 17.69 | 17.67 |
| 124 | 17.71 | 17.83 | 17.77 | 17 | 17.4 | 17.2 |
| 125 | 17.83 | 18 | 17.92 | 17.76 | 18 | 17.88 |

Where `aa_clean` has one value for several codes (0 and 2, 20 and 30, 91 and 92), all of them take it. Rejected: one
constant for each education group; the values of white men for everybody.

## Potential experience

$$
\texttt{pexp} = \max\{\min(\text{age} - \text{schooling} - 7,\; \text{age} - 17),\; 0\}
$$

`age` is age at the survey after the ceiling of 90, and schooling is `educ_years` (D-51). The survey follows the income
year, so subtracting 7 counts experience in the income year from a school entry at age 6. The second term does not let
experience begin before age 17 at the survey, which is 16 in the income year. The formula is that of `aa_clean`; the
usual $\text{age} - \text{schooling} - 6$ was rejected.

Experience is not rounded here and is null where schooling is null. Rounding and grouping belong to the
[final tables](cps-gold-tables.md).
