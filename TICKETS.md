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

## Phase EP-99 — PSID job messages and user options

Commit prefix: `EP-99`. Branch `EP-99-psid-job-messages`. Decisions: D-161 (messages and warnings), D-162 (settings errors), D-163 (one folder per
research), D-164 (settings); D-134, D-135 and D-138 for the data. The user makes every commit. Tests are written by the agents (`TESTS=agent`).

Every ticket: no PSID data is opened; tests use synthetic records only. No check or error prints a value or a count. With the shipped
settings the values of silver do not change. Each ticket updates the methodology files it touches.

- [x] **99.0** *(S)* Recorded the decisions, the phase and its tickets.
  Files: DECISIONS.md, implementation-plan.md, TICKETS.md, BACKLOG.md

- [x] **99.1** *(M)* Every failed check says what happened and what to do.

  Files: `src/parsers/psid/messages.py` (new), `src/config/settings.py`, `src/pipelines/psid_bronze_pipeline.py`, `src/pipelines/psid_panel_pipeline.py`, `src/jobs/parse_psid_bronze.py`, `src/jobs/build_psid_panel.py`, `src/cleaning/psid_panel.py`, `src/schemas/silver/psid_silver.py`.

  Rules:
  1. **Texts.** `messages.py` has `Advice(happened, action)` and `ADVICE: dict[str, Advice]` with the table below, no placeholders. `advice_lines(check, explained: set[str])` returns the two lines the first time a check occurs in a run, then nothing. `failure_lines(subject, error, explained)` returns the first line and the advice:
     - `PsidCheckError`: its own check;
     - `OSError`: the `unexpected_…` line with the advice `disk_access`;
     - anything else: the advice `unexpected`.

     `unexpected_line` moves here, and `KeyboardInterrupt` and `SystemExit` are still raised. The advice follows the first line, indented by four spaces:
     ```
     1970 bronze_present FAM1970 fail
         What happened: The bronze file named in the line is missing.
         What to do: Run `uv run python -m src.jobs.parse_psid_bronze`; it builds only what is missing. Then run this job again.
     ```
     The checkpoint line becomes `1999 unknown_checkpoint ER15890 warning` plus its advice; exit code 0 as now.
  2. **New checks**, each raised `from None`:
     - `archive_readable`: `BadZipFile`, `zlib.error` or `EOFError` while the zip is read.
     - `bronze_readable`: a Polars error or panic while bronze is read.
     - `column_type`: `_check_input`, wrong type; was `schema`.
     - `column_names`: names that differ only in case; was `schema`.
     - `bronze_present` and `bronze_readable` name the file as variable, except where the subject is already the file.
  3. **Closing lines**, not indented:
     - bronze, a file failed: `some files failed; an earlier version of them, if any, may still be in bronze/`
     - panel, failed before writing: `silver not written; an earlier version, if any, is unchanged`
     - panel, failed while writing: `silver may be incomplete: use it only after a run that prints "silver written"`
     - panel, written: `silver written`, before the report line
  4. **`PsidRootError(problem, action)`**, both required; the message is the problem, then a line `What to do: …`. It never quotes the path. The `unknown --file` error gets a next step too.

  | Problem | What to do |
  |---|---|
  | PSID_ROOT is not set | Write the full path of your PSID folder as PSID_ROOT in the file .env; .env.example shows how. |
  | PSID_ROOT must be an absolute path | Write the full path, starting with /, in the file .env. |
  | PSID_ROOT must be outside the repository | Move the PSID folder out of the project and correct PSID_ROOT in the file .env. |
  | PSID_ROOT has no raw/ folder | Open the PSID container. If it is open, check PSID_ROOT, or make the folder raw/ and put the PSID archives there. |
  | PSID_ROOT has no bronze/ folder | Open the PSID container. If it is open, run `uv run python -m src.jobs.parse_psid_bronze` first. |
  | unknown --file: … | Use a name from config/parsing/psid/variables.yaml, such as FAM1968, FAM1994ER or IND2023ER. |

  **Texts of `ADVICE`.** `PARSE` is `uv run python -m src.jobs.parse_psid_bronze`. `ISSUE` is one constant: "Open an issue in the project repository with the output of this command. To copy it safely, run the command again with `2>/dev/null` at the end. Do not attach data files." The redirect matters: a Polars panic can write values to stderr.

  | Check | What happened | What to do |
  |---|---|---|
  | `archive_present` | The archive of this file is not in the folder raw/. | Download it from the PSID website and put it into raw/. The name must be the file name in small letters, such as fam1970.zip. |
  | `archive_readable` | The archive is damaged or is not a zip file. The download was probably cut off, or a login page was saved instead. | Log in to the PSID website, download the archive again and replace the file in raw/. |
  | `archive_members` | The archive does not hold exactly one data file (.txt) and one Stata setup file (.do) with its name. | Download the archive again and put it into raw/ as it is. Do not unpack it or pack it again. |
  | `setup_syntax` | The setup file in the archive cannot be read in full. | Download the archive again. If the line comes back, PSID has changed the format. `ISSUE` |
  | `setup_identity` | The archive belongs to another PSID file. | Put the right archive under this name into raw/. |
  | `setup_columns` | The setup file does not agree with itself about its variables or their labels. | as `setup_syntax` |
  | `setup_positions` | The columns in the setup file overlap or leave a gap. | as `setup_syntax` |
  | `listed_variables` | A variable listed in config/parsing/psid/variables.yaml is not in this PSID file. | If you added it, check its name and wave in the codebook. If not, download the archive again. |
  | `decimal_type` | The variable is listed under decimals, but PSID stores it as text. | Remove it from decimals in config/parsing/psid/variables.yaml. |
  | `record_length` | A line of the data file is longer or shorter than the setup file says. | Download the archive again: the file is damaged or mixes two releases. |
  | `row_count` | The data file has more or fewer lines than the setup file says. | as `record_length` |
  | `numeric` | A field of this variable is not a number of the expected kind. | If you added the variable and the codebook shows decimals, list it also under decimals in config/parsing/psid/variables.yaml. If not, download the archive again. |
  | `decimal_point` | The variable is listed under decimals, but no value has a decimal point. | If the codebook shows whole numbers, remove it from decimals in config/parsing/psid/variables.yaml. If it shows decimals, do not use the variable. `ISSUE` |
  | `written_file` | The file on the disk is not the same as what was written. | Check that the disk has free space and the container is still open. Then run this job again. |
  | `bronze_present` | The bronze file named in the line is missing. | Run `PARSE`; it builds only what is missing. Then run this job again. |
  | `bronze_readable` | The bronze file named in the line is damaged. | Run `PARSE`; it finds the damaged file and builds it again. Then run this job again. |
  | `bronze_columns` | The bronze file has no variable with this name. | Run `PARSE`, then this job again. If the line comes back, add the variable to config/parsing/psid/variables.yaml and repeat both. |
  | `column_type` | The variable has another type than this job expects. | If you changed this variable in panel.yaml or variables.yaml, undo the change. If not: `ISSUE` |
  | `column_names` | Two columns have names that differ only in capital letters. | Rename the one you added under person in panel.yaml. |
  | `schema` | A column of the result has a missing or impossible value. | If the line names weight_long, weight_cross or relation_code, download the archive of IND2023ER again, run `PARSE` and then this job. For any other column: `ISSUE` |
  | `status_code` | A person has a code that does not say whether they live in the family. | Download the archive of IND2023ER again, run `PARSE` and then this job. If the line comes back: `ISSUE` |
  | `sample_range` | A person belongs to no PSID sample this project knows. | as `status_code` |
  | `family_key` | A family number is empty or occurs twice in the family file of this wave. | Download the archive of this wave again, run `PARSE` and then this job. If the line comes back: `ISSUE` |
  | `family_match` | A person lives in a family that is not in the family file of this wave. The two files are probably of different releases. | Download the archives of this wave and of IND2023ER again, run `PARSE` and then this job. If the line comes back: `ISSUE` |
  | `one_reference_person` | A family has two reference persons. | as `status_code` |
  | `person_key` | A person occurs twice in one wave. | as `status_code` |
  | `unknown_checkpoint` | The question "new in this role?" has a code that is not in the codebook. The education of these persons counts as an answer only if it is their first or has changed. | Nothing. You can look up the variable in the codebook. |
  | `disk_access` | The computer could not read or write a file. | Check that the disk has free space, the container is open and not read-only, and no other program has the file open. Then run this job again. |
  | `unexpected` | The program failed in a way it does not know. | `ISSUE` |

  Tests:
  - With `ast` over `src/`: every second argument of `PsidCheckError(...)` and first argument of `advice_lines(...)` outside `messages.py` is a literal. The set equals the keys of `ADVICE` without `disk_access` and `unexpected`, in both directions.
  - Every text is non-empty and has no `{`.
  - Two waves without bronze: two `fail` lines, one explanation.
  - `OSError` gives `disk_access`, `ValueError` gives `unexpected`; the marker text never appears.
  - A text file named `.zip` gives `archive_readable`; a text file named `.parquet` gives `bronze_readable`.
  - Wrong type and case clash give the new names; a negative weight stays `schema`.
  - Each closing line, the five `PsidRootError` texts and `--file FAM1900`.

  Methodology: updated: `src/schemas/silver/psid_silver.py` (check name only; D-160)

  **Done (2026-12-31):** as written; the tables of checks in `psid-panel.md` and `psid-sources.md` have the column "what to do". The closing line of bronze
  was reworded: if the list of finished files cannot be saved, the file is already replaced. Assumptions: an encrypted archive, or one with an
  unknown compression, still gives `unexpected`; a mistake in `panel.yaml` also ends with "silver not written". 16 files instead of 15, 8 of them tests. Hand
  mutations, each failed a test: advice repeated for the same check; `column_type` back to `schema`; `zlib.error` and `EOFError` not caught;
  a Polars panic not caught; a failed write reported as "not written".

- [x] **99.2** *(S)* Mistakes in the settings are named, and two problems become warnings.

  Files: `messages.py`, `psid_bronze_pipeline.py`, `psid_panel_pipeline.py`, `parse_psid_bronze.py`.

  Rules:
  1. **Settings errors.** `settings_lines(path, error, explained)` prints `<folder>/<file> settings fail`, one indented line per problem, then the advice:
     - pydantic: `<key path>: <rule>` from `errors(include_input=False)`, without the prefix `Value error, `;
     - other `ValueError` of the loader (duplicate keys): its text (D-162);
     - `UnicodeDecodeError`: `the file is not UTF-8 text`;
     - YAML syntax: `line N: not valid YAML`, or without a line if none is known; never the YAML error text;
     - `FileNotFoundError`: `the file is missing`.

     Only the call that loads settings is wrapped. The loaders raise what they raise today, so the message tests in `test_panel_config.py` stay. In the panel job the closing line "silver not written…" follows.
  2. **`bronze_manifest`.** If the manifest is not valid YAML or UTF-8, not a mapping, or has an entry that is not a mapping, print `_MANIFEST.yaml bronze_manifest warning` and start from an empty one. Every requested file is rebuilt; exit 0 if they pass. A missing manifest stays silent.
  3. **`report_written`.** A failed report prints the `unexpected_…` line ending in `warning` instead of `fail`, with this advice, after `silver written`; exit 0.

  | Key | What happened | What to do |
  |---|---|---|
  | `settings` | A settings file has a mistake, shown above. | Correct it and run this job again. pipeline.yaml is in config/cleaning/; panel.yaml and variables.yaml are in config/parsing/psid/. |
  | `bronze_manifest` | The list of finished bronze files was damaged, so the files are built again. | Nothing, if you ran the job without --file. If you used --file, run it once without it. |
  | `report_written` | The data are complete, but the report was not written. | You can use the data. Close the report files if they are open in another program, and run this job again. |

  Tests:
  - `variables.yaml` and `panel.yaml`: unknown key, wrong type, duplicate key, broken YAML on a known line, missing file. The typed marker never appears.
  - The two current tests that a damaged manifest stops the job now expect the warning, `FAM1968 pass` and a valid manifest.
  - A damaged manifest with `--file FAM1969`: only its entry; the next full run prints `FAM1968 pass`, `FAM1969 unchanged`.
  - A failed report: exit 0; silver and its manifest exist.

  Methodology: unchanged

  **Done (2027-01-01):** as written; also `src/config/psid_parsing.py`: duplicate keys raise `DuplicateKeys`, so that only the text of our own loader is printed.
  Assumptions: a value that PyYAML itself cannot convert gives `unexpected` without its text; an empty manifest counts as damaged, an error of the disk does not;
  if every requested file fails, the damaged manifest stays and the next run warns again. Hand mutations, each failed a test: the prefix
  `Value error, ` kept; the line number one too low; entries of the manifest not checked; a failed report counted as a failure; any
  `ValueError` printed as a text of the loader.

- [x] **99.3** *(M)* A PSID research is a folder, as for the CPS.

  Files: `config/parsing/psid/panel.yaml` (moved from `config/cleaning/psid/`), `config/cleaning/psid/pipeline.yaml` (new), `src/config/psid_choices.py` (new), `src/config/psid_panel.py`, `src/config/settings.py`, `src/cleaning/psid_repair.py`, `src/pipelines/psid_panel_pipeline.py`, `src/jobs/build_psid_panel.py`, `src/jobs/clean_cps_silver.py`.

  Rules:
  1. **Choices.** `load_psid_choices(path) -> PsidChoices`, frozen, unknown keys refused, every key required, no defaults in the code, read with `UniqueKeyLoader`. Two groups now:
     - `age.corrected_from`: whole number ≥ 1; shipped 2.
     - `education.min_answers`: whole number ≥ 2; shipped 3.

     They replace `repair.corrected_from` and `repair.educ_min_answers` in `panel.yaml`. `load_psid_panel(path)` keeps its one argument, because the notebooks use it. `build_psid_panel(bronze_dir, silver_dir, reports_dir, panel_path, choices_path)`; `repair_panel(panel, config, choices)`.
  2. **`--config <name>`**, default `psid`. Available are the folders matching `psid*/pipeline.yaml` (D-163), checked before anything is made. Otherwise: `unknown config '<name>'; available: [...]`, then `What to do: Use one of these names. For a new PSID research, copy config/cleaning/psid/ to a folder whose name starts with psid. A CPS research is built by src.jobs.clean_cps_silver.`
  3. **`clean_cps_silver`** refuses a name that starts with `psid`, before anything is made: `config 'psid' is refused: it is a PSID research, run src.jobs.build_psid_panel --config psid`. Its list of available names leaves them out.
  4. **Output.** `PsidPaths.silver` and `.reports` become methods with the research name: `silver/<name>`, `reports/<name>`, with the symlink check as now. The manifest gets both hashes and `choices`. `repair.max_age` is limited to 1–125.

  Comments in `pipeline.yaml`: the allowed values of every key; "Sample and weight are chosen in the gold tables, config/gold/<name>.yaml; silver keeps all samples and both weights (D-101)"; "PSID variable names and codes: config/parsing/psid/panel.yaml, shared by all PSID researches".

  Tests:
  - All expected values of the repair tests stay; only paths and the new argument change.
  - Default choices from the literal (`default_choices.py`); one test pins the shipped file.
  - `psid_b` with `corrected_from: 1` writes `silver/psid_b` and `reports/psid_b`; the files of `psid` stay byte for byte. A reported age of 32 beside a repaired 33 is `corrected` there and `reported` in `psid`.
  - `--config cps` and `--config nope` fail and make no folder; `clean_cps_silver --config psid` too.
  - `corrected_from: 0`, `min_answers: 1`, a missing key and `max_age: 126` fail and name the key.
  - Exact manifest; `silver/psid_b` as a symlink into the repository fails.

  Methodology: updated: `config/parsing/psid/panel.yaml`, `config/cleaning/psid/pipeline.yaml` (D-163; D-148, D-150)

  **Done (2027-01-01):** as written. The choices are strict: `true`, `"3"` and `1.5` are not whole numbers. `clean_cps_silver` refuses every name that starts with `psid`.
  Apart from its header and the two moved keys, `panel.yaml` is unchanged. The size check counts the move as 1364 lines; without it `src` and `config` change by about 170. The notebooks `ep95` to
  `ep98` need the new path (the user). Hand mutations, each failed a test: `corrected_from` fixed at 2; the name not checked; `psid` not refused by the CPS job;
  `max_age` without limits; `min_answers` from 1.

- [x] **99.4** *(M)* Choices for education.

  Files: `config/cleaning/psid/pipeline.yaml`, `config/parsing/psid/panel.yaml`, `src/config/psid_choices.py`, `src/config/psid_panel.py`, `src/cleaning/psid_repair.py`.

  Rules:
  1. `education.min_answers` also takes `never`: no answer is changed. One message for a bad value: `must be a whole number from 2, or never`.
  2. `education.grow_before_age`, 0–125, shipped 25: a rise **without a school date** grows by a year a calendar year if the earlier answer was given below this age. 0 means no growth. A rise with a school date does not depend on it.
  3. `education.fill_from_age`, 0–125, shipped 25: rows before the first answer, rows without a value after the last one, and the other rows of a person with zero years (D-158) are filled from this age. Rows between two answers are filled at any age, and a copy after the last answer keeps it. It must not be below `grow_before_age`. Both keys replace `repair.educ_growth_age`.
  4. `education.zero_years`: `own_answer` (shipped) or `missing`. With `missing`, a person whose only answer is 0 keeps null `educ_years`, `educ_group` and `_prov_educ_years`.

  Tests (helpers of `test_educ_repair.py`):

  | Case | Choices | Expected |
  |---|---|---|
  | 12, 10, 12 (other member) | 3 / 4 / `never` | 12, 12, 12 / 12, 10, 12 / 12, 10, 12 |
  | 12, 10 | 3 / 2 | 12, 10 / 10, 10 (equal distance, the later answer stays) |
  | **`never` meets growth:** born 1957; new 12 in 1977 (age 20), copies 1978–79, new 16 in 1980, copy 1981, new 14 in 1982 | 3 / `never` | 12, 13, 14, 14, 14, 14 / 12, 13, 14, 16, 16, 14 |
  | **`never` meets a school date:** 1979 new 10, 1984 copy, 1985 14 with college 1983, 1986 new 12 | 3 / `never` | 10, 10, 12, 12 / 10, 14, 14, 12 |
  | Born 1959; 13 in 1979, copies 1980–84, 16 in 1985, no date | grow 25 / 0 | 13, 14, 15, 16, 16, 16, 16 / 13 six times, 16 |
  | Same, degree 1984 | grow 0 | 13, 13, 13, 14, 15, 16, 16 |
  | Born 1945; 12 in 1972 (age 27), nothing 1973–74, 14 in 1975; fill 30 | grow 30 / 25 | 12, 13, 14, 14 / 12, 12, 12, 14 |
  | Row before the first answer, and empty row after the last, at 29 and 30 | fill 30 | null at 29, filled at 30 |
  | **Zero years meet filling:** the test with ages 20, 24, 26, 31 | fill 25 / 30 | null, 0, 0, 0 / null, 0, null, 0 |
  | Same | `missing`, fill 25 and 30 | four nulls in years, group and `_prov_` |
  | 0 in 1976, 8 in 1985 | `missing` | 8, 8 |

  Also: grow 25 with fill 24 fails, equal values pass; with `missing`, `education_zeros.csv` has only its header.

  Methodology: updated: `config/cleaning/psid/pipeline.yaml`, `config/parsing/psid/panel.yaml` (D-164; D-149, D-150, D-157, D-158)

  **Done (2027-01-01):** as written. The two ages are compared only when every single key is valid; the message stands under `education` and names both keys.
  With `missing`, `set_zero_years` is not called: it is the only source of 0 years. The header-only `education_zeros.csv` is tested on the count, not through the job.
  The expected values of the older repair tests are unchanged; in `test_panel_job.py` two others follow the ticket: the choices in the manifest and the message for `min_answers`.
  Hand mutations, each failed a test: `never` taken as 3; growth fixed at 25; rows of zero years filled from 25; `zero_years` ignored; the comparison
  of the two ages removed; `min_answers` from 1, and `true` accepted.

- [x] **99.7** *(S)* The settings of a research are called options (added by the user; done before 99.5).

  Rules: a rename without a change of behaviour: `src/config/psid_options.py`, `AgeOptions`, `EducationOptions`, `PsidOptions`, `load_psid_options`, the arguments `options` and `options_path`, and the key `options` in the manifest of silver. The keys of `pipeline.yaml` stay. The texts of 99.3, 99.4 and D-163 keep the old word.

  Methodology: comments only: `config/cleaning/psid/pipeline.yaml`, `config/parsing/psid/panel.yaml`

- [x] **99.5** *(S)* Options for age and race.

  Files: `config/cleaning/psid/pipeline.yaml`, `src/config/psid_options.py`, `src/cleaning/psid_repair.py`.

  Rules:
  1. `age.birth_year`: `most_frequent` (shipped; a tie goes to the latest) or `latest`, the valid report of the last wave that has one. Without a report the median rule stays.
  2. `race.own_answer`: `most_frequent` (shipped) or `latest`, both within the best rank only.
  3. `race.latino_answer`: `only_without_another` (shipped) or `other`, which ranks a Latino answer like any other. Copies of 1973–1984 always rank after answers.

  Tests:
  - Birth years 1950, 1950, 1951 in 1983–85: 1950, or 1951 with ages 32, 33, 34. For 1950, 1951, none: `latest` gives 1951.
  - **`latest` meets `corrected_from: 2`:** birth years 1950, 1950, 1953 and reported ages 33, 34, 35: three `reported`; with `latest` the ages are 30, 31, 32, three `corrected`.
  - **Race, where the rules meet** (L = Latino; 1 white, 2 black, 3 other):

  | Records | frequent, only | latest, only | frequent, other | latest, other |
  |---|---|---|---|---|
  | 1990: 1; 1991: 1; 1992: 2 | 1 | 2 | 1 | 2 |
  | 1990: 1; 1997: L | 1 | 1 | 3 (tie) | 3 |
  | 1997–2003: L four times; 2005, 2007: 1 | 1 | 1 | 3 | 1 |
  | 1972: 1; 1973, 1984: 2 (copies) | 1 | 1 | 1 | 1 |
  | 1972: L; 1973, 1974: 1 (copies) | 3 | 3 | 3 | 3 |
  | 1975: 2; 1976, 1977: L (copies only) | 2 | 2 | 3 | 3 |

  Methodology: updated: `config/cleaning/psid/pipeline.yaml` (D-164; D-148, D-151, D-155)

  **Done (2027-01-01):** as written. With `latino_answer: other` Latino copies rank like other copies too. One test runs `repair_panel` with other options, so the wiring is tested.
  Hand mutations, each failed a test: each of the three options ignored; with `other`, copies ranked with the answers; `latest` taken over all ranks.

- [x] **99.6** *(S)* Options for the family.

  Files: `config/cleaning/psid/pipeline.yaml`, `src/config/psid_options.py`, `src/cleaning/psid_panel.py`, `src/cleaning/psid_demographics.py`, `src/cleaning/psid_repair.py`, `src/pipelines/psid_panel_pipeline.py`, `src/schemas/silver/psid_silver.py`.

  Rules:
  1. `family.first_year_partner`: `spouse` (shipped) or `other`. With `other`, the codes in `spouse_first_year` (88, from 1983) get `role` = `other`. Their marital status stays null, and that of the reference person does not change. The codes 9, 20, 22, 90 and 92 stay spouses. `build_wave` gets the argument `options`.
  2. `family.children_under_age`, 1–30, shipped 18: `children_in_family` counts members below this repaired age who are neither reference person nor spouse. A partner with the role `other` counts if below it (D-164). The schema description names the setting instead of 18.

  Tests:
  - Code 88 in 1983, 2015, 2017 and 2023 under both; code 9 in 1982 stays a spouse under both.
  - **Meets marital status:** head with status 4 and partner 88: 4 and null under both. Only `role` differs before the repair, so race and education do not change.
  - Ages 17, 18, 20 and 21 beside a head of 40: 1 child with limit 18, 3 with limit 21.
  - **Meets the children count:** head and a partner of 17: 0 with `spouse`, 1 with `other`.
  - Codes 20 and 88 in one family: `families_with_two_spouses` is 1 with `spouse`, 0 with `other`.
  - Limits 0 and 31 fail.
  - Names and types of all silver columns are the same with the default and with all alternative options together.

  Methodology: updated: `config/cleaning/psid/pipeline.yaml`, `src/schemas/silver/psid_silver.py` (description only) (D-164; D-142, D-152, D-153, D-154)

  **Done (2027-01-01):** as written. Every use of `role` was read: a partner with code 88 has no record of their own in the family file under either role, so race, education and marital status do not change.
  Beside `role` and the count of children, only two counts of the report follow the role: families with two spouses, and spouses in `panel.csv`.
  Hand mutations, each failed a test: the role option ignored; every spouse code turned to `other`; the limit fixed at 18; the limit included; the marital status emptied with `other`.

- [x] **99.R** *(S)* Review fixes of phase EP-99.

  Rules: no change of the calculations. The warning `report_written` says that the files of the report can be from different runs; the advice of `report_written`, `record_length`, `row_count`, `numeric`, `listed_variables` and `schema` ends with an issue if the line comes back; the advice of `settings` names `config/cleaning/<name>/`; two comments in `pipeline.yaml`.

  Tests: new: an unexpected error in the settings of the panel prints "silver not written"; `silver_bytes` replaced by `folder_bytes`. Hand mutation: the line that prints it removed, the test fails.

  Methodology: texts only: `config/cleaning/psid/pipeline.yaml` (comments), `psid-panel.md`, `psid-sources.md`, `psid-demographics.md`
