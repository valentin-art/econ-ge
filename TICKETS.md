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

# Phase EP-94 — PSID sources and bronze

Commit prefix: `EP-94`. Branch `EP-94-psid-bronze`. Decisions: D-134, D-135 (no PSID data for agents), D-136 (sources,
`PSID_ROOT`, listed variables), D-137 (types and decimals), D-138 (what an unexpected error may print). The user makes
every commit of this phase after 94.0 was recorded. Tests are written by the agents (`TESTS=agent`).

Every ticket: no PSID data is opened; committed tests use small handwritten setup texts and synthetic records, and
a test that reads `docs/psid/setup/` skips when the folder is absent. No codebook frequency is copied.

- [x] **94.0** *(S)* Recorded the decisions, the phase and its tickets; closed the PSID container to agents.
      Files: TICKETS.md, .env.example, .claude/settings.json, .claude/scripts/guard.py,
      tests/unit/agent_tools/test_agent_tools.py
      Rules:
      - `Read` of `/mnt/p` is denied for every session, and Bash commands that name it for `developer` and
        `test-writer`. The closed container stays the real barrier.
      Methodology: unchanged

- [x] **94.1** *(M)* Read a PSID Stata setup file into a checked layout.
      Files: src/parsers/psid/{__init__,checks,setup_file}.py; tests/unit/psid/{conftest,test_setup_file}.py
      Rules:
      - `PsidCheckError(file, check, variable=None)`; its text is `FAM1968 setup_columns fail`, or
        `FAM1968 numeric V337 fail` with a variable. It holds no value and no count (D-134).
      - `parse_setup(text, file) -> SetupLayout`: `file`, `rows`, `ascii_file_date`, `record_length`, `variables`
        (`name`, `start`, `end`, `is_string`, `label`). Reads `Rows`, `Columns`, `ASCII File Date`, the `infix`
        entries with an optional `str` or `long`, and `label variable`.
      - Checks: `setup_syntax` (a missing part or unread text in the infix block), `setup_identity` (the name in
        `using` is not `file`), `setup_columns` (header, entries and labels disagree), `setup_positions` (not from
        1, a gap or an overlap).
      Tests: a 4-variable text with `V1 1 - 1`, `long V2 2 - 6`, `V197_A 7 - 9`, `str V9 10 - 11` gives
      record_length 11, only V9 a string, `V197_A` at 7-9; one broken text per check gives that check name.
      Local: all 44 setup files parse, else skip.
      Methodology: unchanged
      **Done (2026-12-29):** all 44 local setup files parse. Assumptions: `ascii_file_date` is the header text
      as written; labels are kept verbatim; a missing or repeated label and a repeated name are `setup_columns`;
      only `str` and `long` are accepted as types. Hand mutations, each failed a test: unread text allowed,
      identity check off, columns check off, positions check off, `long` taken as a string, variable left out of
      the error text.

- [x] **94.2** *(M)* Declare the bronze variables of each PSID file.
      Files: config/parsing/psid/variables.yaml; src/config/psid_parsing.py; tests/unit/psid/test_variables.py
      Rules:
      - Form: `files: {FAM1968: {variables: [...], decimals: [...]}}`, flow-style lists; `decimals` is optional and
        a subset of `variables`. `load_psid_variables(path) -> dict[str, FileVariables]`; an empty list, a
        duplicate, an unknown key or a stray decimal is a ValueError.
      - Exactly 44 files: FAM1968..FAM1993, FAM1994ER..FAM1997ER, FAM1999ER..FAM2023ER every two years, IND2023ER.
      - Family files hold the interview number: V2 and V3 (1968), V442, V1102, V1802, V2402, V3002, V3402, V3802,
        V4302, V5202, V5702, V6302, V6902, V7502, V8202, V8802, V10002, V11102, V12502, V13702, V14802, V16302,
        V17702, V19002, V20302, V21602, ER2002, ER5002, ER7002, ER10002, ER13002, ER17002, ER21002, ER25002,
        ER36002, ER42002, ER47302, ER53002, ER60002, ER66002, ER72002, ER78002, ER82002.
      - IND2023ER, 202 variables found by label: 43 `INTERVIEW NUMBER`, `PERSON NUMBER` (ER30002), 42 `SEQUENCE
        NUMBER` (none in 1968), 43 `RELATION(SHIP) TO HEAD / REFERENCE PERSON`, 69 individual weights (57 core or
        core/immigrant, 6 Latino, 6 combined), ER31996, ER31997, ER32000, ER32006. `decimals`: the weights whose
        codebook format NUM(w.d) has d > 0.
      Tests: the 44 keys; 44 family and 202 individual variables; ER30019 is a decimal, ER30001 is not; each loader
      error. Local: every listed name is in its setup file and no decimal is a `str`, else skip.
      Methodology: updated: config/parsing/psid/variables.yaml (D-136, D-137)
      **Done (2026-12-29):** 246 variables. The plan counted 67 weights and missed the 1994 pair ER33120 (`LAT IND
      WEIGHT 94`) and ER33121 (`COMBO IND WEIGHT 94`); the user added both. Decimals: 55 weights, all but the 14
      cross-section weights of 1997-2023, whose format has no decimals. Assumptions: V3 (1968, `FAMILY NUMBER`) is a
      family id; ER32014 (birth weight) is not a sampling weight; an empty `decimals` or `files` and a repeated file
      are errors too. Hand mutations, each failed a test: the checks for a stray decimal, a duplicate, an empty
      list, an unknown key and a repeated file off; in the YAML a file or a variable removed, a wrong decimal, an
      unknown name.

- [x] **94.3** *(M)* Parse fixed-width records into typed columns without exposing values.
      Files: src/parsers/psid/records.py; tests/unit/psid/{conftest,test_records}.py
      Rules:
      - `parse_records(lines, layout, selected) -> pl.DataFrame`: reads line by line and slices only the listed
        fields. Latin-1, `\n` or `\r\n`. Columns in YAML order, original names.
      - Types (D-137): `str` -> String, stripped; `decimals` -> Float64, unscaled; others -> Int64. Blank -> null.
        Missing codes stay.
      - Checks: `listed_variables` (a listed name is not in the layout), `decimal_type` (a decimal is `str`),
        `record_length`, `row_count` (against `Rows`), `numeric` (non-blank text that does not convert or is not
        finite; also a point in an Int64 variable), `decimal_point`.
      - Casts are non-strict and compared with the blanks, so that no Polars error can quote a value.
      Tests: `017` -> 17; `str` `017` -> "017"; blanks -> null; `999` -> 999; `-57` -> -57; ` .01` -> 0.01; `99.9` ->
      99.9; `12.5` in an integer, `x7` and `nan` -> `numeric`; decimals all without a point -> `decimal_point`; one
      line short or long -> `record_length`; one row fewer -> `row_count`. For each failure, a marker value such as
      `7Q7Q7` is absent from the error text and `__cause__` is None.
      Methodology: unchanged
      **Done (2026-12-29):** `decimal_point` is tested per variable; an all-blank decimal passes. Assumptions: only
      spaces are a blank, so a tab or a lone `.` fails `numeric`; `+5` is 5; an exponent form such as `1e5` is read
      in a decimal and fails in an integer; a number beyond Int64 fails; one line ending is removed, so an empty
      last line fails `record_length`. A synthetic file of 90,000 records and 200 fields takes 11 s and 1.1 GB.
      Hand mutations, each failed a test: every check off, unconverted text kept as null, no finite check, blank
      not null, no strip, strip of all white space, not Latin-1, CRLF kept, the line stripped before its length.

- [x] **94.4** *(L)* Build PSID bronze from the archives with a manifest and a safe job.
      Files: src/config/settings.py; src/pipelines/psid_bronze_pipeline.py; src/jobs/parse_psid_bronze.py;
      tests/unit/config/test_settings.py; tests/unit/psid/{conftest,test_pipeline,test_job}.py
      Rules:
      - `Settings.psid` (`PsidPaths`, `PSID_ROOT`): `raw` and `bronze` under it. Unset, empty, relative or inside the
        repository is an error on use, not on import. A missing `raw/` stops the job before any folder is made.
      - Input `raw/{file.lower()}.zip`, with exactly one `{file}.txt` and one `{file}.do`, any folder or case.
        Checks: `archive_present`, `archive_members`. Read in memory, never extracted to disk.
      - Output `bronze/{file}.parquet`, re-read for `written_file` (names, types, rows), and one entry per file in
        `bronze/_MANIFEST.yaml`: archive name and sha256, `ascii_file_date`, `settings_hash`, `parser_version`,
        `rows`, `columns` (type, start, end, label), `parquet_sha256`. Row counts stay in the container.
      - A file is `unchanged` when the archive, settings, parser version and Parquet hashes match; nothing is then
        written. A failed file writes nothing, keeps its old output, and the others continue.
      - Output is only `<file> pass`, `<file> unchanged` or the check line; exit 1 if any fails. Any other exception
        becomes `<file> unexpected_<Class> <module>:<line> fail`, the last line of our own code, without message or
        traceback (D-138). Options `--file` (repeatable), `--force`.
      Tests: two synthetic archives -> 2 Parquet files and 2 entries; a second run prints `unchanged` with equal
      bytes and mtimes; a changed list rebuilds only its file; one bad archive -> exit 1, the other written, old
      output kept; a corrupt zip -> `unexpected_BadZipFile`; no `raw/` -> no folder created; PSID_ROOT unset, "",
      relative or in the repository -> error; a marker value never appears in stdout or stderr.
      Local: all 44 layouts with 3 synthetic rows each pass (Rows replaced by 3), else skip.
      Methodology: unchanged
      **Done (2026-12-29):** the job builds `bronze/` and prints only check lines. Assumptions: a damaged manifest
      stops the run (`psid unexpected_... fail`), and the user deletes it to rebuild; `settings_hash` covers the
      order of the list; `PARSER_VERSION` is raised by hand when the parser changes its output; an error without a
      file has the subject `psid`; a Polars panic is caught too, though Rust may print its own line to stderr.
      Every PSID test sets PSID_ROOT to a temporary folder. Hand mutations, each failed a test: every check and
      PSID_ROOT rule off, the `raw/` check off, each hash and the version left out of `unchanged`, `--force`,
      `--file` and the exit code ignored, the manifest saved late or without the other entries, a temporary file
      left, the message added to the unexpected line, the first of our frames instead of the last.

- [x] **94.R** *(S)* Review fixes of phase EP-94.
      Files: src/pipelines/psid_bronze_pipeline.py; src/jobs/parse_psid_bronze.py;
      tests/unit/psid/{__init__,test_pipeline,test_variables}.py
      Rules:
      - `written_file` compares the content of the re-read Parquet, not only its types and row count.
      - The individual list equals the variables of IND2023ER chosen by label (local test, needs the setup files).
      - `tests/unit/psid` is a package, so its `conftest.py` no longer hides the one of `tests/unit/dbt`.
      - The job's docstring says that a Polars panic may write its own text to stderr: pass on stdout only.
      Methodology: unchanged
      **Done (2026-12-29):** review round 1 graded the phase A: one must-fix (documents, done with the phase
      documents), four cheap fixes (here), two deferred. Updated tests: `test_written_file_keeps_the_old_output`
      (one changed value), new `test_individual_list_is_the_one_chosen_by_label`. Hand mutations, each failed a
      test: ER30020 replaced by ER30023 (age); the height compared instead of the content. `PARSER_VERSION` stays 1,
      so bronze files already built stay valid.

Manual step after the phase, for the user: close the agent sessions, open the container, set `PSID_ROOT`, run
`uv run python -m src.jobs.parse_psid_bronze` twice (44 `pass`, then 44 `unchanged`), and report only the check lines.
