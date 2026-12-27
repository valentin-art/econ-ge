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

## Phase EP-93 — Data methodology documentation

Commit prefix: `EP-93`. Decisions: D-129 (documents in `docs/methodology/`, for an economist), D-130
(methodological rules leave `ARCHITECTURE.md`), D-131 (the BEA method as it stands; a small rule without
an entry cites its place in the code). `cps` keeps the 1.5 multiplier through 2009 (D-107).

- [x] **93.0** *(S)* Recorded the decisions, the phase and its tickets.

Every ticket: the orchestrator writes; `code-reviewer` checks the text against the code and configs, not
only against `DECISIONS.md`. Each ticket adds its rows to `rule-index.md`. Do not edit
`src/cleaning/{custom_functions,wages,pre1976}.py` or `src/cleaning/functions/*.py`, even a comment:
their file hash is part of `pipeline_hash`.

- [x] **93.1** *(M)* Start `docs/methodology/` with the README and the BEA document.
      Files: docs/methodology/{README,rule-index,bea-capital}.md; delete
      docs/bea_silver_derivations.md; ARCHITECTURE.md (lines 111, 338), audit-plan.md (165),
      dbt/models/sources.yml (21, 120), dbt/models/marts/economy/bea_capital_services.sql (7, 13),
      src/pipelines/{bea_silver,bea_extract,bea_parse}_pipeline.py, src/jobs/transform_bea_silver.py,
      src/schemas/silver/bea_silver.py (comments, docstrings and descriptions only)
      Rules:
      - README: reader, conventions (survey and income year, nulls and flags, UPPERCASE source codes),
        the table of `cps` against `inequality`, the form of a rule, where the old files went.
      - BEA (D-131, D-24): all formulas moved; added the NIPA and FAA lines, the window and the edge years
        of the 3-year average, the asset list with rates and buckets, the mart columns. Where no
        reason was recorded, the text says so.
      - Stated as they are: communication structures are IT; the stock covers all private
        nonresidential assets, while T11600 is nonfarm nonfinancial, so the scopes do not match.
      - No reference is left to `bea_pipeline`, `build_ces_capital_inputs`,
        `diagnostics.net_cost_rate_negative` or `docs/3b_dbt.md`, none of which exists.
      Read: src/config/sources.py, src/parsers/bea/asset_dim.py, src/transforms/bea/*.py,
      src/pipelines/bea_silver_pipeline.py, stg_bea_nipa.sql, bea_capital_services.sql
      Tests: none new; gate.sh (dbt parse); each formula compared with its function; grep of the four
      dead names and of the deleted file
      Methodology: unchanged; src/schemas/silver/bea_silver.py: docstring path only
      **Done (2026-12-27):** the README, the index and the BEA document; the old file is deleted and its links
      are updated. Added beyond the ticket, from reading the code: total rental income matches NOS plus depreciation
      only approximately, `capital_deepening` mixes base years, and the source of the R&D rates is not recorded.
      The asset table was generated from `ASSET_DIM_RAW`. No new rule in code, so no mutations.

- [x] **93.2** *(M)* Describe the CPS sample, weights, education and experience.
      Files: docs/methodology/{cps-sample-and-weights,cps-education-experience,rule-index}.md;
      delete docs/aa_clean_ipums_variables.md
      Rules:
      - Universe (D-30), 2014 split (D-71), 1966 weights not halved (code; EP-84 report), class of
        worker (D-39, D-40, D-44), sex and age (D-32, D-33), race (D-51, D-55; provisional, Q-9).
      - Gaps: survey 1963 has no education, so income year 1962 is in no mart.
      - `EDUC` before 1992 and from 1992 with full code tables; 73 is some college (D-89); 120 is
        unmapped in educ5 (D-86); years of schooling and potential experience (D-51).
      - The mapping of aa_clean fields to IPUMS, corrected: `incwg1` is `OINCWAGE`, `incer1` is
        `INCLONGJ` (D-59).
      Read: cps/pipeline.yaml:12-129, custom_functions.py, crosswalk CSVs, extract.yaml of both,
      reports EP-80, EP-81, EP-84, EP-87
      Tests: none; code tables compared with the CSVs
      Methodology: unchanged
      **Done (2026-12-27):** both documents; the variable list is deleted and its corrected mapping moved. The code
      tables are generated from the crosswalk CSVs. The mapping covers only fields that a rule reads. No new rule in
      code, so no mutations.

- [x] **93.3** *(M)* Describe CPS weeks, hours and the pre-1976 bridges.
      Files: docs/methodology/{cps-labour-supply,rule-index}.md
      Rules:
      - Ranges, missing codes, hours cap 98 (D-48); full-year, 35 hours, `FULLPART` (D-49, D-58).
      - Donors 1976-78 (D-53, D-56 to D-58): cell means of weeks are unweighted (the EP-82 report
        says weighted; the code and D-53 do not), the hours regression is weighted; regressors,
        brackets, clipping to [1, 98], cases left null.
      - Allocation of weeks and hours (D-50); the three labour weights (D-52).
      Read: cps/pipeline.yaml:208-312, pre1976.py, range_check.py, band_flag.py,
      membership_flag.py, derived_weights.py, allocation/{weeks,hours}.yaml, reports EP-81, EP-82
      Tests: none; regressors and brackets compared with pre1976.py
      Methodology: unchanged
      **Done (2026-12-27):** the document. The EP-82 report calls the cell means of weeks weighted; the document
      follows the code, and the report stays as history. No new rule in code, so no mutations.

- [x] **93.4** *(L)* Describe CPS wages, deflators and top values.
      Files: docs/methodology/{cps-wages,cps-top-values,rule-index}.md;
      docs/aa_clean_cleaning_procedures.md (lines 1116-1117 and 1140 only);
      config/cleaning/cps/topcode/{wage,wage_longest_job,wage_other}.yaml and
      config/cleaning/{cps,inequality}/pipeline.yaml (comments only)
      Rules:
      - Annual wage before and from 1988 (D-59, D-70), allocation by component (D-41, D-42, D-66), PCE
        2008 = 1 (D-60, D-63, D-65), CPI merged but unused, rates and both low-wage pairs (D-61,
        D-62, D-110).
      - `cps`: thresholds, 1.5 in every year through 2009 (D-107), rate flags, hourly cap at
        limit/1400; from 2010 no thresholds and no flags, values as delivered.
      - `inequality` (D-107 to D-110): thresholds and the 1968-75 exception, `>=` but `>` in 1996-2010,
        tail fit and draw, borrowed alpha, swap join and its 3% limit, hourly cap setting.
      - Comments: the topcode files say that 1.5 through 2009 is final (D-107) and that `cps` has no
        thresholds from 2010 by choice; 25,000 is confirmed; both pipeline.yaml drop the codebook TODO.
      Read: wages.py, functions/top_values.py, topcode_adjuster.py, topcode/*.yaml and deflators of
      both, inequality/pipeline.yaml:131-271,414-450, swap_values.py, reports EP-83, EP-84, EP-90
      Tests: none new; threshold tables compared with the YAML; `git diff` of the five YAML files shows
      comment lines only; uv run pytest tests/unit/cleaning -q
      Methodology: unchanged; the five YAML files above, comments only (D-107)
      **Done (2026-12-27):** both documents; five YAML files changed in comments only (the parsed content of
      all cleaning YAML has the same hash before and after). The factor 1.5 is described as final. The two pipeline.yaml
      TODOs are closed by the codebook check recorded in the EP-90 phase text; that text confirms the missing code
      99999999 only, so the comment names only it. No new rule in code, so no mutations.

- [x] **93.5** *(M)* Describe the CPS gold samples and tables.
      Files: docs/methodology/{cps-gold-tables,rule-index}.md
      Rules:
      - The weekly, hourly and labour samples condition by condition, with null handling (D-67 to
        D-69, D-73); each of the 11 settings, its default and values.
      - Experience: nearest year, 0-48, ten-year bins to 39 (D-83, D-88); cells, weights and
        statistics of each mart; 2080 hours.
      - Thin and empty cells; the YAML tables and their null rule (D-100 to D-104).
      Read: cps_wage_sample.sql, int_*.sql, marts/labor/*.sql, dbt_project.yml, config/gold/*.yaml,
      reports EP-84, EP-87, EP-89
      Tests: none; all 11 vars present
      Methodology: unchanged
      **Done (2026-12-27):** the document, with every one of the 11 settings. The count of thin cells is quoted from
      the EP-84 report, before experience was extended to 48 years. No new rule in code, so no mutations.

- [x] **93.6** *(L)* Describe occupations in one document.
      Files: docs/methodology/{occupations,rule-index}.md; config/cleaning/crosswalks/README.md,
      config/cleaning/occupations/README.md
      Rules:
      - Part 1 (D-112, D-113, D-116 to D-123): route by period, fills, NIU and military codes, five
        categories, ambiguity, coverage, mobility and its unusable years.
      - Part 2 (D-114, D-124 to D-128): RTI and floor, both distances, entry measures, successors,
        null codes, checks, limits of use.
      - Both READMEs stay, because the code and tests name them. They keep files, commands, inputs,
        sha256, licences, citations and log events, and link here for the meaning of the rules.
      Read: both READMEs, crosswalk.py, tasks.py, onet.py, onet31.py, distance.py, successors.py,
      mobility.py, report.py, crosswalk.yaml, tasks.yaml, reports EP-91, EP-92
      Tests: uv run pytest tests/unit/pipelines/test_occupation_crosswalk_pipeline.py
      tests/unit/pipelines/test_occupation_entry_pipeline.py -q
      Methodology: unchanged; the two README files under config/cleaning/ lose the moved text
      **Done (2026-12-27):** the document; both READMEs keep what is needed to run the jobs and link to it. The correlation
      of the task distance with DOT is given as 0.48, the final report of EP-92. No new rule in code, so no mutations.

- [x] **93.7** *(M)* List the departures from `aa_clean`, delete the old plans, check coverage.
      Files: docs/methodology/{departures-from-aa-clean,README,rule-index}.md; delete
      docs/harmonization_cleaning_plan.md, docs/cleaning_known_issues.md; QUESTIONS.md (9-10),
      BACKLOG.md, README.md
      Rules:
      - One line and a link per departure, no rule restated: universe; 1966 weights; `EDUC` instead of
        `HIGRADE`; no second NILF constant; AHRSWORKT 99 in 1964-67; the 3.615 typo; hourly cap in every
        year with a threshold; allocation codes 2 and 3; PCE vintage; no `agely`, `phh`, student flag.
      - BACKLOG.md gets: `QOCC`/`QOCCLY` flags; a weeks bridge shared with PSID; `INCWAGE` values of
        99,900 in 1962-64 against the `cps` threshold of 90,000; the comments at asset_dim.py:18,
        sources.py:87-88 and output_value.py:3-5, which contradict the code (see bea-capital.md).
      - Coverage check, first run, one-off commands:
        1. each step name of both pipeline.yaml has exactly one row in rule-index.md;
        2. so do the 11 dbt vars, the BEA constants of sources.py, the keys of tasks.yaml and
           crosswalk.yaml, and each mart;
        3. every methodological `D-n` in force is cited in docs/methodology/; a replaced one appears
           only as "replaced by";
        4. no deleted file name outside DECISIONS.md, implementation-plan.md, TICKETS.md,
           docs/reports/, docs/tickets/ and the README table of old files; all relative links resolve;
        5. `code-reviewer` goes from each index row to the text: the rule is there, correct, and
           described once.
      Tests: the coverage check
      Methodology: unchanged
      **Done (2026-12-27):** the document of departures; both plans deleted, with their rows in the README table.
      First coverage check: every step of both `pipeline.yaml` has a row in rule-index.md. `core_demographics` has one
      per column, and the three topcode steps one per research; `cps_universe_and_topcode` is the name of the
      pipeline, and `wage`, `longest_job_wage`, `longest_job_not_wage`, `other_wage` are tails inside a step. All 11
      dbt vars, the marts and the keys of the occupation settings are there. Constants without a row are not rules of
      the data: unused (`NOS_LINE_CORP`, `NOS_LINE`, `VA_TABLE_PRICE`), lists of tables, and parsing or extraction
      ranges. D-103 and D-121 are not cited, because they concern the build and the repository, not the method. Three
      links in docs/ipums_bronze_cli.md, broken before the phase, are fixed. Point 5 is done by the review of the
      whole phase, with 93.8.

- [x] **93.8** *(M)* Replace the method text of `ARCHITECTURE.md` with links (D-130).
      Files: ARCHITECTURE.md, CLAUDE.md, DECISIONS.md and QUESTIONS.md (header lines 3-4 only),
      .claude/agents/{architect,docs-keeper}.md, .claude/skills/{run-phase,run-audit}/SKILL.md,
      .claude/review_code.prompt.md, docs/instructions/cleaning_architecture.md (382)
      Rules:
      - ARCHITECTURE.md:178-281: rules go; steps, hashes, donors, run commands and the column
        contract stay. Before a sentence goes, its rule has a row in rule-index.md. The wrong text on
        the 1.5 multiplier (203-204) goes with them.
      - Lines 299-300: `cps` awaits no multipliers or thresholds (D-107); the CPI gap stays. Line 337:
        `run_sanity_checks` exists, but nothing calls it.
      - Everywhere the workflow sends a rule to ARCHITECTURE.md, a methodological rule now goes to
        docs/methodology/ (CLAUDE.md:165,173,176; run-phase SKILL.md:81; run-audit SKILL.md:38;
        the two headers). The architect and the review rubric read it too; docs-keeper reports
        stale methodology but does not edit it.
      - The coverage check of 93.7, all five points, runs again and passes. Its result goes into
        docs/reports/EP-93.md.
      Tests: the coverage check; the before/after check of `.claude/` changes that CLAUDE.md requires
      Methodology: unchanged
      **Done (2026-12-27):** `ARCHITECTURE.md` keeps the steps and links to the rules; the workflow, the agents and
      the review rubric send methodological rules to docs/methodology/. The sentence on predicted hours in
      cps-labour-supply.md now says that it holds for cells with donors. Coverage: points 1–4 pass again; point 5 is
      the review of the phase. Check of the `.claude/` changes: one `architect` task (two rule changes, `cps` topcodes
      after 2009 and hours before 1976), one run on Sonnet per version. Before: 89.0k tokens, 45 tool calls, 101 s.
      After: 89.9k, 40 calls, 89 s. Both answers name the same rules, decisions and files. The old copy had to work
      around two contradictions in `ARCHITECTURE.md`, which are now gone.

- [x] **93.R** *(S)* Review fixes of phase EP-93.
      Round 1 (grade A-): 3 must-fix, 5 cheap-fix, 1 defer, 1 decision. Files: docs/methodology/, DECISIONS.md,
      two comments in config/cleaning/cps/topcode/, three instruction files in .claude/.
      **Done (2026-12-27):** D-132, `cps` has no thresholds from 2010 (the user chose to record the behaviour).
      Must-fix: the age ceiling does not make years comparable; five missing departures from `aa_clean`; one
      pair of correlations of DOT with O*NET, that of EP-92. Cheap-fix: null weeks and hours without `race3`;
      criteria of ambiguous codes; False values of the work flags; where an audit writes an engineering rule;
      the reference in architect.md. No code changed, so no tests and no mutations. The three wording fixes in
      .claude/ had no before/after run of their own.
      Round 2 (grade A-): 1 must-fix, 1 cheap-fix. The college premium is given by survey year; D-62 names D-132.
