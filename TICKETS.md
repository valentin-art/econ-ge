# TICKETS.md

Tickets of the open phases of `implementation-plan.md`. A closed phase moves to
`docs/tickets/EP-n.md`. Mark the checkboxes as work lands; the file is committed with the
phase (D-12).

Ticket format:

```markdown
- [ ] **n.M** *(S | M | L)* Title.
      Files: ...
      Rules:
      - ...
      Tests: ...
      Methodology: unchanged | updated: <config/... files, with the D-n that allows it>
```

After the work: **Done (YYYY-MM-DD):** what was done, assumptions, the hand mutations.

---

## Phase EP-98 — PSID repair of education

Commit prefix: `EP-98`. Branch `EP-98-psid-education-repair`. Decisions: D-146 (the repair step), D-149 and D-158 (zero), D-150, D-156, D-157,
D-159 and D-160 (education); D-134, D-135 and D-138 for the data. The user makes every commit. Tests are written by the agents (`TESTS=agent`).

Every ticket: no PSID data is opened; tests use synthetic records only. No check or error prints a value or a count. The rules are in
`docs/methodology/psid-demographics.md`, section Education. Before the first run of 98.1 the user reruns `parse_psid_bronze`
for FAM1985 to FAM1990; after each of 98.1–98.3 the user runs `build_psid_panel`.

- [x] **98.0** *(S)* Recorded the decisions, the phase and its tickets.
      Files: DECISIONS.md, implementation-plan.md, TICKETS.md, docs/methodology/{psid-demographics,rule-index}.md
      Methodology: unchanged (the rules of D-156 to D-158 are written, the code follows)

- [x] **98.1** *(M)* Mark each person's own education answers. About 270 lines, 130 of them YAML.
      Files: config/parsing/psid/variables.yaml, config/cleaning/psid/panel.yaml, src/config/psid_panel.py,
      src/cleaning/{psid_demographics,psid_panel,psid_repair}.py, src/schemas/silver/psid_silver.py, tests/unit/psid/
      Rules:
      - Record value: the delivered code 1–17, else null. 1995, head or wife with ER33227 in 1–17: ER33227, or 12 if it is 1–11 and ER33228 = 1 (D-156).
      - 1985–1990, head or wife with GED status 2 and a code 0–11: 12, a safeguard (D-156, D-159). GED status, new in bronze: heads V11945, V13568, V14615, V16089, V17486, V18817; wives V12300, V13503, V14550, V16024,
        V17421, V18752 (1985–1990).
      - Answers by role and wave as in the table of the methodology. A wife of 1976 answers with V4755 in 1–17 or checkpoint 1.
        New silver column `educ_answer` (1–17). `educ_years` and `educ_group` do not change yet.
      - YAML block `education`: `checkpoint`, `asked_all`, `first_or_changed`, `ged` by role; `wife_interview`; `module`. For each
        role, every wave with an education variable is in exactly one of the first three, else a `ValueError`.
      - A head code other than 1 or 5, or a wife code other than 0, 1 or 5, also an empty one: an answer if first or changed, and a warning with
        the wave and the variable; the job goes on (D-160).
      Tests: head 12 in 1977 with checkpoint 1 and 12 in 1978 with 5 give 12, null; head 1968 and 1972: 12, 12 gives a null second,
      10, 12 gives 12; head 14 in 2011 (first), 14, 16 in 2013 and 2015 give 14, null, 16; wife of 1976 with V4755 = 12 or 0; GED in 1985: 10 and 0 to 12,
      13 stays, 99 null, status 3 stays; wife of 1990 with 9 to 12; 1995: copy 12 with module 14 gives 14, module 10 with a GED 12,
      module 95 with checkpoint 5 a copy; another member keeps ER33215; a son with 12 in three waves has three answers; a moved-out
      row is no answer unless it is the first; a wife's checkpoint 0 gives no warning; a head's code 3 or null: 12, 12, 14 gives 12, null, 14 and a warning without the code.
      Methodology: updated: config/cleaning/psid/panel.yaml, config/parsing/psid/variables.yaml, src/schemas/silver/psid_silver.py (D-156, D-159, D-160)
      **Done (2026-12-31):** `add_educ_record` gives the corrected value of each record and whether the wave asked for it;
      `mark_educ_answers` turns both into `educ_answer` over all waves. 325 changed lines of code and config. The phase notebook
      computes the answers a second time from bronze; its `changed` column shows whether the GED safeguard acted.
      In a second commit an unknown or empty checkpoint code no longer stops the wave (D-160): `unknown_checkpoints` names the
      variable and the job prints a warning. An interview of the wife in 1976 and a grade in the module of 1995 stay answers.
      Confirmed by the user: "differs from the previous record" compares the corrected values.
      Assumption: only the family records of persons in the role are looked at for the warning.
      Hand mutations, each caught: codes 1 and 5 swapped; a copy counted; the next record instead of the previous; no GED rule; a GED turning
      99 into 12; no 1995 module; rows outside the family unit counted; an unknown code
      taken as a copy, as asked, or over the interview and the module; no warning.

- [x] **98.2** *(M)* Repair the years of education from the answers. About 210 lines.
      Files: config/cleaning/psid/panel.yaml, config/parsing/psid/variables.yaml (comments), src/config/psid_panel.py,
      src/cleaning/{psid_demographics,psid_panel,psid_repair}.py, src/schemas/silver/psid_silver.py, tests/unit/psid/
      Rules:
      - Nearest series, `repair.educ_min_answers: 3`, only for persons whose answers fall somewhere. Smallest key, in this order:
        total distance; minus the sum over positions of how often the chosen value was given; the distances read from the last answer
        back; minus the values read from the last back (D-157).
      - The filling rule, `repair.educ_growth_age: 25`, with the repaired age (D-157).
      - `education.school_dates`: 1985 heads V11947, V11958, V11963, wives V12302, V12313, V12318 (years 1–85, plus 1900); 1995 ER33225, if the answer came
        from the module; 2009 heads ER46554, ER46565, ER46570, wives ER46460, ER46471, ER46476. Order: high school, last college year,
        highest degree. Any other code is no date.
      - The delivered years become `educ_years_reported`. Repaired: `educ_years`, `educ_group`, `_prov_educ_years`; new
        `educ_school_year`. Order of the repair: age, race, education, children.
      Tests (answers): 12, 12, 10, 12 gives 12s; 10, 12, 14, 16 stays; 12, 10, 12 gives 12s; 12, 10, 14 gives 10, 10, 14; 10, 14, 12, 16 gives 10, 12, 12, 16;
      12, 14, 12, 16 gives 12, 12, 12, 16; two answers that fall stay. With copies: both examples of the methodology; 12 in 1999 at 30, 16 in 2009, degree
      2004 gives 13, 15, 16, 16 in 2001–2007; 12 in 1972 at 19, 14 in 1975 gives 13, 14, at 25 or without an age 12, 12; special date codes;
      the ends at 24 and 25; persons apart; any row order.
      Methodology: updated: config/cleaning/psid/panel.yaml, config/parsing/psid/variables.yaml, src/schemas/silver/psid_silver.py (D-150, D-157)
      **Done (2026-12-31):** `repair_educ` finds the nearest series by dynamic programming over the last value and fills the other rows by one
      rule. 290 changed lines of code and config. A test compares the series with every possible one; the phase notebook computes the
      series, the dates and the filling a second time.
      Assumptions: the dates are codes 1–85 in 1985, 1950–1995 in 1995 and 1901–2009 in 2009; `educ_school_year` is kept on an answer that
      step 2 changed, but not used; a GED sets no floor on a repaired copy (confirmed by the user after
      the run).
      The last level of the key (the values) never decides: two series equally far at every position would leave a nearer one between them.
      Hand mutations, each caught: each other level of the key dropped or reversed; 2 or 4 answers instead of 3; copies in the
      series; a date a year off; age 24 or 26 instead of 25; the reported age; ends filled below 25; the date variables reversed; the date
      of a changed answer used; the date of 1995 without the module.

- [x] **98.3** *(S)* Set zero years and report the repair of education. About 80 lines.
      Files: src/cleaning/{psid_repair,psid_reports}.py, src/pipelines/psid_panel_pipeline.py, tests/unit/psid/
      Rules:
      - Zero years for a person with no `educ_answer` in any wave and the code 0 after 1968 as head or wife: rows where it was given
        at any age, the others from 25; status `filled`, group 1 (D-149, D-158).
      - `repairs.csv` gains `educ_years` at ages 25–64. New `education_zeros.csv`: `birth_decade` (`missing` if unknown), `sample`, `persons`.
      Tests: 1979 other member at 20 with 0, 1983 head at 24 with 0, 1985 head at 26 with 99, 1990 moved out at 31 give null, 0, 0, 0; 0 only in 1968 or only as
      another member gives null; 0 in 1976 and 8 in 1985 gives no zero; report rows counted by hand.
      Methodology: unchanged (D-149, D-158)
      **Done (2026-12-31):** `set_zero_years` runs after the repair of education; `count_education_zeros` writes the new report. 75 changed lines
      of code. The phase notebook checks the zeros a second time.
      Assumption: `education_zeros.csv` covers the persons of the other reports: in the family unit, in the sample for analysis.
      Hand mutations, each caught: 0 of 1968 or of another member counted; no check for answers; given zeros only from 25; other rows
      below 25; status `reported`; zeros counted per row; `repairs.csv` without the age limit.

- [x] **98.R** *(S)* Review fixes of phase EP-98.
      Files: src/cleaning/{psid_demographics,psid_repair}.py, config/parsing/psid/variables.yaml (comments),
      tests/unit/psid/test_educ_repair.py, docs/methodology/{psid-demographics,psid-sources,rule-index}.md
      Methodology: unchanged; the texts on GED, unknown checkpoint codes and the flag of education now say what the code does (D-159, D-160).
      **Done (2026-12-31):** round 1 (B+, 5 must-fix: 4 in documents, 1 in tests). New tests: growth by calendar years between biennial waves; a
      row outside the family unit between two answers. The code gives the same results.
      Not taken: dropping the condition that a school date is not later than the answer; it is the rule of the methodology and must not
      depend on the config.
      Deferred: an unknown checkpoint code in 1996 makes an old copy an answer beside the module of 1995; the job warns.
