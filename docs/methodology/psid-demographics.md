# PSID: demographics

The rules for age, race, education, marital status and children in the PSID panel. The panel itself is described in
[psid-panel.md](psid-panel.md). Silver holds the values reported in each wave (EP-96). The age (D-148) and
the race (D-151) are also repaired between waves; the steps for education (D-150) are not built yet. This document gives no figures
from the data (D-134).

A code that gives no value becomes null, and `_prov_<name>_missing` is true there. The flag is false in a wave without the
variable. For race and marital status it is true only for a person with a record of their own in the family file: the
reference person, and for race also the spouse with code 2 (to 1982), 20 or 22. The other spouses, codes 9, 88, 90 and 92,
have no such record, so their race of the wave is null. The flags of age and race describe the values of the wave,
`age_reported` and `race3_reported`, not the repaired ones.

## Age

`age` = `survey_year` − birth year, so it grows by one a calendar year (D-148). The reported age is `age_reported`.

- **Birth year:** the most frequent of the person's reports, asked from 1983; a tie goes to the latest. Without one, the
  median of `survey_year` minus the reported age, rounded down (D-154).
- **Impossible age:** where the result is outside 0–125, `age` is null; the reported age stays (D-154).
- `_prov_age` says `reported`, `filled` (no reported age) or `corrected`. Up to one year of difference is normal, because the month of the interview moves; two
  years or more are marked `corrected`, an error of the report.
- In the reported age 1 means a child up to the second birthday, 999 is missing, and 0 means that the person is not in the
  wave.

## Race

`race3` is white, black or other, one value a person (D-151). The value of the wave is `race3_reported`, and `_prov_race3`
says `reported`, `filled` (no own value in the wave) or `corrected`.

- **Source:** the first mention in the family file, for the reference person from 1968 and the spouse from 1985.
- **Codes:** 1 is white, 2 black, 3–7 other; the rest is missing. Codes 3–7 change their meaning, but never include white or
  black. They include a Spanish American or Latino answer in 1968–1984 (code 3) and 1990–2003 (code 5); the list of races
  has none in 1985–1989 and from 2005, so the same person can change group there.
- **One value a person:** the most frequent of their own records in all waves; a tie goes to the latest.
- **Latino answers** count only if the person has no other independent answer (D-155). With only such answers the race is other.
  Example: Latino in 1997–2003 and white in 2005 and 2007 gives white.
- **Copies:** 1973–1984 repeat 1972, and a family that split off got the race of its main family. They count only
  if the person has no other record; among copies too, a Latino one counts only without another.
- **No record of their own:** null. Nothing is taken from parents, the head or the husband. A wife who left before 1985 and
  never was a reference person has no race.

## Education

**Years and groups (D-149).** `educ_years` comes from the individual file: 1968, 1972, 1975 and every wave from 1976. For
1969–1971, 1973 and 1974 it has no exact years for heads and wives. The groups are below 12, 12, 13–15, and 16 and more.
17 means some postgraduate work; in 1976–1982 it was recoded to 16 for heads and wives.

**The code 0** means no schooling, not applicable, or, in 1968, still in school. It is missing at first and becomes 0 years
only for a person who gave it as a reference person or spouse after 1968 and has no other answer in any wave.

**Real answers and copies.** Reference persons and spouses were asked when they were new in that role; the checkpoint "new
head / new wife" of each wave shows it. Everyone was asked again in 1975, 1985 and 2009, all wives in 1972, wives with a
questionnaire of their own in 1976, and persons aged 5–49 in 1995; from 2013 there is an update in every wave. Other answers
are copies. The school dates come from 1985, 1995 and 2009.

**Repair, in this order (D-150):**

1. Special codes and 0 become missing.
2. From three answers: the non-decreasing series nearest to the answers. 12, 12, 10, 12 becomes 12, 12, 12, 12; 10, 12, 14,
   16 does not change.
3. From four answers and at 25 or over: a single odd first or last answer takes its neighbour's value.
4. Late growth: a rise after copied answers moves to the years when it happened. Real answers do not change.
   - **With a school date.** E is the year that belongs to the new answer: high school graduation for 12, the degree for 16,
     the last year in college for 13–15 and 17, the last year in school in 1995. Copies from E on take the new answer.
     Earlier copies take the larger of the old answer and the new one less one year for each year before E. This works at
     any age. Example: 13 in 1979, copied to 1984, 16 in 1985 with a degree in 1984 becomes 13, 13, 13, 14, 15, 16, 16.
   - **Without one** (no date, a date not later than the last real answer, still in school). If the last real answer was
     given before 25, the copies grow by one year a calendar year up to the next answer: with 13 at age 20 the same case
     becomes 13, 14, 15, 16, 16, 16, 16. From 25 the rise stays where it was reported.
5. Missing years between equal answers are filled; between different answers of one group only the group is filled. At 25 or
   over the nearest earlier answer is used, or the nearest later one.
6. The group follows from the years.

With one or two answers nothing is corrected. Some jumps will stay; the phase notebooks show them. The categories in the family files of 1969–1974 only check the result.

## Marital status and children

- **`marital_status`** covers reference persons and spouses: married or cohabiting, never married, widowed, divorced,
  separated. It is the generated variable of the family file and is not repaired (D-152).
- **1968** has a code 8, married with the spouse absent, which counts as separated.
- **A spouse** is 1, whatever the reference person's record says. A partner in the first year (code 88) has no status, because
  the variable counts only permanent cohabitation as marriage (D-153).
- **`children_in_family`** is the number of persons under 18 in the family unit other than the reference person and spouse,
  their own children or not. It is counted from the rows of silver; a person of unknown age is not counted. The age is the repaired
  one (D-154).

## Report

`demographics.csv` gives the share of each value by wave: unweighted, and with each of the two weights. It covers the persons
in the family unit in the sample for analysis (D-139); education only at ages 25–64. Missing values are a line of their own
and part of the total.

`repairs.csv` gives, for `age` and `race3`, the persons and the unweighted share of each status by wave: `reported`, `filled`,
`corrected` or `missing`. It covers the same persons, and missing values are part of the total (D-146). A status that nobody has
in a wave has no line.
