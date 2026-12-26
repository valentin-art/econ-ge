# Implementation plan

The order of work. The model is in `ARCHITECTURE.md`, decisions in `DECISIONS.md`, open
questions in `QUESTIONS.md`, ideas outside phases in `BACKLOG.md`. Tickets of open phases
are in `TICKETS.md`; a closed phase's tickets move to `docs/tickets/EP-n.md` and its report
is `docs/reports/EP-n.md`.

Each phase has a goal, scope, the decisions it rests on and a "Done when". A phase is one
branch `EP-n-<slug>` and one PR (D-10). A draft gets its EP number when it starts: the next
number after the highest `EP-` in `git log --all`.

Rules for every phase:
- one phase at a time; the next starts only when the previous one's tests are green;
- a rule goes into `src/cleaning/` (or `transforms/`) with its tests first, then the
  pipeline/job, then dbt;
- a methodology change (`config/cleaning/**`, `config/parsing/**`, `src/config/sources.py`)
  is named in its ticket and backed by a `DECISIONS.md` entry.

Phases before EP-73 ran without this plan; their history is in `git log` and the PRs.

---

## Phase EP-73. Agent workflow and project documents (closed, PR #20)

- **Goal:** the document structure and agent workflow of meal-planner/ha-wallet, adapted to econ-ge.
- **Scope:** `ARCHITECTURE.md`, `DECISIONS.md`, `QUESTIONS.md`, `TICKETS.md`,
  `BACKLOG.md`, `audit-plan.md`, this file; `CLAUDE.md`; `.claude/agents`, `.claude/skills`
  (`run-phase`, `run-audit`), `.claude/scripts` with tests; settings; the GitHub review prompt.
- **Decisions:** D-10 … D-13.
- **Done when:** `tests/unit/agent_tools` is green, `gate.sh` gives a correct verdict on a
  scratch change, and the user approves the setup.

## Phase EP-74. One import root after the EP-72 move (closed, PR #21)

- **Goal:** EP-72 (extractors moved to `src/extractors/{bea,cps,ipums}/`, merged with PR #20)
  imports them as `extractors.*`, which works only with `src/` on `PYTHONPATH`; make every
  import start with `src.` and tidy the leftovers.
- **Scope:** imports, monkeypatch targets, docstrings and `__init__.py` of the moved
  extractors; untrack `*.code-workspace` and `notebooks/`; close EP-73 in the documents.
- **Decisions:** D-14, D-15.
- **Done when:** `tests/unit` is green without `src/` on `PYTHONPATH` and no import of project
  code lacks the `src.` prefix.

## Phase EP-68. DuckDB warehouse over Parquet silver (closed, PR #22)

- **Goal:** finish D-7: dbt builds the marts in DuckDB, reading silver Parquet in place;
  Postgres leaves the project.
- **Scope:** redone on a fresh branch from main: the adapter swap of the old
  `EP-68-dbt-duckdb-external-parquet-source` commit and the DuckDB part of its stash (dbt
  sources and models, `Settings`, the Postgres load path, docker, the Dagster translator), then
  the documents. The IPUMS edits in that stash are out of scope.
- **Decisions:** D-7.
- **Done when:** `dbt parse` and `dbt run` build the marts from Parquet with no Postgres,
  `tests/unit` is green, and no code, config or document still needs Postgres.

## Phase EP-75. Housekeeping before new cleaning work (closed, PR #23)

- **Goal:** no dead code or stale leftovers in the way of the CPS cleaning phases.
- **Scope:** the pandas `src/harmonization/` modules (Q-4); the immutability of
  `CleaningContext` (Q-1); the IPUMS edits left in `stash@{0}` of the old EP-68 work and the
  old branch `EP-68-dbt-duckdb-external-parquet-source` (on the user's yes); `dbt/profiles.yml`
  out of `.gitignore` (it is tracked); `docs/harmonization_cleaning_plan.md` brought in line
  with the code: Block 1 is marked as implemented by steps in `src/cleaning/` (with
  references), "Design" rewritten for D-5 (each Block 2/3 item becomes a `Step` or a
  `FunctionStep` plus YAML, unless Q-4 says otherwise); its rules and gaps stay as they are.
- **Decisions:** D-2, D-5; needs Q-1, Q-4.
- **Done when:** the Q-4 answer is applied, `docs/harmonization_cleaning_plan.md` matches the
  code, and `tests/unit` is green.

## Phase EP-76. Provenance and data quality (closed)

- **Goal:** the methodology hash describes the run, and null `YEAR` follows one policy.
- **Scope:** `Pipeline.compute_hash()` over the step list, covering `FunctionStep` module
  files, sets `pipeline_hash` for every pipeline (D-18); null-`YEAR` rows in `TopcodeAdjuster`
  and `DeflatorMergeStep` raise, changed together (D-19).
- **Decisions:** D-5, D-6, D-18, D-19.
- **Done when:** changing a `FunctionStep`'s function or a directly built pipeline's steps
  changes the hash, and both steps treat null `YEAR` by the chosen policy, pinned by tests.

## Phase EP-77. Data layer contract

- **Goal:** one written contract for the data layers (raw, bronze, silver, gold, model input,
  outputs), shared by BEA, CPS (IPUMS), PSID and the models (Acemoglu–Autor style first, an
  own GE model later), fixed before CPS silver is built.
- **Scope:** `DECISIONS.md` entries for the layer answers agreed on 2026-12-23;
  `ARCHITECTURE.md` «Data flow» rewritten as a layer table (what each layer may and may not
  do, its grain, its code); D-7's «features from Gold/Silver» superseded; the drafts below
  updated to name the layer their work lands in; `Settings.paths.external` → `raw` and
  `features` → `model_input` renamed in code, tests and docs, with the Dagster asset and
  `src/features/bea/` → `src/transforms/bea/` (D-23); raw manifests store relative paths (D-29).
- **Decisions:** D-7, D-20…D-29.
- **Done when:** `ARCHITECTURE.md` states the contract, every draft phase names its layer, and
  the rename passes gate; moving the existing `data/` folders is a manual step for the user.

---

Drafts, in the order agreed with the user on 2026-12-23; each is one PR under the
`run-phase.env` limits.

## Phase EP-78. CPS silver end to end (closed)

- **Layer:** silver (CPS person × survey year) and gold staging. Asks Q-10 (the universe) first; then `survey_year`/`income_year` (D-27), the core columns (D-28), renaming the UPPERCASE derived columns, and keeping `INCWAGE`/`AGE` beside topcoded values with a row-level topcode flag.
- **Goal:** CPS reaches the warehouse the way BEA does, with today's `pipeline.yaml`; the
  later cleaning phases then add steps to a working path.
- **Scope:** a `src/jobs/` job and `src/pipelines/` pipeline: bronze → cleaning pipeline →
  silver Parquet with a CPS silver schema in `src/schemas/silver/`; Dagster assets; a dbt
  source and a staging model. No new cleaning steps. At the size limit: `architect` may split
  it into two phases (job and schema; Dagster and dbt).
- **Decisions:** D-3, D-7, D-20, D-27, D-28, D-30..D-35; Q-15 is settled by ticket 78.1.
- **Done when:** the job is tested on synthetic bronze, `dbt parse` passes with the new
  source, both Dagster code locations import, and the user materialises it once on real data.

## Phase EP-79. CPS wage sample (closed)

- **Layer:** silver; the sample is boolean flags, not dropped rows (D-20). Asks Q-6 and the flag naming.
- **Goal:** the wage sample of `cleaning_architecture.md` stages C–D.
- **Scope:** `AllocatedEarningsFilter` on `QINCWAGE`, whose presence depends on the extract
  (absent → a provenance flag, not an error; gap #2 of `docs/harmonization_cleaning_plan.md`);
  the wage-sample `CLASSWLY` filter as Q-6 decides. Porting source: `aa_clean/`
  (`docs/aa_clean_cleaning_procedures.md`), `docs/harmonization_cleaning_plan.md` Block 2.
- **Decisions:** D-2, D-5, D-6, D-20, D-39..D-43 (Q-6, Q-9 and the phase's Q-A..Q-C settled).
- **Done when:** the steps run from `pipeline.yaml` on synthetic data, each rule is pinned by a
  test with hand-worked values, and `RunReport` shows the per-year branches taken.

## Phase EP-80. CPS education bridge

- **Layer:** silver; produces `educ4` (D-28).
- **Goal:** one 4-level education variable across the pre/post-1992 `EDUC` coding.
- **Scope:** the bridge step and its crosswalk, the first one loaded through
  `CleaningContext` (`cleaning_architecture.md` §6.2), which the occupation mapping reuses.
- **Decisions:** D-5, D-6; needs the level boundaries (asked at the start).
- **Done when:** every sample year maps, unmapped codes are counted in the `StepReport`, and
  the mapping is pinned by tests.

## Phase EP-81. CPS hours, full-time full-year and experience

- **Layer:** silver values and flags (D-20); one methodological block with EP-82, planned together.
- **Goal:** `cleaning_architecture.md` stage E for survey years 1976+, plus `race3`,
  `educ_years`, `pexp` for all years.
- **Scope:** `RangeCheck` (`usual_hours`, `weeks_worked`), hours topcode 98, weeks/hours
  allocation flags, `race3`, multi-key `CrosswalkMap` and `educ_years`, `pexp`, `full_year`,
  `full_time`, `full_time_self`, labour-supply weights.
- **Decisions:** D-48..D-52, D-54.
- **Done when:** the steps run from `pipeline.yaml` on synthetic data and each rule is pinned
  by a test with hand-worked values.

## Phase EP-82. CPS pre-1976 bridges

- **Layer:** silver; weeks and hours for survey years 1962–75 from 1976–78 donors.
- **Goal:** aa_clean's pre-1976 weeks bridge and hours imputation under D-34.
- **Scope:** `CleaningContext.donors` and the runner's year order, stale-donor error and
  `--with-donors`; `nilf`; `bridge_weeks_aa_cell_means`; `impute_hours_aa_regression`; `full_time` option (`BandFlag.null_where`);
  `_PRE1976_FITS.json`.
- **Decisions:** D-53, D-56, D-57.
- **Done when:** a synthetic pre-1976 year comes out of `pipeline.yaml` with bridged weeks
  and hours. Manual (user): bronze check, a full silver rebuild, a count of `AHRSWORKT` by
  year, a read of `_PRE1976_FITS.json`.

## Phase EP-83. CPS real wages

- **Layer:** silver real wages (D-26, D-54).
- **Goal:** silver carries real weekly and hourly wages with aa_clean's wage flags.
- **Scope:** the deflator past income year 2008, base year (1990 `REF_YEAR` vs 2008), PCE vs
  CPI, Q-7, aa_clean §12.2–12.4 wage flags, `INCWAGE` vs `incer1+incwg1`.
- **Decisions:** D-26, D-54; the answers to this phase's questions.
- **Done when:** a synthetic year comes out of `pipeline.yaml` with real wages and wage flags
  over the full sample window, pinned by tests. Manual (user): a full silver rebuild
  and a read of real wage means by year.

## Phase EP-84. CPS wage marts

- **Layer:** gold: intermediate models apply the silver flags, marts aggregate with the source weights (D-20, D-27).
- **Goal:** the wage and labour-supply inputs of a Katz-Murphy type model as dbt marts.
- **Scope:** real weekly and hourly wages, weighted cell means by year × sex × education ×
  experience; hours by single year of experience; sample settings in dbt `vars`. In silver: the
  PCE table and the 1988+ wage allocation flag.
- **Decisions:** D-7, D-20, D-49, D-65..D-73.
- **Done when:** `dbt parse` passes, the marts have schema tests and pinned SQL tests, and the
  user runs them once on real data, before the PR.

## Phase EP-85. Model layer

- **Layer:** model input and outputs: a frozen Parquet snapshot of gold marts with a manifest (D-22), a model run, its results read back by dbt.
- **Goal:** a model is pure functions with no knowledge of the framework, and one connector
  runs it on gold marts.
- **Scope:** `src/models/`, the mart export with a manifest, the connector, a CLI job, the dbt
  read-back, Dagster assets, and `college_gap` as the first model.
- **Decisions:** D-3, D-20, D-22, D-27, D-74..D-78.
- **Done when:** `college_gap` runs from the marts to stored results with one command and as a
  Dagster asset; a new model needs only its module and a YAML file to run and be stored (a dbt
  view over its results is optional); tests pin the formulas; the user's run on real data gives
  a gap of 0.386 in 1980 and 0.70 in 2008 (`docs/reports/EP-84.md`), before the PR.

## Phase EP-86. Configurable education grouping

- **Layer:** silver schema and `pipeline.yaml`, dbt staging to marts, the `college_gap` model.
- **Goal:** one interface for education crosswalks: the crosswalk is chosen in `pipeline.yaml`,
  and everything after it reads a neutral column. `educ5` becomes the default, `educ4` stays
  as the alternative.
- **Scope:** `cps_educ_educ5.csv`; a neutral `educ_group` column in place of `educ4` in silver,
  the wage sample, the marts and the model; the name of the grouping travels with the data, so a
  model cannot read code 4 of one grouping as code 4 of the other. Katz-Murphy is the next phase.
- **Decisions:** D-45 (revised here), D-46, D-47, D-67, D-69, D-73, D-74, D-79..D-81. The user (2026-12-25):
  the choice is made in `pipeline.yaml`, silver holds one grouping at a time; before survey year
  1992 `EDUC` 110 and 121 (4 and 5 years of college) are group 4 and 122 (6 and more) group 5.
- **Done when:** switching the grouping is an edit of configuration only, tests pin both
  crosswalks and the guard against a wrong grouping, and the user has rebuilt silver and the
  marts on `educ5` and reviewed the new `college_gap`.

## Phase EP-87. Trial Katz-Murphy model

- **Layer:** dbt marts and the model layer, on the EP-85 connector.
- **Goal:** estimate the Katz-Murphy equation on our marts as close to the literature as the data
  allow, with the methodological variants as YAML settings.
- **Scope:** experience to 48 years in the marts and a wage-cell mart; predicted wages and hours
  weights in `college_gap`; relative supply in efficiency units; OLS with trend variants and
  windows; runs `katz_murphy_aa` and `katz_murphy_akk` with the published numbers beside ours;
  a dbt view. A silver rebuild for `EDUC` 73 (D-89). Region and the GE model are not in scope.
- **Decisions:** D-67, D-69, D-73, D-74, D-79, D-81, D-82..D-90.
- **Benchmark:** Acemoglu and Autor (2011, table 8), 1963-1987: supply -0.612, trend 0.027; Autor,
  Katz and Kearney (table 2), 1963-1987: supply -0.638, trend 0.026.
- **Done when:** tests pin the predicted wages, supply and the regression on hand-computed data; a
  variant is an edit of YAML only; the wage marts keep their values under `floor` rounding (D-88);
  and the user reviews one real run against the published estimates and the year-by-year series of
  Acemoglu and Autor.

## Phase EP-88. Configurable silver contract

- **Layer:** extraction request, cleaning pipeline, silver schema, dbt staging.
- **Goal:** make the framework less dependent on the data: the user chooses the microdata
  variables and the cleaning steps, also for research that is not about income.
- **Scope:** one config and one silver folder per research; the extraction request in YAML; function
  steps over columns; a general silver check of the key and the weight; neutral column
  descriptions; a copy of the config beside silver; a report of changed numbers on a rebuild;
  `select *` in staging. Left out: gold (EP-89), BEA silver (D-24), new cleaning methods, the
  IPUMS download itself.
- **Decisions:** D-92 to D-99.
- **Done when:** a second config folder, with its own variables and steps and without income,
  education or experience, runs from bronze to its own silver folder without code edits; the
  extraction request is a YAML file; each silver year names the config copy that built it; a run
  warns when a folder mixes versions or a rebuild changes numbers; after one full rebuild the
  Katz-Murphy silver and marts are unchanged.

## Phase EP-89. Gold tables from YAML

- **Layer:** dbt sources, staging and marts; the model-input manifest.
- **Goal:** a new user gets from silver to the tables of a model by declaring them in YAML, without
  SQL and without editing dbt files. The approach is proven first on the trial Katz-Murphy model.
- **Scope:** `config/gold/<name>.yaml` per research: its silver folder and its tables; a table has
  cells and blocks of `include`/`exclude` flags, a weight and statistics (mean, mean of the log,
  total). The source and staging of a new silver folder are created from the file; the manifest
  names only the silver its marts read. Left out: medians and percentiles, comparisons between
  cells, flags against a mean over several years (`BACKLOG.md`), moving the Katz-Murphy sample
  settings or `int_cps_wage_sample` to YAML, sources other than CPS.
- **Order:** a copy of `cps_wage_cells` first, beside the SQL mart; then `cps_labor_supply` without
  `ftfy_equivalent`, which no model reads; then a Katz-Murphy run on both copies; then a synthetic
  non-income research. If a copy needs a formula in the YAML, stop and ask the user.
- **Decisions:** D-100 to D-102; Q-11 to Q-13 are settled with the tickets.
- **Done when:** the copies built from YAML equal the SQL marts, which are unchanged; a Katz-Murphy
  run on them gives the same estimates; the synthetic research gets a table from YAML alone; a
  missing column, also one missing from a single year's file, fails by name.

## Phase draft: Occupation mapping

- **Layer:** silver; produces `occ_quadrant` (D-28), the crosswalk is a side input under `config/`.
- **Goal:** OCC → task-quadrant mapping as a cleaning step with a crosswalk in `config/`.
- **Scope:** crosswalk loading in `CleaningContext`, an `OccMapping` step, tests.
- **Decisions:** blocked on Q-5. The user answers it at the start of this phase, with the number of
  occupation groups and whether task measures are needed; it does not wait for the GE model
  specification, which comes later (D-91).
- **Done when:** every sample year maps to a quadrant with documented coverage gaps.

## Phase draft: Topcodes and labour-supply methodology

- **Layer:** silver topcodes (`config/cleaning/cps/topcode/`), gold labour supply.
- **Goal:** settle the topcode values and the methodology of labour supply once the trial model
  runs (the user's decision, 2026-12-25).
- **Scope:** per-year topcode multipliers 1962–2009 and thresholds 2010–2025 from the IPUMS
  "Income Top Codes" table (D-59); the `SRCEARN` wage codes and the missing codes of
  `INCLONGJ`/`OINCWAGE`; why the allocated share of wage workers halves at survey year 1988
  (17% to 9%), where the flag changes source (D-66); why hours rise by 8.5% in income year 1965; the labour-supply choices of D-69; a silver flag for unpaid family workers in place of the
  raw `classwly` = 29 in `int_cps_wage_sample`. Until then every year through 2009
  uses 1.5, and from 2010 there are no topcode flags and no hourly cap, so mean wages may jump
  at 2009/2010.
- **Decisions:** D-59, D-63, D-64, D-69; the user's choices at the start. Needs a trial model.
- **Done when:** every survey year has a checked multiplier and threshold, and the
  labour-supply choices are recorded as decisions.

## Phase draft: Data methodology documentation

- **Layer:** documents only, bronze to marts.
- **Goal:** one place that describes how the data are cleaned and processed, for a reader who does
  not know the code. After the other data phases drafted above (the user's decision, 2026-12-25).
- **Scope:** per source and stage: universe, weights (the 2014 split sample, D-71), education
  (D-45, D-72), hours and weeks, wages, topcodes, allocation, deflators, samples and coverage gaps,
  each with its reason, source and effect; departures from `aa_clean`. Built from `DECISIONS.md`,
  `ARCHITECTURE.md`, the phase reports and `docs/*.md`, which it replaces where they overlap.
- **Decisions:** the user's choice of format and audience at the start. Needs a trial model.
- **Done when:** every cleaning and sample rule in the code is described there once, with its `D-n`.

## Phase draft: GE model specification

**Do not start before every phase above is closed and the inputs below exist (D-91).** This is the
general-equilibrium model of the project, not the Katz-Murphy model, which was EP-87.

- **Layer:** model input: a frozen Parquet snapshot of gold marts with a manifest (D-22); revisits the BEA silver exception (D-24).
- **Goal:** a written spec of the GE model from which the model-code phases are sliced.
- **Needs first:** the drafts above, occupations included; the further data sources the model
  uses; the framework generalised to them; the data harmonised across sources. The sources,
  the generalisation and the harmonisation get their own phases, not drafted yet.
- **Scope:** documents only: equations, parameters, calibration targets, and the marts the
  model needs as input.
- **Decisions:** the user's research choices, D-91.
- **Done when:** the user approves the spec and the first model-code phase is drafted from it.
