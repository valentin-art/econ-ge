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

## Phase EP-91 — Occupation mapping

Commit prefix: `EP-91`. Decisions: D-112, D-113, D-115 to D-123. Tests are written by agents
(`TESTS=agent`). The orchestrator runs the jobs, on the user's word; silver is rebuilt once, after
91.6. The built tables are not committed (D-121): tests use small tables of their own, and a test on
the real ones is skipped with a reason when they are absent.

- [x] **91.0** *(S)* Plan, decisions and tickets of the phase.

- [x] **91.1** *(M)* Build the code table for 1968–2019 and the group table from the published files.
      Files: src/transforms/occupations/{__init__,crosswalk}.py, src/pipelines/occupation_crosswalk_pipeline.py, src/jobs/build_occupation_crosswalk.py, tests/unit/transforms/occupations/, tests/unit/pipelines/test_occupation_crosswalk_pipeline.py
      Rules:
      - Rows `start_year,end_year,code,occ1990dd,route`; `route` = `dorn`. Files by range: 1960 → 1968–70, 1970 → 1971–82, 1980 → 1983–91, 1990 → 1992–2002, 2000 → 2003–10, 2010 → 2011–19 (D-112, D-117). Codes are integers as delivered: 2003–10 = Dorn's code × 10; the string codes of 2010 are cast.
      - Targets are the 330 codes of `occ1990dd-recode.csv`; 905, 991, 999 → null; 874 → 873 (D-122); any other target raises and is named. The same cleaning applies wherever a Dorn file is used.
      - A row with a null target is a known code without an occupation. Such rows are added if absent: NIU 999 in 1968–70 and 0 in every later range; military 905 in 1983–2002 and 9840 from 2003 (D-116). Raise if Dorn gives one of them a real target. A duplicate code in a range raises. Code 0 in 1968–70 is a real occupation (target 23).
      - Group table `start_year,end_year,occ1990dd,occ_group`, 1968–2025: Recode 11, 12, 13 → 1; 21, 22 → 2; 23, 31 → 3; 32, 33, 34 → 4; 40 → 5; exception 472 → 4 (D-119). An unknown Recode raises.
      Tests: 1960 code 0 → 23; 1970 code 0 → null; '0010' → 10; 2000 code 23 → 230; target 991 → null; 874 → 873; 877 → ValueError; duplicate → ValueError; 472 → 4, 473 → 5; Recode 50 → ValueError.
      Methodology: unchanged
      **Done (2026-12-27):** As planned. On the real files: 2,715 rows, all 330 codes with a group. Assumptions: the valid targets are the `occ1990dd` column of the recode file, whose count is not checked; Stata value labels are not read; 905 is not added before 1983, but one in an earlier Dorn file becomes a null row. Hand mutations, each failing a test: 874 kept; × 10 removed; 905 not added; 472 → 5; the checks for a real target of a null code, an unknown target, a duplicate and an unknown Recode disabled; 905/991/999 kept; NIU 999 and NIU 0 not added (the last one needed a new test).

- [x] **91.2** *(M)* Add the bronze-based rows and the `routes` criterion.
      Depends on: 91.1.
      Files: the files of 91.1, config/cleaning/crosswalks/README.md
      Rules:
      - Fill (D-117): a code of bronze `OCC`/`OCCLY` absent from the 2003–10 or 2011–19 table takes `OCC90LY` → `occ1990_occ1990dd`, `route` = `occ90ly_fill`. A code seen only in `OCC` has no `OCC90LY`: it stays out and is logged. A code with two `OCC90LY` raises.
      - 2020–25: `OCCLY` → `OCC10LY` → the 2011–19 table with its filled rows, `route` = `occ10ly`. Two `OCC10LY` for one code raise. A code without a target stays out and is logged.
      - `ambiguous_routes` (D-118): true if the `OCC90LY` route gives another `occ1990dd`, else false; null for null targets, targets that rest on a filled row, and codes never seen with an `OCC90LY`.
      - The job writes `cps_occ1990dd.csv` and `occ1990dd_group.csv` and logs the filled rows, the codes left out and the weighted coverage by range.
      Tests: 1230 with `OCC90LY` 67 → 68, `occ90ly_fill`, flag null; a 2018 code with routes 387 and 159 → 387, true; equal routes → false; two `OCC10LY` → ValueError; a code only in `OCC` → no row, logged.
      Methodology: updated: config/cleaning/crosswalks/README.md (D-117, D-118, D-121)
      **Done (2026-12-27):** As planned; the job was run: 3,321 rows, 34 + 44 filled codes, 30 differing codes of 2018, 99.4–100% of last year's workers covered. Corrected: NIU is 999 through 1975 and 0 from 1976, so 1971–82 has both null rows (91.1 gave it 0 only). Codes 659, 775 and 994, about 30 people, stay without a row. Assumptions: two `OCC90LY` for one code raise in every range; a code with a target whose `OCC90LY` route has none is false, not null; codes in the data without a row are logged in every range. Hand mutations, each failing a test: the fill disabled; its null flag dropped; both conflict errors disabled; left-out codes not reported; 2020–25 without the filled rows; the flag always false, or false instead of null; NIU kept in the pairs; 999 not added in 1971–82.

- [x] **91.3** *(M)* Add `occ1990dd`, the ambiguity flag and the classification to silver.
      Depends on: 91.2.
      Files: src/cleaning/steps/crosswalk_map.py, src/cleaning/functions/occupation.py, config/cleaning/{cps,inequality}/pipeline.yaml, src/schemas/silver/cps_silver.py, dbt/models/staging/_stg__models.yml, tests
      Rules:
      - `CrosswalkMap` gains `table_code_column`, `table_value_column` (default: today's names) and `year_range` {start_year, end_year}. Outside the range a row keeps the existing output and flag, or null if the column is absent; branch `outside_year_range`, no warning.
      - A table row with a null target gives null, flag true, branch `no_target`, no warning. Both new branches appear only when they apply, so existing reports do not change.
      - Steps for 1968–2025 (D-116): `occ1990dd` (`OCC`) and `occ1990dd_ly` (`OCCLY`), Int16; `occ_ambiguous` and `occ_ambiguous_ly`, Boolean, `table_value_column: ambiguous_routes`. A YAML comment lists the other criteria (D-118).
      - `occ_class`: `FunctionStep` with bands in YAML: `cps_coarse` 1962–67, `census1960` 1968–70, `census1970` 1971–82, `census1980` 1983–91, `census1990` 1992–2002, `census2000` 2003–10, `census2010` 2011–19, `census2018` 2020–25; other years null.
      - The same steps go into both YAMLs; `OCC` and `OCCLY` join `known_input_columns`; no rows are dropped.
      - Without the built tables the pipeline stops with an error that names the job (D-121).
      Tests: `OCC` 0 in 1969 → 23, flag false; 0 in 1977 and 999 in 1973 → null, true, no warning; 999 in 1969 → null, true; 905 in 1985 → null, true; 1965 → output and flag null; unknown code → null, true, warning; each pair of years around a change switches `occ_class`; on the real table: one target per code and range, every target has a group; `test_inequality_config` still holds.
      Methodology: updated: both pipeline.yaml, src/schemas/silver/cps_silver.py (D-112, D-116, D-118)
      **Done (2026-12-27):** As planned, in 19 files (limit 15), mostly tests. Also changed: `context.py` reads every row before it sets a column's type, so a Boolean column that starts empty stays Boolean; `cps_silver_pipeline.py` stops with the name of the job when the built table is absent. Tests of the real YAML use a stub table (`tests/occupation_stub.py`), so they run in a fresh clone; only the test on the real table is skipped there. Assumptions: a null flag in the table is a null target, so its missing flag is true; outside `year_range` the scheme column behaves like the output. The config hash of the existing crosswalk steps changes, so the donor years 1976–78 are rebuilt first. Hand mutations, each failing a test: `year_range` ignored; a null target not flagged; the band of 1971–82 ending in 1983; type inference from the first rows; the check for the built table removed.

- [x] **91.4** *(S)* Add the five categories to silver.
      Depends on: 91.3.
      Files: config/cleaning/crosswalks/{cps_occ_coarse_group,cps_occly_coarse_group}.csv, both pipeline.yaml, src/schemas/silver/cps_silver.py, dbt/models/staging/_stg__models.yml, tests
      Rules:
      - Two coarse tables, 1962–67, as in D-119; 99 is a row with a null target.
      - Steps `occ_group_coarse`, `occ_group_ly_coarse` (1962–67), then `occ_group`, `occ_group_ly` (from `occ1990dd`, `occ1990dd_ly`, 1968–2025). Outputs `occ_group`, `occ_group_ly`, Int8, 1–5; dbt accepted values 1–5.
      Tests: in 1965 `OCC` 21 → 3, `OCCLY` 21 → 4, `OCCLY` 25 → 3, `OCC` 7 → 5, 99 → null, true; the 1965 group survives the later step; `OCCLY` null in 1962 → null, true; `occ1990dd` 387 → 2, 472 → 4, null → null, true.
      Methodology: updated: the two CSVs, both pipeline.yaml, src/schemas/silver/cps_silver.py (D-113, D-116, D-119)
      **Done (2026-12-27):** As planned; the check for built tables covers `occ1990dd_group.csv` too. Assumptions: a null `occ1990dd` (military, NIU) gives a null group with the flag true and no warning; a code absent from a coarse table would be flagged and warned. The order of the steps does not matter, since their year ranges do not overlap. Hand mutations, each failing a test: `OCC` 21 → 4; `OCCLY` 25 → 5; 99 given a group; `year_range` removed from the detailed step; the group table dropped from the check.

- [x] **91.5** *(M)* Extract Table 1 of Technical Paper 59.
      Files: src/transforms/occupations/tp59.py, src/pipelines/tp59_pipeline.py, src/jobs/extract_tp59.py, tests (a fixture with invented numbers in the same layout, D-121)
      Rules:
      - Input: the words with coordinates made by `pdftotext -bbox` for pages 15–45, with 1980 codes printed; the parser never opens the PDF. Half of the pages are scanned at a tilt of about 0.02, so rows are found after the tilt of each page is removed. Output in `data/reference/occupations/`: `tp59_table1.csv` with `occ1970,occ1980,sex,count,pct,pdf_page`.
      - Checks per 1970 category and sex: counts sum to the printed total within rounding; percents sum to 100 within 0.05 × number of components; men + women = both sexes. A failed category is listed with its page and left out.
      - `tp59_corrections.csv`, the same columns: a category in it replaces the parsed one whole and passes the same checks.
      - An unparsed line inside the table is reported, never skipped silently.
      Tests: a clean category; one across a page break; a noisy digit that fails the sum and is listed; a correction that fixes it; a correction with a wrong sum still fails.
      Methodology: unchanged
      After: the job is run and failed categories are corrected from the page images (the user is asked first if there are many). The user sets the threshold on the distribution of `tp59_other_share`.
      **Done (2026-12-27):** As planned, 520 source lines (limit 400): one parser, not worth splitting. On the real file 379 of 423 categories passed every check; 44 were corrected from the page images, and all corrections passed the sums. Three category codes were misread by the scan (354 for 364, 754 for 764, 513 for 613); the last one passed its sums and was found by the order of the codes. The output keeps the false 513, which is not a CPS code. Percents are normalized (`100:00`, `.OC`); one that stays unreadable is null and skips only the percent sum, while counts get no such tolerance. Assumptions: the output also holds the printed totals, as rows with an empty `occ1980`, so that corrections pass the same checks; an unparsed line with a code or a percent fails the open category; a code within 20 points of the leftmost code of the page is a category. Hand mutations, each failing a test: the tilt fixed at 0; categories told by percent, not by indentation; the footnote mark kept; the count, percent and men + women checks off; corrections not applied, or not checked; unparsed lines not reported, or not failing a category; a repeat after a page break or a wrapped row not joined; percents not normalized; the count check skipped with an unreadable percent; split codes and stray marks not handled.

- [x] **91.6** *(M)* Add the criteria `census2018`, `tp59` and `any`.
      Depends on: 91.2, 91.5 and the threshold.
      Files: src/transforms/occupations/crosswalk.py, the pipeline and job of 91.1, config/cleaning/occupations/crosswalk.yaml, tests
      Rules (D-118, D-123):
      - `ambiguous_census2018`, 2020–25 only: true if the 2010 origins of a 2018 code have more than one `occ1990dd` in the 2011–19 table; origins without a target are ignored; no valid origin → null. Input `occ2010,occ2018`, one row per pair.
      - `tp59_other_share`, 1971–82 only: the share of the 1970 category (both sexes) whose 1980 code leads, through `occ1980_occ1990dd`, to another `occ1990dd` than the main route. It stays in the table. `ambiguous_tp59` = share ≥ `tp59_min_share` from crosswalk.yaml; a category not extracted → null.
      - `ambiguous_any`: true if any criterion is true; null if all are null; else false.
      - `occ1990dd` and `ambiguous_routes` do not change.
      Tests: origins 22 and 23 → true, one target → false, none → null; counts 70/30 → 0.3; two 1980 codes with the same `occ1990dd` add up; a share equal to the threshold → true; any(false, null, null) → false, any(null, null, null) → null; `census2018` in 2015 → null.
      Methodology: updated: config/cleaning/occupations/crosswalk.yaml, config/cleaning/crosswalks/README.md (D-118)
      After: the Census sheet is exported to CSV beforehand; the job is run, both silvers are rebuilt (only new columns may differ), then `dbt build` and the `inequality` selection.
      **Done (2026-12-27):** As planned. On the real files 81 codes of 1971–82 are true by `tp59` and 31 codes of 2020–25 by `census2018`; the first six columns did not change. The Census pairs (632) come from the sheet "Occ Code Changes" and the unchanged codes: the crosswalk sheet lists new codes away from their origin, so its row order gives false pairs. Assumptions: a 1980 code without an `occ1990dd` counts as another target; 1970 categories outside the code table (513) are ignored; two 2018 codes, 8000 and 9240, have origins that agree with each other but not with our target, and `census2018` leaves them false. Hand mutations, each failing a test: `census2018` true for one target, or in another year range; origins without a target counted; a 1980 code without a target not counted; the printed totals kept in the sums; the threshold exclusive; `any` with nulls not handled; the checks of the threshold and of the input files removed.

- [x] **91.7** *(M)* Report coverage, category shares and ambiguity.
      Depends on: 91.4, 91.6.
      Files: src/transforms/occupations/report.py, src/pipelines/occupation_report_pipeline.py, src/jobs/report_occupations.py, tests
      Rules:
      - Workers: `EMPSTAT` 10 or 12 for `OCC`; `WKSWORK2` 1–6 for `OCCLY`; weight `weight`. Silver is only read; output goes to `outputs/occupations/<config>/`.
      - `coverage.csv`: weighted share with `occ1990dd` and with `occ_group`, by year, variable and `occ_class`.
      - `group_shares.csv`: shares of the five groups and their change on the previous year, with a mark at classification changes; `code_jumps.csv`: the largest changes of single codes at those years.
      - `ambiguity.csv`: weighted share true, false and null for each criterion, by year, joined from the code table.
      Tests: weights 1 and 3, only the second mapped → 0.75; `EMPSTAT` 21 excluded; group shares sum to 1; a mark at 1983, not 1984; a null flag is counted as null, not false.
      Methodology: unchanged
      **Done (2026-12-27):** As planned. Both silvers were rebuilt first: all 64 years of each keep every old column unchanged. For `cps`, `occ1990dd` covers at least 99.99% of the employed (`OCC`) and 99.79% of last year's workers (`OCCLY`, the rest is mostly military) from 1968. The shares of the categories move by at most 2.6 points at a change of classification, against 0.3 on average in other years. Assumptions: a variable without groups in a year (`OCCLY` 1962) has no rows in `group_shares.csv` but shows coverage 0; 1968 has no code jumps, as there are no codes before it. Hand mutations, each failing a test: unweighted shares; the unemployed counted; the change not compared with the previous year; a null flag counted as false.

- [x] **91.8** *(M)* Report occupational mobility.
      Depends on: 91.7.
      Files: src/transforms/occupations/mobility.py, the pipeline and job of 91.7, tests
      Rules (D-120):
      - All employed in silver, 17+. Two results each: `occ1990dd` and `occ_group`; both sides non-null.
      - Within an interview: weighted share with `OCCLY` ≠ `OCC`, by year; groups from 1963, codes from 1968.
      - Between surveys: adjacent years, the same `CPSIDP`, employed in both, the same sex, age up by 0–2 years, weight of the first survey. `CPSIDP` null, 0 or repeated within a year is left out.
      - `mobility.csv` has a row for every year or pair, with n and a mark at classification changes; without data n = 0 and the share is null.
      Tests: one mover of four at equal weight → 0.25; age up by 3, other sex, `CPSIDP` 0 or repeated → no pair; another code in the same group → a move in codes only; 1970–71 without links → n = 0, null.
      Methodology: unchanged
      **Done (2026-12-27):** As planned; the whole report takes 7 seconds. For `cps`, between two surveys 36.9–50.6% of the employed change `occ1990dd` and 16.1–22.9% the category; within an interview 7.2–12.6% and 2.5–7.2% from 1970. The pairs that cross 1983 and 2003 stand out by about 5–8 points in codes and 1.5–2.5 in categories. Within an interview 1968 and 1969 give 31.9% and 29.2%: the source codes themselves disagree (29% of full-year workers of 1968, 7% in 1970), with symmetric swaps, so it looks like separate coding of the two answers and not mobility; the categories of 1966–67 are high too. Assumptions: a pair is made only of two files of adjacent years; `age` is capped at the top, so a very old pair may be lost. Hand mutations, each failing a test: unweighted shares; the weight of the later survey; employment required in one survey only; sex not matched; age bounds −1, 1 and 3; `CPSIDP` 0, null or repeated kept; groups read from the codes; an empty pair dropped; null sides kept.

- [x] **91.9** *(S)* Diagnostic notebook.
      Depends on: 91.8.
      Files: notebooks/occupation_mapping.ipynb (local, not in git: D-15)
      Rules: reads silver, the code tables and the report CSVs through `Settings.paths`; no mapping logic. Panels: coverage by year and classification; the five shares with changes marked; the largest code jumps; ambiguity by criterion; mobility by both measures with the gaps shown.
      Tests: none; the orchestrator runs it from top to bottom.
      Methodology: unchanged
      **Done (2026-12-27):** As planned; written by the orchestrator and run from top to bottom on `cps` without errors. Jupyter is not in the root environment: `uv run --with nbconvert --with ipykernel jupyter nbconvert --execute` adds it for one run.
- [x] **91.R** *(S)* Review fixes of phase EP-91.
      Files: src/pipelines/occupation_crosswalk_pipeline.py, tests/unit/pipelines/test_occupation_crosswalk_pipeline.py, tests/unit/transforms/occupations/test_tp59.py, config/cleaning/crosswalks/README.md
      **Done (2026-12-27), round 1:** Tests pin the limits of the TP 59 sums (`test_tolerances_of_the_sums`); a real count in a fixture is replaced by an invented one; a TP 59 code that the code table lacks is logged (`test_tp59_codes_absent_from_the_code_table_are_logged`), on the real table only the known misread 513; the README names the hand-made corrections, the `pdftotext` command and the sha256 of the hand-made files. The built code tables are unchanged. Hand mutations, each failing a test: percent tolerance 0.5 and 0; the count tolerance doubled; men + women required to match exactly; the 1980 codes compared with those of 1971.
