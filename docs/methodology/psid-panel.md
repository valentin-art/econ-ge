# PSID: panel

How the family files and the individual file of the PSID become one row per person and wave: who has a row, who is the
reference person or the spouse, which sample a person comes from, and which weights are kept. The files are described in
[psid-sources.md](psid-sources.md). Agents write this code without access to the data (D-134), so this document gives
no figures from them. Page numbers are those of the codebook of `IND2023ER`.

## Key and join

- **Person.** `person_id` = `ER30001` × 1000 + `ER30002`: the 1968 interview number and the person number, unique for
  every individual (p. 2). It never changes.
- **Family.** Each wave of the individual file is joined to its family file by the interview number of that wave,
  `family_id`. For 1968 this is `V3`, not the interview number `V2`: the codebook calls `V3` the link with later
  reinterviews (D-141). `family_id` is new in every wave and does not follow a family over time.
- **Years.** `survey_year` is the wave, `income_year` the year before it. The PSID asks about the previous year in every
  wave, also after 1997, when the interviews are two years apart.

The names of the variables in each wave are in `config/parsing/psid/panel.yaml` (D-21). Silver requires only the key and
the two weights (D-145). Other variables of the individual file that do not change between waves, such as `stratum` or
`ER32006`, are listed in `person` and can be left out or added there.

## Options of a research

A PSID research is a folder `config/cleaning/<name>/` whose name starts with `psid` (D-163). `build_psid_panel --config <name>` writes
`silver/<name>/` and `reports/<name>/`, so a trial does not change the main panel, `psid`. The folder holds `pipeline.yaml`, the rules the
user can change (D-164). The names and codes of `panel.yaml` are shared: a variable added there appears in every research.

| Option | What it decides | Allowed | In `psid` |
|---|---|---|---|
| `age.corrected_from` | from what difference to the repaired age a reported age is `corrected` ([Age](psid-demographics.md#age)) | whole number from 1 | 2 |
| `age.birth_year` | which birth year counts if the reports of a person differ | `most_frequent`, `latest` | `most_frequent` |
| `race.own_answer` | which race counts if the answers of a person differ ([Race](psid-demographics.md#race)) | `most_frequent`, `latest` | `most_frequent` |
| `race.latino_answer` | whether a Latino answer counts only without another answer, or like any other | `only_without_another`, `other` | `only_without_another` |
| `education.min_answers` | from how many answers falls in education are smoothed ([Education](psid-demographics.md#education)) | whole number from 2, or `never` | 3 |
| `education.grow_before_age` | below what age at the earlier answer a rise without a school date goes up a year each year; 0 means never | 0–125 | 25 |
| `education.fill_from_age` | from what age years are filled in before the first answer, after the last one and for persons with zero years | 0–125, not below `grow_before_age` | 25 |
| `education.zero_years` | whether a reference person or spouse whose only answer is "no schooling" gets 0 years | `own_answer`, `missing` | `own_answer` |
| `family.first_year_partner` | the `role` of a partner in the first year, code 88 from 1983 ([Reference person and spouse](#reference-person-and-spouse)) | `spouse`, `other` | `spouse` |
| `family.children_under_age` | below what repaired age a member counts in `children_in_family` ([Children](psid-demographics.md#marital-status-and-children)) | 1–30 | 18 |
| `labor.max_annual_hours` | above what total annual hours are missing ([Annual hours](psid-labour-supply.md#annual-hours)) | 5,840–8,760 | 8,760 |
| `labor.full_time_hours` | from what annual hours `full_time_year` is true ([Full-time and full-year](psid-labour-supply.md#full-time-and-full-year)) | 1–5,840 | 1,820 |
| `labor.hours_match_share` | below what share of agreeing persons the job warns with `hours_identity` ([Weeks and weekly hours](psid-labour-supply.md#weeks-and-weekly-hours)); changes no data | 0–1, 0 is off | 0.95 |

- Every option is required. The manifest of silver holds the values that were used, under `options`.
- An option may change values, never columns, types or codes, so later steps work for every research. They take spouses from
  `role`, never from relation codes.
- The sample and the weight are not chosen here but in the gold tables, `config/gold/<name>.yaml`, as for the CPS (D-101).

## Rows and status

A person has a row in a wave when the sequence number is above 0 (D-141). An interview number alone is not enough:
people who joined a family later carry the number of that family for earlier waves.

| `fu_status` | Sequence number, from 1969 | 1968: `ER30002`, when `ER30003` > 0 |
|---|---|---|
| `in_fu`: in the family unit | 1–20 | 1–19 |
| `institution` | 51–59 | 20–26 |
| `moved_out` since the previous interview | 71–80 | 227 |
| `died` since the previous interview | 81–89 | 228 |

The wave 1968 has no sequence number, so its status comes from the person number (p. 3–4, 10). Original members who
were left off the 1968 list by mistake have a 1968 weight but no row in 1968 (p. 11).

**Use only `in_fu` for family data and weighted statistics.** The others carry the interview number of a family in which
they no longer live, and their weights can be above 0.

## Reference person and spouse

`role` is `reference_person`, `spouse` or `other`, by the relation code of the wave (D-142). `relation_code` keeps the
code as delivered; its meaning changes between waves, so never filter all waves by one code: use `role` (D-147).

| Waves | Reference person | Spouse or partner |
|---|---|---|
| 1968 | 1 | 2 |
| 1969–1982 | 1 | 2; 9, husband of the head |
| 1983–2015 | 10 | 20 legal spouse; 22 partner; 88 partner in the first year; 90 legal spouse of the head |
| 2017–2023 | 10 | the same, and 92, partner who did not cooperate |

- **1968:** code 9 means "not available" and code 8 a spouse who moved out or died; neither is a spouse (p. 4–5).
- **Code 88**, a partner in the first year, is a spouse. With `first_year_partner: other` the role is `other` (D-164). Silver has the same rows.
- **Code 90** is the legal husband of the head to 2013 and a legal spouse who did not cooperate from 2015.
- **Outside the family unit `role` is null.** The relation of these persons can refer to the head of the previous wave,
  so a head who moved out keeps code 10 (p. 690).
- **Two reference persons** in one family stop the build. Two spouses do not: the codebook does not exclude code 88 or 90
  beside 20 or 22. The report counts such families, and families without a reference person.
- **Partners of the same sex** are in code 98 with other nonrelatives in 1983–2015 and cannot be told apart; they are
  `other`.

Only the codes 2 (to 1982), 20 and 22 are taken to own the spouse's data in the family file; the codes 9, 88, 90 and 92 are
not. `spouse_record` in `panel.yaml` lists them.

## Samples

`sample` comes from the 1968 interview number `ER30001` (p. 2). Every sample stays in silver (D-139).

| `sample` | `ER30001` | |
|---|---|---|
| `src` | 1–2930 | national sample of 1968 |
| `seo` | 5001–6872 | low-income sample of 1968; part of it was dropped in 1997 |
| `immigrant_1997` | 3001–3511 | immigrants added in 1997 and 1999 |
| `immigrant_2017` | 4001–4851 | added in 2017 and 2019 |
| `latino` | 7001–9308 | Latino sample of 1990 and 1992, interviewed to 1995 |

For analysis: `src` and `seo` up to 1996; `src`, `seo` and the immigrants from 1997. The published weights are made for
these samples. Work without weights must leave out `latino` itself.

## Weights

Two weights are kept as delivered (D-140). There is no `weight` column: each final table will choose one.

| Column | Waves | Above 0 for |
|---|---|---|
| `weight_long` | 1968–2023 | members of the sample: SRC and SEO to 1996, with the immigrants from 1997 |
| `weight_cross` | 1997–2023, null before | persons in responding families, also those who joined by marriage |

- They have different scales and must not be joined into one series without normalizing.
- A person who joined a family by marriage has `weight_long` 0, so statistics of spouses with this weight leave out part
  of them. Before 1997 there is no other weight.
- The immigrants of 2017 have `weight_long` 0 in 2017 and are not for longitudinal analysis in that wave (p. 1224).
- The year 1997 is a break: the weights change, part of the SEO sample leaves and the immigrants enter.

`stratum` and `cluster` are kept for standard errors; they are optional (D-145).

## Repair between waves

The step runs on all waves before silver is written (D-146). The rules of age, education and race are in
[psid-demographics.md](psid-demographics.md); age, race and education are built. The repaired waves are validated again, and a
failure is one line that starts with `repair`.

- The codes of each wave are cleaned first. Then all waves are taken together and a value is repaired from the same person's
  other waves, never from a mean of a sample.
- Each variable has a rule of its own; without one it is not repaired. No rows are added.
- The reported value stays beside the repaired one, and a `_prov_` column says `reported`, `filled` or `corrected`.
- Hours, earnings, employment and occupation are never filled from other waves.
- A family is followed through its persons, not by `family_id`.

## Checks

Silver is written only if every wave passes; otherwise the earlier version stays.

| Check | Fails when | What to do |
|---|---|---|
| `bronze_present`, `bronze_readable` | a bronze file is missing or damaged | run `parse_psid_bronze`, which rebuilds it |
| `bronze_columns` | a bronze file has no such variable | run `parse_psid_bronze`; if it stays, add the variable to `variables.yaml` |
| `column_type` | a column has another type than expected | undo a change of this variable in the settings, or open an issue |
| `column_names` | two names differ only in case | rename the one added under `person` |
| `status_code` | a sequence number, or a person number of 1968, is in no range of the table above | download `IND2023ER` again |
| `sample_range` | `ER30001` is in no sample | the same |
| `one_reference_person` | a family has two reference persons | the same |
| `person_key` | a person is repeated in a wave | the same |
| `family_key` | the family number is null or repeated | download the family file of the wave again |
| `family_match` | a person in the family unit has no family record | download the family file and `IND2023ER` again: their releases differ |
| `schema` | a key or weight column is missing; a weight, or the relation of a person in the family unit, is missing; a weight is below 0; a repaired value is not valid | for a weight or the relation, download `IND2023ER` again; if the line comes back, or for another column, open an issue |
| `written_file` | a file read back from the disk differs from what was written; the files can then be mixed, and no manifest is left | check the disk and the container, run again, and do not use silver before |
| `unknown_checkpoint`, a warning | the question "new reference person" or "new spouse" has an empty code or one other than 1, 5 or, for a spouse, 0 | nothing; the education of these persons follows the rule for such codes ([Education](psid-demographics.md#education)) |
| `unknown_labor_code`, a warning | a code of employment status, self-employment, the current main job or the accuracy of annual hours is empty or not in the codebook | nothing; the value made from it is missing, and annual hours stay with the status `unknown` or `assigned` ([PSID: labour supply](psid-labour-supply.md)) |
| `hours_identity`, a warning | for too few reference persons or spouses of a wave the PSID total agrees with weeks × weekly hours plus overtime and extra jobs; the line names the variable of the total | compare the variables of the wave under `labor` in `panel.yaml` with the codebook; if they are right, open an issue |
| `hours_without_spouse`, a warning | a family has annual hours of the spouse, but no person in it is a spouse with a record of their own; the line names the variable | nothing in 1994, 1995, 1996 and 1999, where it is expected (D-175); in another wave compare the variable and the spouse codes under `roles` in `panel.yaml` with the codebook; if they are right, open an issue |
| `report_written`, a warning | a report could not be written in full, so its files can be from different runs; silver is complete | use the data; close the report files and run again; if the line comes back, open an issue |

After a new download, `parse_psid_bronze` runs before this job. Under the first line of each check the job prints what happened and
what to do (D-161), from `src/parsers/psid/messages.py`; a test fails if a check has no such text. An error of the disk and any other
unexpected error (D-138) have one too. If the user cannot fix a problem, the text asks for an issue with the output of the command and without data files.
The last lines say whether silver was written.

A mistake in a settings file is reported as `<folder>/<file> settings fail`, with the key and the rule under it, or the line number if the YAML is
broken (D-162). Names, waves and codes of the file may be printed; other typed text is not.

A check stops the job only if the data would be wrong and no rule covers the case (D-160). A line with `warning` does not stop it.

The report for the user has the persons and weights by wave, sample and status, the families by wave, the shares by sex, age
and education ([report](psid-demographics.md#report)), the statuses of the repaired values, and the persons with zero years of
education. It stays under `PSID_ROOT`;
the job prints only that it was written.
