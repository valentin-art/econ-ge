# PSID: demographics

The rules for age, race, education, marital status and children in the PSID panel. The panel itself is described in
[psid-panel.md](psid-panel.md). Silver holds the values reported in each wave (EP-96). The age (D-148) and
the race (D-151) are also repaired between waves; so is education (D-150, D-156 to D-158). This document gives no figures
from the data (D-134).

A code that gives no value becomes null, and `_prov_<name>_missing` is true there. The flag is false in a wave without the
variable. For race and marital status it is true only for a person with a record of their own in the family file: the
reference person, and for race also the spouse with code 2 (to 1982), 20 or 22. The other spouses, codes 9, 88, 90 and 92,
have no such record, so their race of the wave is null. The flags of age, race and education describe the values of the wave,
`age_reported`, `race3_reported` and `educ_years_reported`, not the repaired ones.

## Age

`age` = `survey_year` − birth year, so it grows by one a calendar year (D-148). The reported age is `age_reported`.

- **Birth year:** the most frequent of the person's reports, asked from 1983; a tie goes to the latest. Without one, the
  median of `survey_year` minus the reported age, rounded down (D-154). With `birth_year: latest` the last report counts instead of
  the most frequent one (D-164).
- **Impossible age:** where the result is outside 0–125, `age` is null; the reported age stays (D-154).
- `_prov_age` says `reported`, `filled` (no reported age) or `corrected`. Up to one year of difference is normal, because the month of the interview moves; two
  years or more (`corrected_from`) are marked `corrected`, an error of the report.
- In the reported age 1 means a child up to the second birthday, 999 is missing, and 0 means that the person is not in the
  wave.

## Race

`race3` is white, black or other, one value a person (D-151). The value of the wave is `race3_reported`, and `_prov_race3`
says `reported`, `filled` (no own value in the wave) or `corrected`.

- **Source:** the first mention in the family file, for the reference person from 1968 and the spouse from 1985.
- **Codes:** 1 is white, 2 black, 3–7 other; the rest is missing. Codes 3–7 change their meaning, but never include white or
  black. They include a Spanish American or Latino answer in 1968–1984 (code 3) and 1990–2003 (code 5); the list of races
  has none in 1985–1989 and from 2005, so the same person can change group there.
- **One value a person:** the most frequent of their own records in all waves; a tie goes to the latest. With `own_answer: latest` the last
  record counts instead (D-164). Both look only at the records that count by the next two rules.
- **Latino answers** count only if the person has no other independent answer (D-155). With only such answers the race is other.
  Example: Latino in 1997–2003 and white in 2005 and 2007 gives white. With `latino_answer: other` a Latino answer counts like any
  other (D-164), and the example gives other with `own_answer: most_frequent`.
- **Copies:** 1973–1984 repeat 1972, and a family that split off got the race of its main family. They count only
  if the person has no other record; among copies too, a Latino one counts only without another.
- **No record of their own:** null. Nothing is taken from parents, the head or the husband. A wife who left before 1985 and
  never was a reference person has no race.

## Education

**Years and groups (D-149).** `educ_years` comes from the individual file: 1968, 1972, 1975 and every wave from 1976. For
1969–1971, 1973 and 1974 it has no exact years for heads and wives. The groups are below 12, 12, 13–15, and 16 and more.
17 means some postgraduate work; in 1976–1982 it was recoded to 16 for heads and wives.

**The code 0** means no schooling, not applicable, or, in 1968, still in school. It is missing at first and becomes 0 years
only for a person who gave it as a reference person or spouse after 1968 and has no other answer in any wave (D-149). The rows
where they gave it get 0 at any age, their other rows from the age of filling (D-158). With `zero_years: missing` nobody gets 0 years
and these persons stay without education (D-164).

**Answers and copies (D-156).** Most records of reference persons and spouses repeat an older answer. Only answers enter the repair:

| Who | Waves | The record is an answer |
|---|---|---|
| Anyone | first valid record | always |
| Reference person | 1968, 1975, 1985, 2009 | always |
| Reference person | 1972, from 2013 | if it differs from the person's previous valid record |
| Spouse | 1968, 1972, 1975, 1985, 2009 | always |
| Spouse | from 2013 | if it differs from the person's previous valid record |
| Spouse | 1976 | with an interview of her own, or if new in the role |
| Reference person and spouse | 1995 | with a grade in the education module, or if new in the role |
| Reference person and spouse | the other waves | if the checkpoint says "new" |
| Other members of the family unit | every wave | always |
| Persons outside the family unit | every wave | never |

In every wave with a checkpoint, also 1976 and 1995, an unknown or empty code makes the record an answer if it differs from the person's
previous valid record (D-160).

A spouse is here a person with a record of their own in the family file; other spouse codes count as other members.

**The module of 1995 (D-156).** Its grade replaces the copy in the answer, not in `educ_years_reported`; a grade below 12 with a GED is 12.

**GED (D-159).** The individual file gives a reference person or spouse with a GED at least 12 years. The codebook describes 1985–1990 differently, so there
a grade below 12, also 0, with a GED status in the family file becomes 12 in the answer. In the current file no value needs it.
A GED sets no floor for a repaired copy: it takes the value of the answers around it.

**Repair, in this order (D-150, D-157).** The number of answers and the two ages are options of the research (D-164), here with their
values in `psid`: `min_answers` 3, `grow_before_age` 25, `fill_from_age` 25.

1. Special codes and 0 become missing.
2. From three answers (`min_answers`; with `never` this step is left out): the non-decreasing series nearest to the answers,
   made of values the person gave. 12, 12, 10, 12 becomes 12, 12, 12, 12;
   10, 12, 14, 16 does not change. Between equally near series the one with the values given more often wins (12, 10, 12
   becomes 12, 12, 12), then the one that keeps the later answers (12, 10, 14 becomes 10, 10, 14).
3. Copies and waves without a value between two answers:
   - Equal answers: the same value.
   - A rise with a school date E, later than the wave of the earlier answer and not later than the wave of the new one: from
     E on the new answer; before E the larger of the old answer and the new one less one year for each year before E. This works
     at any age. Example: 13 in 1979, copied to 1984, 16 in 1985 with a degree in 1984 becomes 13, 13, 13, 14, 15, 16, 16.
   - A rise without such a date, the earlier answer given before 25 (`grow_before_age`): one year more each calendar year, up to the new answer. With 13
     at age 20 the same case becomes 13, 14, 15, 16, 16, 16, 16.
   - Otherwise, also when the answers fall or the age is unknown: the earlier answer until the next one.
4. After the last answer a copy keeps it, and a wave without a value takes it from age 25 (`fill_from_age`). Before the first answer waves are
   filled with it from the same age. Waves between two answers are filled at any age.
5. The group follows from the years.

**School dates** come from 1985, 1995 and 2009, for reference persons and spouses. For 12 it is the year of high school
graduation; for 16 the year of the degree, else the last year in college; for 13–15 and 17 the last year in college; in 1995
the last year in school. The date of an answer that step 2 changed is not used.

`_prov_educ_years` says `reported`, `filled` (no reported value) or `corrected`. `educ_answer` holds the person's own
answer before step 2 and is null for a copy; `educ_school_year` holds its school date.

With fewer answers than `min_answers` no answer is corrected. A single odd first or last answer stays (D-157); the phase notebook marks it. The categories
in the family files of 1969–1974 only check the result.

## Marital status and children

- **`marital_status`** covers reference persons and spouses: married or cohabiting, never married, widowed, divorced,
  separated. It is the generated variable of the family file and is not repaired (D-152).
- **1968** has a code 8, married with the spouse absent, which counts as separated.
- **A spouse** is 1, whatever the reference person's record says. A partner in the first year (code 88) has no status, because
  the variable counts only permanent cohabitation as marriage (D-153). This holds for either role of the partner.
- **`children_in_family`** is the number of persons under 18 (`children_under_age`) in the family unit other than the reference person and spouse,
  their own children or not. It is counted from the rows of silver; a person of unknown age is not counted. The age is the repaired
  one (D-154). A partner in the first year whose role is `other` counts if below this age (D-164).

## Report

`demographics.csv` gives the share of each value by wave: unweighted, and with each of the two weights. It covers the persons
in the family unit in the sample for analysis (D-139); education only at ages 25–64. Missing values are a line of their own
and part of the total.

`repairs.csv` gives, for `age`, `race3` and, at ages 25–64, `educ_years`, the persons and the unweighted share of each status by wave: `reported`, `filled`,
`corrected` or `missing`. It covers the same persons, and missing values are part of the total (D-146). A status that nobody has
in a wave has no line.

`education_zeros.csv` gives the persons with zero years (D-149, D-158) by birth decade and sample. It covers the same persons at any age, and
each is counted once over all waves; `missing` is an unknown birth year. The age limits hold for the reports only: silver has the education at every age.
