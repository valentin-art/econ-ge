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

## Phase EP-95 — PSID panel

Commit prefix: `EP-95`. Branch `EP-95-psid-panel`. Decisions: D-139 (samples), D-140 (weights), D-141 (rows and
status), D-142 (reference person and spouse), D-143 (pipeline and key), D-144 (deny rule), D-145 (required
columns), D-146 (repair between waves, recorded only), D-147 (`relation_code`); D-134, D-135 and D-138 for the data. The user makes every commit. Tests are written by the agents (`TESTS=agent`).

Every ticket: no PSID data is opened; committed tests use synthetic records, and a test that reads `docs/psid/setup/`
skips when the folder is absent. No check or error prints a value or a count.

- [x] **95.0** *(S)* Recorded the decisions, the methodology and the tickets; denied every PSID job to agents.
      Files: DECISIONS.md, ARCHITECTURE.md, implementation-plan.md, TICKETS.md, .claude/settings.json,
      docs/methodology/{psid-panel,README,rule-index}.md
      Methodology: unchanged (the rules of D-139..D-143 are written, the code follows)

- [x] **95.1** *(S)* Table of PSID variable names, samples and roles by wave. About 100 src lines.
      Files: config/cleaning/psid/panel.yaml, src/config/psid_panel.py, src/config/psid_parsing.py
      (`_UniqueKeyLoader` becomes `UniqueKeyLoader`), tests/unit/psid/test_panel_config.py
      Rules:
      - `waves`: one block per name, keyed by survey year: `family_file`, `family_number`, `family_id`,
        `sequence_number`, `relation_code`, `weight_long`, `weight_cross` (D-21). 43 waves: 1968-1997 yearly,
        1999-2023 every second year. 1968 uses `V3` and `ER30001`. `sequence_number` starts in 1969,
        `weight_cross` in 1997; any other gap is an error. `person`: `ER30001`, `ER30002`, `ER32006`,
        `stratum: ER31996`, `cluster: ER31997`.
      - `samples`, ranges of ER30001: `src` 1-2930, `immigrant_1997` 3001-3511, `immigrant_2017` 4001-4851,
        `seo` 5001-6872, `latino` 7001-9308 (D-139).
      - `roles`, codes by first and last wave (D-142): 1968: reference person 1, spouse 2; 1969-1982: 1; 2, 9;
        1983-2015: 10; 20, 22, 88, 90; 2017-2023: 10; 20, 22, 88, 90, 92.
      - An unknown key, a duplicate, overlapping ranges or a wave without a role band raises `ValueError`.
      Tests: 43 waves and only the two allowed gaps; every name is in config/parsing/psid/variables.yaml; with
      the local setup files, each label has the right wave and concept (skipped without them); each malformed
      YAML fails.
      Methodology: updated: config/cleaning/psid/panel.yaml (D-139, D-140, D-142)
      Done when: the table loads and agrees with the bronze list and the setup labels.
      **Done (2026-12-29):** as planned; 117 src lines and a table of 307 lines, one per wave and name, so the size
      check says OVER (430 of 400). Every name agrees with the label of its wave in the setup files. Assumptions: all
      five samples are required and no other is accepted; a variable listed twice and an empty or reversed range are
      errors; the test, not the loader, compares the names with the bronze list. Hand mutations, each failed a test:
      two waves of `relation_code` swapped, the combined weight of 1995 in `weight_long`, the checks of role bands, of
      sample overlap and of missing waves switched off.

- [x] **95.2** *(M)* One row per person and wave from bronze frames. About 160 src lines.
      Files: src/cleaning/psid_panel.py, src/schemas/silver/psid_silver.py, src/config/psid_panel.py,
      tests/unit/psid/{test_panel,test_panel_config}.py
      Rules:
      - Rows and `fu_status` (D-141). From 1969 a sequence number above 0 gives a row: 1-20 `in_fu`, 51-59
        `institution`, 71-80 `moved_out`, 81-89 `died`. In 1968 ER30003 > 0 gives a row: ER30002 1-19 `in_fu`,
        20-26 `institution`, 227 `moved_out`, 228 `died`. Any other or null code fails `status_code`. An
        interview number above 0 alone gives no row.
      - Family: join on the interview number of the wave. A null or duplicate family number fails `family_key`;
        an `in_fu` person without a family record fails `family_match`; for other statuses it is not an error.
      - `role` (D-142): `reference_person`, `spouse` or `other` by the codes of panel.yaml, only for `in_fu`;
        null for the other statuses. Two reference persons in one family fail `one_reference_person`. No
        reference person, or two spouses, is not an error.
      - Columns: `survey_year`, `income_year` (survey_year - 1), `person_id` (ER30001 * 1000 + ER30002),
        `family_id`, `fu_status`, `sequence_number` (null in 1968), `relation_code`, `role`, `sample`,
        `weight_long`, `weight_cross` (null before 1997), `stratum`, `cluster`, `ER30001`, `ER30002`,
        `ER32006`. Weights as delivered; no `weight` and no `_prov_` column. A number outside the ranges fails
        `sample_range`, a repeated `survey_year`, `person_id` fails `person_key`, any other breach `schema`.
        Failures are `PsidCheckError` with wave, check and variable, never a value.
      - Only `survey_year`, `person_id`, `weight_long` and `weight_cross` are required; other known columns are
        checked if present, unknown ones pass, names equal but for case fail `schema`. `person` of panel.yaml
        requires only ER30001 and ER30002 and refuses the names of the panel's own columns (D-145).
      Tests (synthetic frames): interview number above 0 with sequence number 0 gives no row; each status at both
      ends of its range, and 21, 50, 60, 70, 90 fail; 1968: ER30002 19, 20, 26, 227, 228, and ER30003 = 0 gives
      no row; the old head (code 10, sequence 71) has a null role and the new head is the one reference person; an
      institutionalised person with code 10 or 20 has a null role; 1968 codes 8 and 9 are never a spouse; 9 is a
      spouse in 1969 and 1982; the codes change at 1983; 88, 90 and 92 are spouses in 2017; 98 is `other`; 20 with
      88 in one family passes; two reference persons fail; both ends of each sample range and a number in a gap;
      no message holds a value.
      Methodology: updated: src/schemas/silver/psid_silver.py (D-139 to D-143, D-145)
      Done when: synthetic waves 1968, 1969, 1982, 1983, 1997, 2015 and 2017 give the expected rows.
      **Done (2026-12-29):** `build_wave(year, individual, family, config)`; about 255 src lines. A wave stops at its
      first failed check. Assumptions: the cross-section weights are whole numbers in bronze and become Float64 here; a
      null `relation_code` of an `in_fu` person, a null weight and a negative weight fail `schema`; the relation of
      the others, `family_id`, `stratum`, `cluster` and `ER32006` may be null; a null sequence number, or a null
      ER30003 in 1968, fails `status_code`; `build_wave` raises `bronze_columns` itself; the status ranges are
      constants in the code. Hand mutations, each failed a test: `in_fu` to 21, ER30003 >= 0 in 1968, a role outside
      the family unit, code 9 as a spouse in 1968, either end of a range left out, `family_match` and
      `one_reference_person` off, `weight_cross` 0 before 1997.
      After the user's review the schema and `person` were opened (D-145). Assumptions: a `person` name the schema
      does not know keeps its bronze type; the output has the panel's columns, then `person` in the order of
      panel.yaml. Hand mutations, each failed a test: the weights not required, the case check off, a cross-column
      check without its columns, the reserved names off, unknown columns dropped by `build_wave`.

- [x] **95.3** *(M)* Job from bronze to `PSID_ROOT/silver/psid/`. About 160 src lines.
      Files: src/pipelines/psid_panel_pipeline.py, src/jobs/build_psid_panel.py, src/config/settings.py
      (`PsidPaths.silver`, `PsidPaths.reports`), src/pipelines/psid_bronze_pipeline.py (`_write_checked` and
      `_sha256` become `write_checked` and `sha256_file`), tests/unit/psid/test_panel_job.py, the `PsidPaths`
      tests in tests/unit/config/
      Rules:
      - Every wave is built and checked before anything is written; a failed wave does not stop the others from
        being checked. If any fails, nothing is written and the exit code is 1.
      - Writes `{survey_year}.parquet` and, last, `_MANIFEST.yaml` with the sha256 of the bronze files, of
        panel.yaml and of each output.
      - Without the bronze folder the job stops before it creates anything (D-136). A missing bronze file fails
        `bronze_present`, a missing column `bronze_columns`. Nothing is written under `DATA_ROOT`.
      - Stdout: `<wave> pass`, `<wave> <check> <variable> fail`, or the class and code line of an unexpected error
        (D-134, D-138). No counts, no `structlog`.
      Tests: end to end on synthetic bronze of all 43 waves; two bad waves are both named and the old silver stays;
      no bronze folder creates nothing; a planted value never reaches stdout, also on an unexpected error; two runs
      give equal files; the bronze tests pass and `PARSER_VERSION` is unchanged.
      Methodology: unchanged
      Done when: the job passes on synthetic bronze; the user confirms that every real wave passes.
      **Done (2026-12-29):** as planned; 175 changed src lines. The user confirmed that every real wave passes.
      Assumptions: a missing individual file gives one line, `IND2023ER bronze_present fail`, and no wave is checked;
      `pass` means that the wave was checked, and a write that fails adds a line and exit code 1; the old manifest is
      removed before the first file is replaced, so an interrupted write can leave mixed files but no manifest; the
      manifest holds hashes only. Hand mutations, each failed a test: silver written although a wave failed, a stop at
      the first failed wave, the old manifest kept, no check of the bronze folder, exit code 0 on a failure, the
      message of an unexpected error printed.

- [x] **95.4** *(S)* Report of persons and weights per wave and sample. About 60 src lines.
      Files: src/cleaning/psid_panel.py, src/pipelines/psid_panel_pipeline.py, src/jobs/build_psid_panel.py,
      tests/unit/psid/test_panel_report.py
      Rules:
      - `PSID_ROOT/reports/psid/panel.csv`, one row per `survey_year`, `sample`, `fu_status`: `persons`,
        `reference_persons`, `spouses`, and for each weight the persons with a positive value and the sum.
      - `PSID_ROOT/reports/psid/panel_families.csv`, one row per wave: `families`, `families_without_persons` (no
        `in_fu` person), `families_without_reference_person`, `families_with_two_spouses` (two or more),
        `persons_without_family_record` (statuses other than `in_fu`).
      - Written after silver, on every successful run. The job prints only `report written`.
      Tests: exact counts and sums on a synthetic panel with all four statuses; a family with codes 20 and 88
      counts once; `weight_cross` is empty before 1997, not 0; stdout holds no count.
      Methodology: unchanged
      Done when: both files are written under a temporary `PSID_ROOT`; the user reads the real ones.
      **Done (2026-12-30):** `count_persons` and `count_families` in `src/cleaning/psid_panel.py`; the pipeline keeps
      only the family counts of each wave, not the family files. Assumptions: `families_without_reference_person` counts
      only families with persons in the family unit, so it does not overlap `families_without_persons`; a person without
      a family number counts in `persons_without_family_record`; groups without persons have no row; a weight that is null
      for the whole group stays empty. A failed report gives a line with the subject `report` and exit code 1, and silver
      stays; each CSV is replaced on its own, so one of the two can then be old. Six hand mutations each failed a test:
      an empty weight written as 0, spouses counted instead of families, persons of the family unit counted as without a
      record, a report after a failed wave, a count on stdout, a failed report with exit code 0. The user confirmed that the
      report is written on the real files and agrees with silver and bronze.
- [x] **95.R** Review fixes of phase EP-95 (`reviews/EP-95-round-1.md`: grade A, no must-fix).
      **Done (2026-12-30):** 6 src lines. A test ties the types of the weights to the bronze list
      (`test_names_are_in_the_bronze_lists`); a test shows that an interrupt stops the job
      (`test_interrupt_stops_the_job`); `_select_people` fills absent columns in one step, with the same result. D-147
      records the name `relation_code`. The documents name the new modules and the `written_file` check. Hand mutations,
      each failed a test: a longitudinal weight taken off the `decimals` list, an interrupt turned into a failure line.
