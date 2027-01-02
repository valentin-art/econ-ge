# PSID: labour supply

Hours, weeks, employment and self-employment of reference persons and spouses in the PSID panel. The panel itself is described in
[psid-panel.md](psid-panel.md). This document gives no figures from the data (D-134).

Two dates: hours and weeks describe the year before the interview, `income_year`; employment status and self-employment describe the day of
the interview, in `survey_year`. Nothing here is filled from other waves, and the years between the waves after 1997 stay empty (D-171).

A code that gives no value becomes null, and `_prov_<name>_missing` is true there. The flag is false for a person without a source, such as a
child, or in a wave without the variable.

## Annual hours

`annual_hours` is the total published by the PSID (D-165), as in Heathcote, Perri and Violante (2010) and Guvenen (2009). Reference persons and
the spouses with a record of their own in the family file (codes 2, 20 and 22) have it in every wave. Zero means no work for money in the year.

| Waves | What the total covers |
|---|---|
| 1968–1981 | work for money; the codebooks do not say whether overtime and extra jobs are in |
| 1982–2001 | main jobs, overtime and extra jobs |
| 2003–2023 | all jobs and overtime |

The changes are not corrected.

- **Limit:** a total above `labor.max_annual_hours` is missing. This covers the code 9999: "9,999 or more" to 1979, and the Latino
  families in 1994–1995. The codebooks end at 5,840 hours from 1980, so the lowest limit allowed, 5,840, changes only 1968–1979.
- **Wild codes:** the codebooks name two, 6,730 for spouses in 1994 and 7,800 for reference persons in 1996. Both are missing.
- **Assigned by the PSID:** `_prov_annual_hours` is `reported`, `assigned` or `unknown` (D-166). The accuracy code belongs to the total in
  1968–1984 and to its parts in 1985–1992 and from 2009, where one assigned part makes the total `assigned`. There is none in 1993–2007.
  Code 0 is `reported`; codes 1 and 2 are `assigned`, also 5 in 1968 (an estimate the PSID calls not accurate) and 3 to 5 from 2009. An empty
  or other code makes the total `unknown`, unless another part is assigned, and the job warns with `unknown_labor_code`.
- **No one is dropped** for few or many hours. The published limits, from 260 or 520 to 5,110 or 5,200, are sample rules for gold (D-171).
- **A spouse the interview did not ask about, 1994–1996 (D-175):** if the interviewer's checkpoint G49 says that no wife is in the family unit
  (code 5), but the family has a spouse with a record of their own, 0 hours and 0 weeks are missing with their flags, and so are the usual
  hours. Values above 0 stay. From 1997 the codebooks count the same number of wives by both, so there is no such rule.

## Weeks and weekly hours

`weeks_worked` and `usual_hours` are computed by the PSID and exist from 1994 (D-167). `hours_scheme` is `psid_main_jobs` to 2001 and
`psid_all_jobs` from 2003. Weeks are weeks of actual work, without sickness, vacation, strikes and unemployment. `usual_hours` is null
for a person who did not work in the year, as in the CPS. Weeks above 52 and weekly hours above 112, the highest in the codebooks, are missing;
this covers the codes 99.9 and 999.

From 1994 the job checks that weeks × weekly hours + overtime, and extra jobs to 2001, give the PSID total (D-172). It warns with
`hours_identity` if this holds for a smaller share of the reference persons or spouses of a wave than `labor.hours_match_share` (D-174).

- **Tolerance:** 0.5 × weeks + 0.05 × weekly hours + 1, for the rounding of the parts; in 2019, where weeks are whole, 0.5 × weekly hours.
- **Who is checked:** persons with a total of 1 to 5,839 hours, without a missing part and without a code the codebook calls wild.
- **1994:** the codebook leaves extra jobs out of the formula of the spouse, unlike all other waves. The check counts them.

## Full-time and full-year

| Column | Rule | Waves |
|---|---|---|
| `full_time_year` | `annual_hours` of at least `labor.full_time_hours`, 1,820 in `psid`, as in the CNEF | all |
| `full_time` | `usual_hours` of at least 35 | from 1994 |
| `full_year` | `weeks_worked` of at least 40 | from 1994 |

Each is null where its source is null (D-168).

Do not compare the level of `full_time_year` with the CPS. PSID hours are of actual work, without vacation and sickness; CPS weeks count paid
vacation and sick leave as work. A person with 37.5 hours a week and four weeks of vacation has 1,800 hours in the PSID, below the limit, and
1,950 in the CPS.

## Employment status

`employment_status` has the six codes of 1968–1975 (D-169); `employment_code` keeps the delivered code.

| `employment_status` | 1968–1975 | From 1976 |
|---|---|---|
| 1 employed, also if on temporary layoff or sick leave | 1 | 1, 2 |
| 2 unemployed | 2 | 3 |
| 3 retired or disabled | 3 | 4, 5 |
| 4 keeping house | 4 | 6 |
| 5 student | 5 | 7 |
| 6 other | 6 | 8 |

- `nilf`, not in the labour force, is status 3 to 6.
- **Codes without a value:** 0, the question does not apply, is null without the flag; 9 and codes not in the codebook are null with it.
- **Who has it:** reference persons in all waves; spouses in 1976, 1979 and from 1980; the other members of the family unit from 1980, if the PSID
  asked about them. Spouses have none in 1968–1975, 1977 and 1978.
- **Source:** the family file to 1979, the individual file from 1980. From 1994 a person can give several answers, and the PSID puts one of them
  into the individual file by a fixed order.

## Self-employment

`self_employment` is 1 someone else only, 2 both, 3 self only, for the current main job (D-170). From 2003 the question also covers the
most recent job of people who do not work, so it counts only if the main job is current. Spouses have it in 1976 and from 1979. The code 4 of
reference persons in 1997 is a wild code and is missing. Who was asked changes between waves; this is not corrected. In 1984, for
example, retired, disabled, housekeeping and student persons who worked more than 10 hours a week were asked too. The code 0 is null without the
flag; 8, 9 and codes not in the codebook are null with it.

## Reports and the check of spouses

Both reports cover reference persons and spouses aged 25–64 in the family unit and in the sample for analysis.

- `labor_supply.csv`, by wave and sex: mean hours of all and of those with hours above 0, the share with hours above 0, the share employed
  (status 1), and the share whose hours are missing. The columns with `_long` are weighted by `weight_long`. Each mean and share leaves out the
  persons without a value. In 1968–1975, 1977 and 1978 spouses have no employment status, so `share_employed` covers reference persons only:
  do not compare the women of these waves with the others. `persons_with_status` gives the number of persons with a status. A spouse without a
  record of their own has no source for hours, so they count in `persons` but not as missing.
- `labor_provenance.csv`, by wave: the share of each status of `annual_hours`. Here `missing` is every person without hours, also a spouse
  without a record of their own.

The job warns with `hours_without_spouse` if a family has spouse hours above 0, within the limit and not a wild code, but no person who is a
spouse with a record of their own. Those hours belong to nobody in silver.
The warning is expected in 1994, 1995, 1996 and 1999: some of these families have a partner of the first year (code 88), others no spouse at all.
The files do not show whose hours these are (D-175). In any other wave, check the variable and the spouse codes.
