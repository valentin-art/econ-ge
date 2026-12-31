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

## Phase EP-97 — PSID repair between waves

Commit prefix: `EP-97`. Branch `EP-97-psid-repair`. Decisions: D-146 (the repair step), D-148 and D-154 (age), D-151 and D-155
(race); D-139 to D-145 and D-152 for the panel; D-134, D-135 and D-138 for the data. The user makes every commit. Tests are written by the
agents (`TESTS=agent`).

Every ticket: no PSID data is opened; tests use synthetic records only. No check or error prints a value or a count. Bronze is not
rebuilt; after each ticket the user runs `build_psid_panel`. Every row of silver is repaired, also outside the family unit.

- [x] **97.0** *(S)* Recorded the decisions, the phase split and the tickets.
      Files: DECISIONS.md, implementation-plan.md, TICKETS.md, docs/methodology/{psid-demographics,rule-index}.md
      Methodology: unchanged (the rules of D-154 and D-155 are written, the code follows)

- [x] **97.1** *(M)* Age from one birth year, in a repair step over all waves. About 210 lines, 45 of them YAML.
      Files: config/cleaning/psid/panel.yaml, src/config/psid_panel.py, src/cleaning/psid_repair.py (new),
      src/cleaning/psid_panel.py, src/cleaning/psid_demographics.py, src/schemas/silver/psid_silver.py,
      src/pipelines/psid_panel_pipeline.py, tests/unit/psid/
      Rules:
      - After the wave loop the waves are joined, repaired by `repair_panel(panel, config)`, split by `survey_year`, validated
        again and written. No row is added (D-146). A failure is one line for `repair`, and nothing is written.
      - `by_wave.individual.birth_year` (28 waves, 1983–2023) gives `birth_year_reported`; a report whose age is outside 0–125 is
        null. `birth_year` is the most frequent report, a tie to the latest; without one, the median of `survey_year` −
        `age_reported`, rounded down (D-148, D-154).
      - `age` = `survey_year` − `birth_year`, null outside 0–125 (D-154). `_prov_age`: `filled` without a reported age, `corrected`
        from a difference of two years, else `reported`; null without an age (D-148).
      - `children_in_family` uses the repaired age and is counted per `survey_year` and `family_id` (D-152, D-154).
      Tests:
      - Reports 1950, 1950, 1951 → 1950; 1950, 1950, 1951, 1951 → 1951 (tie, latest).
      - No report, ages 30, 31, 33 in 1970–1972: 1940, 1940, 1939 → 1940 → ages 30, 31, 32, the last still `reported`.
      - Years 1940 and 1939 → 1939. Reported 35, repaired 33 → `corrected`. Age code 999 → `filled`.
      - Birth year 9999 or 0 ignored. Birth year 1985, row 1970 → null. Born in the survey year → 0, passes the schema.
      - The same `family_id` in two waves: children not mixed; repaired 17 counted, 18 not. An error in the repair keeps the old
        silver.
      Mutations: tie to the earliest; median rounded up; limit 2 → 1; children by the reported age; children without `survey_year`.
      Methodology: updated: config/cleaning/psid/panel.yaml, config/parsing/psid/variables.yaml (a comment),
      src/schemas/silver/psid_silver.py (D-146, D-148, D-152, D-154)
      **Done (2026-12-31):** as above, 171 lines in `src/` and `config/`. `repair:` in `panel.yaml` holds `max_age` and
      `corrected_from`. A tie goes to the latest report by wave, not to the larger birth year. `age_reported` keeps the limits
      1–125; `age` starts at 0. `_prov_age` cannot be a schema field (the name starts with an underscore), so tests pin its
      values. A schema failure after the repair reads `repair schema <column> fail`; success prints no line. All five hand
      mutations fail a test; the one on the reported age of children survived at first, and its test was rewritten.
      On a million synthetic rows the step takes about a second and the process about 1.1 GB.

- [x] **97.2** *(S)* One race a person. About 80 lines.
      Files: config/cleaning/psid/panel.yaml, src/config/psid_panel.py, src/cleaning/{psid_repair,psid_demographics,psid_panel}.py,
      src/schemas/silver/psid_silver.py, tests/unit/psid/
      Rules:
      - `race3_reported` is the value of the wave. `race3` is the person's most frequent own record, a tie to the latest, in all
        their rows; no own record gives null (D-151).
      - Only the best level present counts: (1) not a copy, not Latino; (2) not a copy, Latino; (3) copies of 1973–1984, not Latino;
        (4) copies, Latino (D-151, D-155).
      - Config: the copy years 1973–1984, and the Latino codes: 3 in 1968–1984, 5 in 1990–2003 (reference person; the spouse is
        asked from 1985).
      - `_prov_race3`: `reported`, `filled` (no own value in the wave) or `corrected`; null without a race.
      Tests: Latino 1997–2003 (4) and white 2005, 2007 (2) → 1. Only Latino → 3. Code 5 in 2005 (Pacific Islander) is not Latino. White
      1970, 1971 and black 1975–1979 → 1. Only copies, black → 2. Black 1990, white 1991 → 1. A child's row → `filled`. No record → null.
      Mutations: copies counted; Latino counted; tie to the earliest; race taken from the head.
      Methodology: updated: config/cleaning/psid/panel.yaml, src/schemas/silver/psid_silver.py (D-151, D-155)
      **Done (2026-12-31):** as above, 113 lines in `src/` and `config/`. `build_wave` marks a Latino answer in the helper column
      `_latino_answer`, and the repair drops it, so it is not in silver. `repair:` in `panel.yaml` holds `race_copy_years` and
      `latino_race`; overlapping waves are refused. Rows outside the family unit get the race of the person too. Six hand
      mutations each fail a test: the four above, copies ranked before Latino answers, and code 5 taken as Latino from 2005.

- [x] **97.3** *(S)* Report of repaired values. About 45 lines.
      Files: src/cleaning/psid_reports.py, src/pipelines/psid_panel_pipeline.py, tests/unit/psid/
      Rules:
      - `reports/psid/repairs.csv`: `survey_year`, `variable`, `status` (`reported`, `filled`, `corrected`, `missing`), `persons`,
        `share`, for `age` and `race3`, on the population of `demographics.csv` (D-139, D-146).
      - `demographics.csv` uses the repaired age.
      Tests: four persons, one of each status → shares 0.25 each; the Latino sample and persons outside the family unit left out.
      Mutations: missing left out of the denominator; persons outside the family unit let in.
      Methodology: unchanged
      Not in git: `notebooks/psid/ep97_repair.ipynb`, with the count of impossible ages the user asked for.
      **Done (2026-12-31):** as above, 44 lines in `src/`. The population of `demographics.csv` is now the shared helper `_analysed`.
      A status that nobody has in a wave has no line; `missing` comes last. No test shows that `demographics.csv` uses the
      repaired age: it reads only `age`, which is the repaired one. Four hand mutations each fail a test: the two above, the
      Latino sample let in, and the two variables swapped.

- [x] **97.R** *(S)* Review fixes of phase EP-97.
      Files: src/cleaning/{psid_repair,psid_demographics}.py, src/pipelines/psid_panel_pipeline.py, tests/unit/psid/test_repair.py,
      ARCHITECTURE.md, docs/methodology/psid-{demographics,panel,sources}.md
      Methodology: unchanged; the order of copies with and without a Latino answer (97.2) is now also in the methodology.
      **Done (2026-12-31):** tests pin the last copy year (1984) and the repair of a row outside the family unit. Updated test:
      `test_one_race_of_a_person`, the case 1984, 1985 replaced by 1972, 1984. A needless cast of `age` is gone, and stale text
      in two docstrings and four documents is corrected. Five hand mutations each fail a test: the last copy year 1983 and 1985,
      the first 1974, and age or race repaired only inside the family unit.
