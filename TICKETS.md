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

## Phase EP-96 — PSID demographics

Commit prefix: `EP-96`. Branch `EP-96-psid-demographics`. Decisions: D-148 (age), D-149 (education), D-150 (repair of
education, only its variables here), D-151 (race), D-152 and D-153 (marital status and children); D-139 to D-147 for the panel;
D-134, D-135 and D-138 for the data. The user makes every commit. Tests are written by the agents (`TESTS=agent`).

Every ticket: no PSID data is opened; committed tests use synthetic records, and a test that reads `docs/psid/setup/`
skips when the folder is absent. No check or error prints a value or a count. Values are those reported in the wave; the
repair between waves is the next phase. A missing code becomes null, and `_prov_<name>_missing` is true where the source has
a variable but its code gives no value.

- [x] **96.0** *(S)* Recorded the decisions, the methodology, the phase split and the tickets.
      Files: DECISIONS.md, implementation-plan.md, TICKETS.md,
      docs/methodology/{psid-demographics,psid-panel,README,rule-index}.md
      Methodology: unchanged (the rules of D-148..D-152 are written, the code follows)

- [x] **96.1** *(M)* Bronze variables of this phase and the next; `age` and `sex`. About 240 lines, mostly YAML.
      Files: config/parsing/psid/variables.yaml, config/cleaning/psid/panel.yaml, src/config/psid_panel.py,
      src/cleaning/psid_demographics.py (new), src/cleaning/psid_panel.py, src/schemas/silver/psid_silver.py,
      src/pipelines/psid_panel_pipeline.py, tests/unit/psid/
      Rules:
      - Bronze gets the variables of 96.1-96.3 and, marked by a comment, those only the next phase reads: birth year
        1983-2023, the checkpoints "new head / new wife" and `V4755`, the school dates of 1985 and 2009, the 1995 module
        `ER33225`, `ER33227`, `ER33228`, and the education categories of 1969-1974. 231 family and 314 individual
        variables in all.
      - `by_wave: {individual: {name: {year: variable}}}` in `panel.yaml`. A wave without a variable gives null. An unknown
        year, a repeated variable or a reserved column name raises `ValueError`. `person` gets `sex: ER32000`.
      - `age` Int64: 1-125; 0 and 999 are null. `sex` Int8: 1, 2; anything else is null.
      Tests: edges 0, 1, 125, 126, 999; each malformed YAML fails; names and labels agree with the setup files.
      Methodology: updated: config/cleaning/psid/panel.yaml (D-148), config/parsing/psid/variables.yaml (D-148..D-152),
      src/schemas/silver/psid_silver.py
      User after it: `parse_psid_bronze` once, then `build_psid_panel`.
      **Done (2026-12-30):** as planned; the size check says OVER (479 of 400), nearly all of it YAML.
      `psid_panel_pipeline.py` needed no change. Assumptions: a configured variable that bronze lacks fails the wave
      (`bronze_columns`), as for every other source; an empty source value counts as missing; the `_prov_` columns are not
      declared in the schema, as in the CPS silver; a `by_wave` variable may not repeat another individual or person
      variable. No variable is listed as a decimal: the widths of the setup files show none. Hand mutations, each failed a
      test: 126 accepted as an age, 9 accepted as a sex, the age flag inverted, the ages of 2013 and 2015 swapped, the
      checks of repeated variables and of unknown years switched off.

- [x] **96.2** *(S)* Years and groups of education. About 80 lines.
      Files: config/cleaning/psid/panel.yaml, src/cleaning/psid_demographics.py, src/schemas/silver/psid_silver.py,
      src/pipelines/psid_panel_pipeline.py, tests/unit/psid/
      Rules:
      - `educ_code` keeps the source code of 1968, 1972, 1975 and every wave from 1976. `educ_years` Float64: 1-17; 0 and
        96-99 are null (D-149).
      - `educ_group` Int8 from the years alone, by a function the next phase can reuse: below 12 is 1, 12 is 2, 13-15 is 3,
        16 and more is 4. `educ_scheme` is `psid_years_educ4`.
      Tests: codes 0, 1, 11, 12, 13, 15, 16, 17, 96, 98, 99; a wave without the variable is null and not flagged.
      Methodology: updated: config/cleaning/psid/panel.yaml, src/schemas/silver/psid_silver.py (D-149)
      **Done (2026-12-30):** as planned, 97 lines. `psid_panel_pipeline.py` needed no change; `src/config/psid_panel.py` and
      `src/cleaning/psid_panel.py` did, for the new columns. Assumptions: `educ_scheme` is in every row, also without an
      education, as in the CPS silver; only `educ_years` has a flag; the schema allows 0 years, which the repair will give;
      `group_of_years` accepts fractions. Hand mutations, each failed a test: 0 and 96 accepted as years, the limit 12 moved
      to 13 and 16 to 17, the flag inverted, the flag set in a wave without the variable, the variables of 1983 and 1984
      swapped.

- [x] **96.3** *(M)* Race and marital status from the family files. About 170 lines.
      Files: as 96.2, and src/config/psid_panel.py
      Rules:
      - `by_wave.reference_person` and `by_wave.spouse` name family variables; they join on `family_id` for persons in the
        family unit in that role.
      - `spouse_record`: the relation codes that own the spouse's data, `[2]` to 1982 and `[20, 22]` from 1983. Codes 9, 88,
        90 and 92 own none.
      - `race3` Int8, first mention: 1 white, 2 black, 3-7 other, else null; the spouse from 1985 (D-151).
      - `marital_status` Int8, 1-5; code 8 of 1968 (spouse absent) is 5; 9 is null. Every spouse in the family unit is 1
        (D-152).
      Tests: each code; spouse before and after 1985; codes 9, 88, 90 and 92; another family member is null; the join keeps
      the rows.
      Methodology: updated: config/cleaning/psid/panel.yaml, src/schemas/silver/psid_silver.py (D-151, D-152)
      **Done (2026-12-30):** as planned, 298 lines, about half of them YAML. `psid_panel_pipeline.py` needed no change.
      Assumptions: `spouse_record` is a key of each band in `roles` and may hold only codes of its `spouse`; code 8 of the
      marital status is null after 1968; a flag is true only for a person with a record of their own, so never for a spouse
      with code 9, 88, 90 or 92, and never for the marital status of a spouse; a family variable that bronze lacks fails the
      wave (`bronze_columns`). Hand mutations, each failed a test: 8 accepted as a race, 7 left out of other, 8 of 1968 left
      null, 8 made 5 in all waves, the status of the spouse not set, every spouse code given a record, persons outside the
      family unit given values, the races of head and spouse swapped, the race flag inverted, the checks of `spouse_record`
      and of repeated family variables switched off.

- [x] **96.4** *(M)* Children in the family and the report of shares. About 150 lines.
      Files: src/cleaning/psid_demographics.py, src/cleaning/psid_reports.py (new), src/schemas/silver/psid_silver.py,
      src/pipelines/psid_panel_pipeline.py, src/jobs/build_psid_panel.py, tests/unit/psid/
      Rules:
      - `children_in_family`: persons in the family unit under 18 who are neither reference person nor spouse. Null outside
        a family unit; an unknown age is not counted (D-152).
      - `reports/psid/demographics.csv`: `survey_year`, `variable`, `value`, `persons`, `share`, `share_long`,
        `share_cross` for `sex`, `age_band` (0-15, 16-24, 25-34, 35-44, 45-54, 55-64, 65+) and `educ_group` at ages 25-64, on
        the analysis sample of D-139. Missing values have their own line. Nothing is printed.
      - Notebook of the phase (local, not committed): pass/fail checks of 96.1-96.4 and, for the user only, falls and jumps
        of `educ_years` between a person's waves: a rise of more than one year for each calendar year.
      Tests: a family with children of a non-head; ages 17 and 18; shares by hand with both weights, a null weight included.
      Methodology: updated: src/schemas/silver/psid_silver.py (D-152)
      **Done (2026-12-30):** as planned, 79 lines. `src/config/psid_panel.py` and `src/cleaning/psid_panel.py` changed for the
      new column; `build_psid_panel.py` needed no change. Assumptions: the report covers persons in the family unit only; the
      missing line is part of the denominator, so the shares of a variable add up to 1; a value nobody has gets no line; a
      weighted share is empty if the wave has no such weight; a single null weight counts as 0. Hand mutations, each failed a
      test: 18 counted as a child, reference person and spouse counted, persons outside the family unit counted, null for 0,
      the Latino sample let in, the immigrants let in before 1997, persons outside the family unit in the report, an age band
      and the age limit of education moved, missing left out of the denominator, the two weights swapped.

- [x] **96.R** *(S)* Review fixes of phase EP-96.
      Files: config/cleaning/psid/panel.yaml, src/config/psid_panel.py, src/cleaning/{psid_demographics,psid_panel}.py,
      tests/unit/psid/{test_demographics,test_panel,test_panel_config}.py, documents
      Rules:
      - A first-year cohabitor (code 88) has no `marital_status` and no flag; `spouse_first_year` in `roles` lists the code
        (D-153).
      - Each broken configuration in `test_panel_config.py` must fail with the message of its own rule. Four old cases had
        failed because of the newer `spouse_record`.
      - `sex` is always a column of silver, also if `person` does not name it.
      Methodology: updated: config/cleaning/psid/panel.yaml (D-153)
      **Done (2026-12-30):** as planned, 35 lines. The second review of the fixes had no findings. Hand mutations, each
      failed a test: 88 given 1 again, the check of `spouse_first_year` removed, a reversed band allowed, a code twice in a
      role, a code in both roles, `sex` left out of the output.
