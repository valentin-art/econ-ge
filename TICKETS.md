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

## Phase EP-92 — Occupational tasks

Commit prefix: `EP-92`. Branch `EP-92-occupational-tasks`. Tests are written by agents (`TESTS=agent`).
Decisions: D-114, D-115, D-124 to D-128.

In `silver/occupations/`, built by `src.jobs.build_occupation_tasks`:

| File | Columns | Ticket |
|---|---|---|
| `occ1990dd_tasks.parquet` (330 rows) | `occ1990dd` Int16; `task_abstract`, `task_routine`, `task_manual` Float64; `floored_abstract`, `floored_manual` Boolean; `rti` Float64 | 92.1 |
| `occ1990dd_task_distance.parquet` (330 x 330) | `occ1990dd_from`, `occ1990dd_to` Int16; `task_distance` Float64 | 92.2 |
| `occ1990dd_entry.parquet` (330 rows) | `occ1990dd` Int16; `required_education`, `job_zone` Float64; `required_education_filled`, `job_zone_filled` Boolean | 92.3; flags 92.4 |
| `occ1990dd_knowledge_distance.parquet` (330 x 330) | `occ1990dd_from`, `occ1990dd_to` Int16; `knowledge_distance` Float64; `filled` Boolean | 92.5 |

`outputs/occupations/tasks/correlations.csv` is written by `src.jobs.report_occupation_tasks` (92.6).

`job_zone` is Float64 because it is averaged over occupations. The flags are per measure, since a code may lack one score and have another.

- [x] **92.0** *(S)* Decisions, phase text and tickets.

- [x] **92.1** *(M)* Routineness (RTI) from DOT 1977.
      Files: src/transforms/occupations/tasks.py, src/pipelines/occupation_tasks_pipeline.py, src/jobs/build_occupation_tasks.py, config/cleaning/occupations/tasks.yaml, config/cleaning/occupations/README.md, tests/unit/transforms/occupations/test_occupation_tasks.py, tests/unit/pipelines/test_occupation_tasks_pipeline.py
      Rules:
      - Input `dorn/occ1990dd_task_alm/occ1990dd_task_alm.dta`, read with `convert_categoricals=False`. The valid codes are those of `acemoglu_autor_table5/occ1990dd-recode.csv`. A missing, extra or repeated code, or a null score, raises ValueError.
      - Floor (D-125): for `task_abstract` and `task_manual`, the smallest score at which the cumulative employment share, sorted by score, reaches `floor_percentile`. Employment is `weight` by `occ1990dd` from `occupation_cells` (`variable` = `OCC`) of `silver/cps/<floor_year>.parquet`, null codes excluded. Lower scores rise to the floor, also for codes without employment that year. `task_routine` is unchanged. A floor or routine score <= 0 raises ValueError.
      - `rti` = ln(`task_routine`) - ln(floored manual) - ln(floored abstract) (D-114), not standardized. The `task_*` columns keep the published scores; `floored_*` is true where the score is below the floor.
      - Settings are a frozen pydantic model `OccupationTaskSettings` (`extra="forbid"`) in the pipeline; `floor_percentile` in (0, 1). Log event `occupation_task_floor` gives index, value and number of codes. A missing silver year raises FileNotFoundError naming `src.jobs.clean_cps_silver`.
      Tests: weighted percentile by hand, including a share of exactly 5%; a zero is floored; routine untouched; a code without employment is floored; RTI by hand; each ValueError; unknown YAML key; pipeline on synthetic files with the exact schema.
      Methodology: updated: config/cleaning/occupations/tasks.yaml (new: `floor_year: 1980`, `floor_percentile: 0.05`; D-125), config/cleaning/occupations/README.md (new: sources, citation, command, sha256; D-121, D-128)
      **Done (2026-12-27):** as specified. On real data: floors 0.592 for abstract (23 codes) and 0.015 for manual (26 codes), 330 rows without nulls; RTI runs from −2.4 (farmers) to 6.4 (proofreaders), and most of the highest values are floored codes. Assumptions: the 5% share is compared without a float tolerance; a silver year without the needed columns fails with Polars' own error. Hand mutations that made tests fail: `>` for `>=` at the percentile, an unweighted floor, the manual score not raised in `rti`, the guard `<= 0` weakened to `< 0`, the check for missing codes dropped.

- [x] **92.2** *(M)* Task distance from the O*NET archive.
      Depends on: 92.1.
      Files: src/transforms/occupations/distance.py, src/transforms/occupations/onet.py, src/pipelines/occupation_tasks_pipeline.py, src/jobs/build_occupation_tasks.py, config/cleaning/occupations/tasks.yaml, config/cleaning/occupations/README.md, tests/unit/transforms/occupations/test_occupation_distance.py, tests/unit/transforms/occupations/test_onet.py, tests/unit/pipelines/test_occupation_tasks_pipeline.py
      Rules:
      - Features (D-124): rows of the `task_domains` files with `Scale ID` = `onet_scale`, one feature per `Element ID`. `abilities` is `Abilities.txt` and `work_activities` is `Work Activities.txt` in `onet_acemoglu_autor/`, tab separated. SOC = first seven characters of `O*NET-SOC Code` without the hyphen, as an integer (111011); detailed codes are averaged with equal weights. "Recommend Suppress" is ignored.
      - SOC -> `occ2000` by `socwt` (`soc-census-weights.dta`); `occ2000` -> `occ1990dd` by Dorn's `occ2000_occ1990dd.dta` through `clean_dorn_table`, weights `lswt` by `occ2000` (`census-2000-1990dd-weights.dta`). The archive's `occ1990dd` column is not read. Each weighted mean runs over the units that have the feature. A repeated `occ2000` raises ValueError; `occ2000` codes without a target are dropped and logged.
      - `feature_distance` (reused in 92.5 and 92.6): only codes with every feature; each feature standardized without weights over them; distance = (1 - cosine) / 2, clipped to [0, 1], diagonal exactly 0. A constant feature raises ValueError.
      - All ordered pairs of the 330 codes, null (diagonal included) if either code is incomplete. Log warning `occupation_onet_missing` gives the table and the codes.
      Tests: both weighted means by hand with one unit missing; LV rows ignored; `.01` codes averaged into the SOC; Dorn's target wins over the archive's column; identical vectors 0, opposite 1; symmetry; rescaling a feature changes nothing; an incomplete code is null and outside the mean and sd; row count; each ValueError.
      Methodology: updated: config/cleaning/occupations/tasks.yaml (`task_domains: [abilities, work_activities]`, `onet_scale: IM`; D-124), config/cleaning/occupations/README.md
      **Done (2026-12-27):** as specified; the job file needed no change. On real data: 108,900 pairs, symmetric, zero diagonal, at most 0.93, null only for 349 and 415. Nearest to physicians are physicians' assistants (0.06), to truck drivers excavating machine operators (0.06) and bus drivers (0.07). Assumptions: a unit of zero weight does not count; a code at the mean of every feature would have no cosine and come out null, not guarded. Hand mutations that made tests fail: no scale filter, a plain mean for the weighted one, no division by the standard deviation, 0 for null in incomplete pairs, the constant-feature check off, the archive's mapping instead of Dorn's.

- [x] **92.3** *(M)* Required education and Job Zone from O*NET 31.1, codes with scores of their own.
      Depends on: 92.2.
      Files: src/transforms/occupations/onet31.py, src/pipelines/occupation_entry_pipeline.py, src/jobs/build_occupation_tasks.py, config/cleaning/occupations/README.md, tests/unit/transforms/occupations/test_onet31.py, tests/unit/pipelines/test_occupation_entry_pipeline.py
      Rules:
      - Scores by O*NET-SOC (D-126): `required_education` = mean of `Category` 1-12 weighted by `Data Value`, `Element ID` 2.D.1 of `education.csv`. Scales `RL` and `RQ` have the same 12 categories and are both read; an occupation in both raises ValueError; `job_zone` from `job_zones.csv`. A category outside 1-12 or a zone outside 1-5 raises ValueError. Files are read from `db_31_1_csv.zip`, folder `db_31_1_csv/`, with `zipfile`. Then an equal-weight mean to the six-digit SOC.
      - SOC -> 2018 Census code by `data/reference/occupations/occ2018_soc2018.csv` (`occ2018` Int64, `soc2018` String like `11-1011`; several rows per `occ2018` allowed). Trailing zeros and `X` of `soc2018` (`11-2030`, `15-124X`, `13-20XX`, `51-4XXX`) are cut to a prefix; an SOC goes to the longest matching prefix, a tie between two `occ2018` raises ValueError. Equal-weight mean over the SOCs with a score. A missing file raises FileNotFoundError naming the README.
      - 2018 Census code -> `occ1990dd` by the rows of `cps_occ1990dd.csv` with `start_year` = 2020. Weight = employment by source code from `occupation_cells` (`OCC`) of `silver/cps`, survey years `LINKED_YEARS`; all these years must exist. Codes without a score or without employment do not count. An `occ1990dd` left with no score is null.
      Tests: education mean by hand; both range errors; `.01` codes averaged; `11-2030` takes 11-2032 and 11-2033; a detailed row wins over a broad one; a tie is refused; employment weights by hand; null without a score; missing file or silver year named; pipeline with a small zip and the exact schema.
      Methodology: updated: config/cleaning/occupations/README.md (O*NET 31.1, CC BY 4.0 attribution, how `occ2018_soc2018.csv` is made; D-126)
      **Done (2026-12-27):** as above. Assumptions: a null category or zone counts as out of range; SOCs that match no 2018 code are dropped without a log (none in 31.1); the job writes the task tables before it reads the entry inputs.
      Hand mutations, each caught by a test: unweighted education mean; no longest-prefix filter; equal weights instead of employment; the both-scales check off; 2025 left out of the survey years.
      Real build: 330 rows, 26 null `required_education` and 25 null `job_zone`. The extra one is 473: its SOC 11-9013 has a Job Zone but no education data in 31.1. Physicians (84) 11.28, the mean of 11 physician SOCs and one surgeon SOC; family physicians alone have 10.87.

- [x] **92.4** *(M)* Merged occupations take the scores of their successor.
      Depends on: 92.3.
      Files: src/transforms/occupations/successors.py, src/transforms/occupations/onet31.py, src/pipelines/occupation_entry_pipeline.py, config/cleaning/occupations/tasks.yaml, config/cleaning/occupations/README.md, tests/unit/transforms/occupations/test_successors.py, tests/unit/pipelines/test_occupation_entry_pipeline.py
      Rules:
      - Only codes without a score of their own are filled, each measure separately (D-127).
      - Successor: the `OCC10LY` with the largest `weight` among rows of `silver/cps` 1968-2019 with that `occ1990dd_ly`, workers of last year (`WKSWORK2` 1-6), `NIU_OCC10LY` and null excluded from numerator and denominator. Its share must be >= `successor_min_share`; on a tie the smaller code wins.
      - Then the 2018 codes of `occ2010_occ2018.csv` for that 2010 code. The value is the mean of those with a score, weighted by the 2020-25 employment of 92.3. No such code means null.
      - `<measure>_filled` is true only where a value was filled, false otherwise (null codes included). Log event `occupation_successors` gives code, successor, share and filled or not.
      Tests: a code with its own score is never changed; share of exactly 50% fills, below does not; NIU excluded; tie; a split 2010 code gives the weighted mean; a part without a score is skipped; a successor without scores stays null with flag false; one measure filled while the other is direct.
      Methodology: updated: config/cleaning/occupations/tasks.yaml (`successor_min_share: 0.5`; D-127), config/cleaning/occupations/README.md
      **Done (2026-12-27):** as above; `occupation_tasks_pipeline.py`, its test and the job changed too (shared settings, config path). Assumptions: the weight is silver's `weight` (`ASECWT` with the 2014 split-sample adjustment, D-71); `occupation_successors` is logged once per measure and code without its own score.
      Hand mutations, each caught by a test: `>` for `>=` at the threshold; tie to the larger code; NIU kept; no worker filter; split parts weighted equally; own scores overwritten; flag true for an unfilled null.
      Real build: `job_zone` filled for 24 of 25 codes (349 stays null), `required_education` for 23 of 26 (349, 473 and 475 stay null: 31.1 has no education data for farmers, SOC 11-9013).

- [x] **92.5** *(S)* Knowledge distance from O*NET 31.1.
      Depends on: 92.4.
      Files: src/transforms/occupations/onet31.py, src/pipelines/occupation_entry_pipeline.py, config/cleaning/occupations/README.md, tests/unit/transforms/occupations/test_onet31.py, tests/unit/pipelines/test_occupation_entry_pipeline.py
      Rules:
      - Features: `knowledge.csv` of the zip, `Scale ID` = `onet_scale`, one per `Element ID` (33 in the real file, not enforced), mapped and filled as in 92.3 and 92.4. For filling, a code has its own scores only if every feature is present; otherwise its whole vector comes from the successor.
      - `knowledge_distance` by `feature_distance` of 92.2 (D-126). Filled codes enter the mean and sd (D-126).
      - `filled` is true if either code of the pair was filled.
      Tests: a filled code is at distance 0 from a successor with the same scores; a partly scored code takes the whole vector; `filled` in both directions; null pairs; exact schema and row count.
      Methodology: updated: config/cleaning/occupations/README.md (D-126)
      **Done (2026-12-27):** as above; `successors.py` got `fill_vectors`, with a test in `test_successors.py`. Assumptions: a complete vector has every `Element ID` that `knowledge.csv` holds on the scale; `occupation_successors` has the measure `knowledge`; an SOC tie found only in `knowledge.csv` stops the entry table too.
      Hand mutations, each caught by a test: scale filter removed; filling per feature; filled codes left out of the standardization; `filled` ignoring either side of the pair.
      Real build: 108,900 pairs, symmetric, zero diagonal, max 0.923, 24 codes filled, null only for 349. Physicians-nurses 0.02, physicians-programmers 0.67. A separate pandas calculation on the 305 unfilled codes agrees (correlation 0.997; the rest is the filled codes in the mean and sd).

- [x] **92.6** *(M)* Report: each measure on the other source.
      Depends on: 92.5.
      Files: src/transforms/occupations/task_checks.py, src/pipelines/occupation_task_report_pipeline.py, src/jobs/report_occupation_tasks.py, src/pipelines/occupation_tasks_pipeline.py, src/pipelines/occupation_entry_pipeline.py, config/cleaning/occupations/README.md, tests/unit/transforms/occupations/test_task_checks.py, tests/unit/pipelines/test_occupation_task_report_pipeline.py
      Rules:
      - RTI (D-125): `rti_onet` = z(`r_cog` + `r_man`) - z(`nr_cog_anal` + `nr_cog_pers`) - z(`nr_man_phys`), z without weights. Composites come from `onet_acemoglu_autor/onet-task-occ2000.dta`, only `occ2000` codes with all features in 92.2, averaged to `occ1990dd` with Dorn's table and `lswt`. `offshor` and `nr_man_pers` are not used.
      - DOT distance: `feature_distance` on `math`, `dcp`, `sts`, `finger`, `ehf` of `dot_alm/dot77-8090.dta` (code column `occ8090`), equal-weight mean to `occ1990dd` through the cleaned Dorn 1990 table (D-122).
      - O*NET 31.1 distance: the `task_domains` features from `abilities.csv` and `work_activities.csv`, mapped and filled as in 92.5 (D-124, D-127).
      - `correlations.csv`: `measure`, `left`, `right` (String), `n` (Int64), `correlation` (Float64, Pearson, unweighted). Rows: `rti` with `rti_onet`; `task_routine` with `r_cog`, `r_man`; `task_abstract` with `nr_cog_anal`, `nr_cog_pers`; `task_manual` with `nr_man_phys`; `task_distance` with `dot_distance` and with `onet31_distance`, each pair once (from < to). No threshold; the check distances are not written to silver. A missing silver table raises FileNotFoundError naming `src.jobs.build_occupation_tasks`.
      Tests: `rti_onet` by hand; an `occ2000` with composites but no features is excluded; 1990 codes averaged and 874 read as 873; pairs counted once, diagonal excluded; `n` with gaps; all rows present.
      Methodology: updated: config/cleaning/occupations/README.md (sources of the checks)
      **Done (2026-12-27):** as above; helpers of the two build pipelines became public so that the report reuses them. Assumptions: z uses the population sd; `measure` equals `left` in every row; 1990 codes without an `occ1990dd` are dropped and logged (633 and 863).
      Hand mutations, each caught by a test: a sign in `rti_onet`; `occ2000` codes without features kept; 874 not read as 873; the diagonal included; `n` over all rows.
      Real run: `rti` 0.48; `task_routine` 0.26 (`r_cog`) and 0.40 (`r_man`); `task_abstract` 0.70 and 0.55; `task_manual` 0.51; `task_distance` 0.48 with DOT and 0.86 with O*NET 31.1. The silver tables equal those of the code before this ticket within 1e-9; they are not byte-identical between runs.

- [x] **92.7** *(S)* Task panels of the diagnostic notebook. Written and run by the orchestrator, as 91.9 was.
      Depends on: 92.6.
      Files: notebooks/occupation_mapping.ipynb (local, not in git: D-15)
      Rules: reads the four tables, `correlations.csv` and `occ1990dd_group.csv` through `Settings`; no formulas of the measures. Panels: RTI by category with floored codes marked; DOT against O*NET; nearest and farthest occupations for 84, 178, 313, 337, 453, 804; required education and Job Zone by category; filled codes listed.
      Tests: none; it runs from top to bottom.
      Methodology: unchanged
      **Done (2026-12-27):** sections 7-11 of the notebook; it runs from top to bottom. 48 codes have a floored score. Median RTI over codes: 3.06 routine cognitive, 1.01 routine manual, 0.36 non-routine manual, 0.23 non-routine cognitive, -0.03 agriculture.

- [x] **92.R** *(S)* Review fixes of phase EP-92.
      **Done (2026-12-27):** round 1 (grade A-, 2 must-fix, 8 cheap-fix). New tests: `test_soc_scores_reach_the_census_code_by_socwt`, `test_an_soc_without_a_census_code_is_logged` (`test_occupation_tasks_pipeline.py`) and `test_rounding_does_not_leave_the_unit_interval` (`test_occupation_distance.py`). `knowledge_scores` is now `element_scores`; comments of `tasks.yaml` and the README corrected, no value changed.
      Hand mutations, each caught by a test: `socwt` replaced by 1; no clip to [0, 1]; no log of dropped SOC codes.
      Real build: tables unchanged within 1e-9. The archive SOCs 113040 and 191020 have no 2000 Census code; their own scores are not used, but their detailed codes are mapped, and only 349 and 415 end without a vector.
      Round 2 (the fixes only, grade A): no must-fix; 3 cheap-fix on wording, import order and line width.
