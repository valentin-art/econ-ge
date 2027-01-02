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
- **Decisions:** D-100 to D-105.
- **Done when:** the copies built from YAML equal the SQL marts, which are unchanged; a Katz-Murphy
  run on them gives the same estimates; the synthetic research gets a table from YAML alone; a
  missing column, also one missing from a single year's file, fails by name.

## Phase EP-91. Occupation mapping

- **Layer:** silver; the code tables are side inputs under `config/cleaning/crosswalks/`.
- **Goal:** `OCC` and `OCCLY` in one occupation classification and five task categories.
- **Scope, detailed codes** (D-112, D-117): `occ1990dd` for survey years 1968–2025, with a column naming
  the source classification. Dorn's crosswalks through 2019, our own table for the 2018 codes from
  2020; codes missing from Dorn's files go through `OCC90LY`.
- **Scope, categories** (D-113, D-116, D-119): non-routine cognitive, routine cognitive, routine manual,
  non-routine manual, agriculture; `OCC` from 1962, `OCCLY` from 1963. The coarse codes before 1968
  need one table for `OCC` and another for `OCCLY`: the two lists differ.
- **Scope, ambiguous codes** (D-118): a flag with selectable criteria, among them the double-coded sample
  of Census Technical Paper 59, so that an analysis can leave such codes out. The harmonized code
  itself is never changed by it.
- **Scope, checks:** tests of the crosswalks (each code and year has exactly one target, the target
  exists, no code of the data is left out silently); a report of coverage and category shares, and of
  occupational mobility at each classification change, within an interview (`OCCLY` → `OCC`) and
  between two surveys (`CPSIDP`, D-120).
- **Scope, notebook:** a new, small diagnostic notebook in `notebooks/` (local, not in git: D-15) that
  reads silver and the side tables and holds no mapping logic: coverage by year and classification;
  shares of the five categories with the classification changes marked; the largest jumps of single
  `occ1990dd` codes; the share of ambiguous codes; mobility by both measures.
- **Out of scope:** routineness and distance (D-115, the draft below); detailed occupations before
  1968; a correction of the 1983 break with Census Technical Paper 59, unless calibration needs it; a
  correction of mobility for coding errors (`BACKLOG.md`, "Occupations").
- **Decisions:** D-112, D-113, D-115 to D-123.
- **Context:** `plans/occupation-mapping.md` (local, not in git): sources and links, measurements,
  risks. Raw files: `data/raw/occupations/`.
- **Done when:** every worker of 1962–2025 (`OCC`) and 1963–2025 (`OCCLY`) has one of the five
  categories or a documented gap; from 1968 also `occ1990dd`; the shares at each classification
  change and the mobility by both measures are reported, with the years `CPSIDP` cannot link named as
  gaps; the crosswalk tests pass; ambiguous codes carry the flag; the diagnostic notebook runs from
  top to bottom.

## Phase EP-92. Occupational tasks

- **Layer:** silver; side tables keyed to `occ1990dd`, in `silver/occupations/` (D-128).
- **Goal:** routineness of occupations, the distance between them, and the requirements to enter them.
- **Scope, routineness:** RTI from DOT 1977 with the floor of CPS 1980 (D-125).
- **Scope, distance:** task distance from the O*NET scores of the Acemoglu–Autor archive (D-124).
- **Scope, entry:** required education, Job Zone and knowledge distance from O*NET 31.1, with merged
  occupations filled from their successor and flagged (D-126, D-127).
- **Scope, checks:** RTI on O*NET, distance on the five DOT indices and on O*NET 31.1, as a report.
- **Scope, notebook:** task panels of the local diagnostic notebook (D-15): routineness by category, DOT
  against O*NET, the nearest and farthest pairs of well-known occupations, entry requirements.
- **Out of scope:** a 5×5 matrix of the categories (moved to the GE model draft); a directed cost of moving; observed flows; the 1980
  Census (`BACKLOG.md`).
- **Decisions:** D-114, D-115, D-124 to D-128.
- **Context:** `plans/occupation-mapping.md`, sections 4 and 5 (local, not in git). Raw files are in
  `data/raw/occupations/`, O*NET 31.1 included (`db_31_1_csv.zip`,
  https://www.onetcenter.org/dl_files/database/db_31_1_csv.zip).
- **Done when:** all 330 codes have RTI; each distance table has all 330 × 330 pairs, is symmetric, lies in
  [0, 1] and has a zero diagonal; nulls occur only for the documented codes (349 and 415 in the task
  distance, 349 in the O*NET 31.1 measures, also 473 and 475 in required education, D-127); filled codes
  carry the flag; the checks are reported; the notebook runs from top to bottom.

## Phase EP-90. Topcodes and labour-supply methodology

- **Layer:** a new research folder `config/cleaning/inequality/` (D-92), its silver, its gold tables,
  a model run. `cps` stays the Katz-Murphy replication, keeps its 1.5 multiplier and its numbers.
- **Goal:** top-coded wages that suit research on general equilibrium, occupational choice and
  inequality, not a replication. For now `inequality` runs the Katz-Murphy model on the new top
  values; it is rebuilt for the new model later (the user's decision, 2026-12-26).
- **Scope, top values** (survey years): through 1993 a Pareto tail estimated per year; 1994–2010
  the Census rank-proximity swap values, joined on `HSEQ` and the person number; from 2011 the
  values as delivered. Thresholds 2010–2025 from the IPUMS "Income Top Codes" table. Silver keeps
  the hit flag and the threshold, so a likelihood can treat the value as censored. A topcoded row
  without a swap value takes the same year's Pareto tail. The hourly cap is a setting, off by default.
- **Scope, low values:** as in `cps`, whose gold sample already uses $67 a week and $1.675 an hour in
  1982 dollars; silver also has the $40 and $1.0 flags. `inequality` can choose the pair by a setting.
- **Scope, extract:** `inequality/extract.yaml` has the variables of `cps` and the four below. The user
  runs the download. IPUMS accepts a variable that early samples lack: `OINCWAGE` and `INCLONGJ`
  (1988+) were requested for samples from 1962.
- **Scope, comparison:** a Katz-Murphy run on `inequality` beside the one on `cps`; only the top values
  differ.
- **Out of scope, moved to the GE model specification draft (2026-12-26):** the four gold samples, the
  260-hour limit, their robustness variants, and the open data checks of the earlier draft.
- **Checked on 2026-12-26:** `SRCEARN` 1 is "Wage and salary"; `INCLONGJ`/`OINCWAGE` have only the
  code 99999999; the `OINCWAGE` threshold of 25,000 in 1996–2002 is right.
- **Variables, new in the IPUMS extract** (the rest is that of `config/cleaning/cps/extract.yaml`, which stays):
  - `HSEQ` (1976+): joins the Census swap values, with the person number;
  - `LINENO` (1962+): fallback for the person number if `PERNUM` + 40 is not the Census `pppos`;
  - `OCC90LY`, `OCC10LY` (1968+): harmonized occupation of the longest job, proposed for the same
    extract to spend the quota once; the choice of mapping stays with Q-5.
- **Variables already in bronze:** `INCWAGE` (to 1987), `INCLONGJ`, `OINCWAGE`, `SRCEARN` (1988+);
  `TINCLONGJ`, `TOINCWAGE` (Census topcode flags, filled from 2011); `QINCWAGE`, `QINCLONG`,
  `QOINCWAGE`, `QWKSWORK`, `QUHRSWORKLY` (allocation); `INCBUS`, `INCFARM` (self-employed);
  `WKSWORK1`, `WKSWORK2`, `UHRSWORKLY`, `AHRSWORKT`, `FULLPART`, `EMPSTAT`, `CLASSWLY`, `OCCLY`,
  `HFLAG`.
- **Files:**
  - `asec-incometopcodes-swappingmethod-corrected-110514.zip` (Census, open; in
    `data/raw/cps/supplementals/`): the swap values, `exswap1975`–`exswap2010.sas7bdat`; the main
    source;
  - `pu-swaptopcodes-readme.docx` (Census, open; same folder): their layout and join keys;
  - `swapvalues.csv` (IPUMS; in `data/raw/ipums/supplementals/`): the same values with IPUMS keys, but
    without the lowest ones in most years, so a direct use biases the tail upwards. It checks the
    `HSEQ` join and is complete for `INCLONGJ` in 1988, 1996, 2004 and 2005;
  - `topcodes.txt` (IPUMS; same folder): cell means of Larrimore et al., 1976–2000, joined on year,
    `SERIAL`, `PERNUM`; covers every topcoded wage row of these years; a check of the
    Pareto tail. It has no `INCLONGJ` column.
- **Context:** `plans/topcodes-and-cps-sources.md` (local, not in git): measurements, thresholds,
  method details, open checks.
- **Decisions:** D-59, D-62 to D-64, D-92, D-96, D-97, D-101, D-107 to D-110.
- **Done when:** `inequality` builds silver for every sample year with a hit flag and a threshold;
  the Katz-Murphy model runs on its tables beside `cps`; `cps` silver, marts and estimates are unchanged.

## Phase EP-93. Data methodology documentation

- **Layer:** documents only, bronze to marts.
- **Goal:** one place that describes how the data are cleaned and processed, for an economist who knows
  the CPS and the Katz-Murphy method but not the code.
- **Scope:** per source and stage: universe, weights (the 2014 split sample, D-71), education
  (D-45, D-79, D-86, D-89), hours and weeks, wages, topcodes, allocation, deflators, samples and coverage gaps,
  occupations in one place (crosswalks, D-112 to D-123; routineness, distances and entry, D-124 to D-128),
  each with its reason, source and effect; departures from `aa_clean`. Built from the code, the configs,
  `DECISIONS.md`, `ARCHITECTURE.md`, the phase reports and `docs/*.md`.
- **Scope, old documents:** what overlaps moves to `docs/methodology/`; a file moved whole is deleted
  and its links are updated.
- **Out of scope:** any change of a rule, a setting or application code; the sources of the drafts
  `asec_census` and CPS ORG, whose phases add their own sections.
- **Decisions:** D-129, D-130, D-131.
- **Done when:** every cleaning and sample rule in the code is described in `docs/methodology/` once, with
  its `D-n`, or its place in the code where it has none (D-131); no link points to a deleted file.

## PSID phases (drafts)

Small phases, in this order, before the GE model specification (D-133). They give the PSID
counterpart of what the CPS has: demographics, labour supply, earnings and occupational mobility, by the
practice recommended for the PSID, not by copying the CPS rules. These are outlines: the detailed
analysis, the open questions and the tickets belong to the start of each phase.

- **Size:** one PR of a usual size that is easy to review. The guide is 400–500 added lines in `src/` and
  hand-written dbt SQL, and about 1,000–1,200 with tests. Documents, notebooks, YAML and CSV tables and
  generated dbt files are not counted. A phase that its tickets show to be larger is split before it starts.
- **Every phase** adds its section to `docs/methodology/` (D-130).
- **Data access (D-134):** agents write the code from metadata and test it on synthetic data; they never see PSID
  data, raw or aggregated. The user runs the jobs, reads the reports and reviews all code. Where "Done when" asks
  for a report or a count, the code produces it and the user confirms it; the numbers do not enter git.
- **Out of scope for all of them:** wealth, consumption.

## Phase EP-94. PSID sources and bronze

- **Layer:** raw, bronze.
- **Goal:** the PSID files as typed Parquet, with the original variable names.
- **Scope:** the 43 family files of 1968–2023 and the cross-year individual file (`IND2023ER`). The code reads the
  column layout, the labels and the expected row count from the Stata setup files, parses the fixed-width text in
  the archives, and keeps the variables of a YAML list, with a manifest and a schema check. A generator makes
  synthetic archives from the setup files for the tests. The Retrospective Occupation–Industry files are not
  needed: the family files of 1968–1980 already hold their three-digit codes for heads and wives.
- **Data access (D-134, D-135):** the user keeps the archives and every PSID output in an encrypted container
  that is closed during agent sessions; the code gets its place from a setting of its own, not from `DATA_ROOT`.
  The job prints only the wave, the name of a check, the variable and pass or fail, and for an unexpected error
  its class and place in the code (D-138); no message holds a value or a count.
- **Decisions:** the first wave is 1968; D-136 (sources, `PSID_ROOT`, listed variables), D-137 (types and
  decimals), D-138 (unexpected errors).
- **Done when:** the parser passes on synthetic archives, and the user confirms on the real ones that every wave
  is in bronze, the row counts equal those of the setup files, and a repeated run changes nothing.

## Phase EP-95. PSID panel

- **Layer:** silver: `config/cleaning/psid/` and `silver/psid/` (D-92).
- **Goal:** one row per person and wave, with a stable person key and weights.
- **Scope, panel:** a YAML table of variable names by wave (D-21); the join of the individual and family
  files; reference person, spouse or partner; the sample a person comes from; weights; `survey_year`
  and `income_year`, annual waves to 1997 and one every two years after.
- **Scope, framework:** only what a second source needs from the silver pipeline, which is written for
  the CPS today; `cps` and `inequality` results stay unchanged.
- **Decisions:** D-139 (samples), D-140 (weights), D-141 (rows and status), D-142 (reference person and spouse),
  D-143 (a pipeline and a key of its own), D-144 (one deny rule for PSID jobs),
  D-145 (only the key and the weights are required), D-146 (repair between waves, built in the demographics phase),
  D-147 (`relation_code` keeps the source codes).
- **Done when:** the person–wave key is unique, every wave passes the silver schema, and the persons and
  their weights are reported per wave and sample.

## Phase EP-96. PSID demographics

- **Layer:** bronze (the variable list) and silver.
- **Goal:** the demographics of each person and wave, as reported in that wave.
- **Scope:** age, sex, race, education, marital status, children, under the names of the core contract
  where they exist; missing codes become null plus a flag.
- **Scope, framework:** variables whose names change by wave or that come from the family files. The bronze list also gets
  the variables that only the next phase reads, so that bronze is rebuilt once.
- **Decisions:** D-148 (age), D-149 (education), D-151 (race), D-152 and D-153 (marital status and children).
- **Done when:** the shares by sex, age and education are reported per wave, and the phase notebook shows the falls and jumps
  of reported education between waves.

## Phase EP-97. PSID repair between waves

- **Layer:** silver.
- **Goal:** one consistent history of age and race for each person.
- **Scope:** the step that repairs values on all waves together before silver is written (D-146); age from one birth year;
  the most frequent race; the report of repaired values. Education is the next phase: the two together were about 650 lines.
- **Decisions:** D-146, D-148, D-151, D-154, D-155.
- **Done when:** a person's `age` grows by exactly the years between waves, a person has at most one `race3`, and the filled and
  corrected values of both are reported per wave. The phase notebook counts the rows whose computed age is impossible.

## Phase EP-98. PSID repair of education

- **Layer:** silver.
- **Goal:** one consistent history of education for each person.
- **Scope:** the person's own answers, with the module of 1995 and GED holders of 1985–1990; the nearest non-decreasing series; one filling rule with
  school dates; zero years; the reports. Bronze gets twelve GED variables of 1985–1990.
- **Decisions:** D-146, D-149, D-150, D-156 to D-160.
- **Done when:** the falls and jumps in education that stay are counted and shown in the notebook beside those before the
  repair, a single odd first or last answer is marked there, the zeros that stay are reported by birth decade and sample, the repaired values are
  reported per wave, and the filled education is compared with the categories of 1969–1974.

## Phase EP-99. PSID job messages and user options

- **Goal:** a user who knows the commands but not the code can act on every line of the PSID jobs, and can make
  the methodological choices that are theirs in the PSID settings.
- **Scope:**
  - `parse_psid_bronze` and `build_psid_panel`: under each failed check, what happened and what to do, for example the
    command to run or the file to download again; never a value or a count (D-134); settings errors name the key;
  - each check is held against D-160: it stops the job only if the data would be wrong and no rule covers the case;
  - the tables of checks in `docs/methodology/psid-panel.md` and `psid-sources.md` get a column "what to do";
  - one folder per PSID research with `--config`, as for the CPS, and ten rules as settings.
- **Decisions:** D-134, D-138, D-160 to D-164.
- **Done when:** every check of both jobs has a message with a next step, and a test fails if a new check has none; every PSID
  decision has been checked for an option, the ones the user chose are in the settings, and with the shipped settings
  silver has the same values as before.

## Phase EP-100. PSID labour supply

- **Layer:** silver.
- **Goal:** annual hours, weeks and employment of reference persons and spouses.
- **Scope:** annual hours with the values the PSID assigned marked; weeks worked and usual hours a week from 1994;
  full-time and full-year flags; employment status and self-employment at the interview; the income year of each measure.
- **Practice:** follow the best or most typical practice of papers on the PSID; depart from it only where the
  variables in the codebooks give a better measure, with the reason written down.
- **Decisions:** D-165 to D-175.
- **Done when:** each measure covers its waves or has a documented gap, and mean hours and employment by
  sex are reported per wave.

## Phase draft: PSID weeks and weekly hours before 1994

- **Layer:** silver.
- **Goal:** `weeks_worked` and `usual_hours` for 1968–1993, from the raw answers (D-167).
- **Scope:** the answers on weeks and weekly hours by branch of the questionnaire (working, unemployed, not in the labour
  force) and by wave, with the brackets of 1968–1969; an option that takes annual hours as weeks times weekly hours plus
  overtime and extra jobs instead of the PSID total (D-165).
- **Also in scope:** annual hours of the other family members: first an analysis of the literature and the codebooks, then an option
  in `pipeline.yaml` for whom hours are counted, by default reference persons and spouses (D-173; details in `BACKLOG.md`).
- **To settle at the start:** the names of the raw variables in 1985–1993; the treatment of missing answers, which the PSID
  did not assign in these variables; whether main-job answers can be joined with the computed values from 1994.
- **Done when:** both measures cover 1968–2023 or have a documented gap, and the option gives hours in every wave it covers.

## Phase draft: One interface and one code layout for BEA, CPS, IPUMS and PSID

- **Layer:** configuration, jobs, extraction, parsing and pipelines. No change of the methodology.
- **Goal:** a user who knows one dataset can set up and run the others. The code of each dataset has the same layers, with the same
  borders, in the same places.
- **Why before the earnings phase:** it brings deflators and top codes to the PSID, which the CPS already has in a format of its own.
- **Today:** the CPS `pipeline.yaml` lists 49 steps with paths of Python functions; the PSID one has commented options; the BEA has constants in
  `src/config/sources.py` and no file. The silver jobs are `clean_cps_silver`, `build_psid_panel` and `transform_bea_silver`. Only PSID jobs say
  what to do after an error.
- **Scope, interface:** one format of options for every dataset, with comments and allowed values; CPS steps that no researcher changes moved out
  of the folder of a research; BEA constants in YAML; one naming and the same `--config` of the jobs; one form of error messages; shared
  deflators; a common dictionary of silver columns.
- **Scope, code:** the phase starts with a review by `architect` of the code of the four sources, layer by layer, which says for each
  difference whether it can go, at what cost, or why it has to stay:
  - `src/config/`: three PSID modules next to `context.py`, `parsing.py` and `sources.py` of the others;
  - `src/extractors/`: none for the PSID, whose files are downloaded by hand. Can an extractor record what was downloaded (file, date,
    checksum, release), as `ExtractionRecord` does for the others, so that extraction and parsing are separate again;
  - `src/parsers/`: the PSID package also holds checks and user messages;
  - `src/pipelines/`, `src/jobs/` and `src/schemas/`: names, division of work, manifests, and the place of the PSID rules in `src/cleaning/`.
- **Stays different unless the review finds otherwise:** the cleaning logic (the CPS cleans each year alone, the PSID compares waves, the BEA computes
  series); the PSID access rule, its root folder and messages without values (D-134, D-136); pandas in the BEA code.
- **To settle at the start:** the differences to remove, after the review; whether old job names stay for a time; the size, which may need more than
  one phase; the rule "no generic multi-source cleaning framework" in `ARCHITECTURE.md`.
- **Done when:** every dataset is set up by an options file of the same format and run by jobs of the same form; the silver of the CPS and the BEA
  is identical before and after, and the user confirms the same for the PSID; every difference that stays has its reason in `ARCHITECTURE.md`.

## Phase draft: PSID earnings and wages

- **Layer:** silver.
- **Goal:** annual labour earnings and the hourly wage of reference persons and spouses, nominal and real.
- **Scope:** labour earnings of the income year; the hourly wage as earnings over annual hours;
  self-employment income apart from wages where the wave allows it; deflators as for the CPS; imputed
  values flagged.
- **Scope, top and low values:** the principle of the CPS, not its values or methods: top-coded wages are
  corrected and very low wages are limited, if the PSID needs it. Silver keeps the flags and the
  thresholds; gold drops the rows below the limit.
- **To settle at the start:** the PSID thresholds, the correction of top values and the lower limit, from
  the PSID literature and conventions and the counts per wave; how self-employment income is split
  between labour and capital.
- **Done when:** topcoded and low-wage shares are reported per wave, each has a decision, and mean and
  median real wages are reported per wave.

## Phase draft: PSID occupations

- **Layer:** silver; reuses the tables in `config/cleaning/crosswalks/`.
- **Goal:** the occupation of each worker in `occ1990dd` and the five task categories (D-112, D-113).
- **Scope:** 1970 Census codes through 2001, those of 1968–1980 from the family files (D-136); 2000 codes
  from 2003; 2010 codes in 2017–2023. Dorn's crosswalks for all three are already in the project. The link
  to routineness and distances goes through `occ1990dd` (D-124, D-125).
- **To check:** the coverage of the 1968–1980 codes, which exist for selected heads and wives only; the coverage of
  spouses in the early waves.
- **Done when:** every employed person of the covered waves has a category or a documented gap, and the
  category shares at each change of classification are reported.

## Phase draft: PSID occupational mobility

- **Layer:** silver and a report.
- **Goal:** moves between occupations for the same person over time.
- **Scope:** moves by `occ1990dd` and by category, over one year to 1997 and over two years in the whole
  sample, so that the periods compare; transition tables of the five categories; mobility by age,
  education and sex; moves into and out of employment.
- **Scope, coding errors:** a flag for a probable false move, with the raw move kept beside it. The
  retrospective codes of 1968–1980 are the reference (Kambourov and Manovskii 2008), but they end in 1980, so a later
  move needs other evidence, such as a change of employer.
- **To settle at the start:** the rule for a real move. The correction for the CPS stays in
  `BACKLOG.md` ("Occupations").
- **Done when:** mobility per wave is reported raw and corrected, each change of classification is
  marked, and the rates are set beside the published ones.

## Phase draft: PSID gold tables and comparison with the CPS

- **Layer:** gold: `config/gold/psid.yaml` (D-103), and SQL only for what the YAML cannot express.
- **Goal:** the tables the GE model specification can choose from.
- **Scope:** demographics, labour supply, wages and occupational transitions by cell, with weights and cell
  sizes; a comparison with the CPS on the same definitions: population shares, hours, employment,
  wages, category shares, mobility.
- **To settle at the start:** the cells, the sample and the weight, chosen in `config/gold/<name>.yaml` as for the CPS (D-101, D-163); how gold
  reads silver under `PSID_ROOT`, since it reads `DATA_ROOT` now; the tolerance of the comparison.
- **Done when:** the marts and their tests build, and each gap to the CPS above the tolerance has a
  reason.

## Phase draft: GE model specification

**Do not start before every phase above is closed and the inputs below exist (D-91, D-133).** This is the
general-equilibrium model of the project, not the Katz-Murphy model, which was EP-87.

- **Layer:** model input: a frozen Parquet snapshot of gold marts with a manifest (D-22); revisits the BEA silver exception (D-24).
- **Goal:** a written spec of the GE model from which the model-code phases are sliced.
- **Needs first:** the PSID phases above (D-133), which also generalise the framework to a second source and
  harmonise it with the CPS; any further data source the model uses, in a phase of its own, not
  drafted yet. The `asec_census` and CPS ORG drafts come after this phase and are not inputs to it.
- **Scope:** documents only: equations, parameters, calibration targets, and the marts the
  model needs as input.
- **Moved here from the EP-90 draft (2026-12-26), for the rebuild of the `inequality` research on the
  new model.** Context, sources and measurements: `plans/topcodes-and-cps-sources.md`, sections 3, 4
  and 7 (local, not in git).
  - Four gold samples: (1) hours and occupational choice: all workers, self-employed, part-time and
    allocated included, no wage filter, non-employment as an option; (2) prices by cell: mean log
    wage of full-time wage workers without allocated earnings, reweighted for nonresponse;
    (3) hourly wage inequality: P90/P50, P50/P10, variance of logs; (4) annual earnings inequality,
    self-employed with their losses. No top-1% share as a target before 1994.
  - Low values: $1.675 an hour in 1982 dollars, and at least 260 hours a year for dispersion measures.
  - Robustness: half the current federal minimum wage; with and without allocated earnings; cell
    means as delivered in 1996–2010.
  - Open checks: why the allocated share of wage workers halves at survey year 1988 (17% to 9%),
    where the flag changes source (D-66); why hours rise by 8.5% in income year 1965; the
    labour-supply choices of D-69; a silver flag for unpaid family workers in place of the raw
    `classwly` = 29 in `int_cps_wage_sample`.
- **Moved here from EP-92 (the user's decision, 2026-12-27): distances between the five categories.** A 5×5
  table of the task distance and of the knowledge distance, from the 330 × 330 pairs in
  `silver/occupations/`. Beside it, the entry requirements (required education, Job Zone) of each
  category: the distance is symmetric, so the direction of a move comes from them. To settle here:
  - Method. Recommended: the mean over pairs of codes weighted by the product of their employment,
    without a code with itself. Its diagonal is not zero and shows the spread inside a category. The
    alternative is the distance between mean profiles, with a zero diagonal.
  - Weights: which years of employment.
  - Trial with the recommended method and CPS employment of 1968–2025 (`OCC`); other years change a
    cell by at most 0.04. Categories: 1 non-routine cognitive, 2 routine cognitive, 3 routine manual,
    4 non-routine manual, 5 agriculture.

    | Task distance | 1 | 2 | 3 | 4 | 5 |
    |---|---|---|---|---|---|
    | 1 | 0.25 | 0.42 | 0.68 | 0.62 | 0.71 |
    | 2 | 0.42 | 0.33 | 0.63 | 0.47 | 0.65 |
    | 3 | 0.68 | 0.63 | 0.34 | 0.45 | 0.31 |
    | 4 | 0.62 | 0.47 | 0.45 | 0.35 | 0.45 |
    | 5 | 0.71 | 0.65 | 0.31 | 0.45 | 0.31 |

    | Knowledge distance | 1 | 2 | 3 | 4 | 5 |
    |---|---|---|---|---|---|
    | 1 | 0.39 | 0.45 | 0.61 | 0.51 | 0.51 |
    | 2 | 0.45 | 0.31 | 0.58 | 0.46 | 0.61 |
    | 3 | 0.61 | 0.58 | 0.39 | 0.52 | 0.45 |
    | 4 | 0.51 | 0.46 | 0.52 | 0.38 | 0.48 |
    | 5 | 0.51 | 0.61 | 0.45 | 0.48 | 0.25 |
- **Decisions:** the user's research choices, D-91.
- **Done when:** the user approves the spec and the first model-code phase is drafted from it.

## Phase draft: March CPS from the Census files (`asec_census`)

After the GE model specification (D-133). An alternative series for when IPUMS is unavailable or unwanted;
IPUMS ASEC stays the main source (D-106).

- **Layer:** raw, bronze, a config folder `config/cleaning/asec_census/`, silver, gold.
- **Goal:** the wage, hours and sample definitions of the topcode phase, built without IPUMS.
- **Sources:** `cpsmar{YYYY}.zip` and its `.sps` dictionary from `data.nber.org/cps_asec`, or the
  Census originals (from 1994); the Census swap archive for 1975–2010. The Mare-Winship bronze is
  not enough: it ends in 1992 and has total wages only.
- **Scope, first part:** survey years 1988–2025, where primary and secondary earnings are separate.
  Extraction, parsing, Census columns renamed to the common names, code tables for education, race,
  class of worker and occupation, `SERIAL` and `PERNUM` for the silver key (D-93), the same
  top-value methods, the comparison with the IPUMS series.
- **Scope, second part:** survey years before 1988, after the first part agrees with IPUMS. The
  NBER folder has no 1963, 1965 or 1970.
- **To check:** the swap join from 1988; the two layouts of 1988; the two files of 2014 (D-71); the
  separate CHIP file of 2001. Checked on 2026-12-26 on Mare-Winship: all topcoded rows of 1976, 1983
  and 1987 found their swap value, in 1980 only 640 of 772.
- **Variables** (names in the NBER dictionaries of 1988, 2003, 2019 and 2025; the 1995 dictionary
  names some of them differently, e.g. `peage`, `pesex`, `perace`):
  - keys: `h_seq`, `pppos`, `ph_seq`, `a_lineno`; weight: `marsupwt`;
  - earnings: `ern_val` (longest job), `ern_srce` (its source), `ws_val` (other wages), `wsal_val`
    (total wages), `se_val`, `frm_val`, `semp_val`, `frse_val` (self-employed);
  - topcode flags `tcernval`, `tcwsval`; allocation flags `i_ernval`, `i_ernsrc`, `i_wsval`,
    `i_wkswk`, `i_hrswk`;
  - labour: `wkswork`, `hrswk`, `workyn`, `wewkrs`, `ptweeks`, `a_lfsr`, `ljcw` and `clwk` (class of
    worker), `occup`, `poccu2`, `industry`;
  - person: `a_age`, `a_sex`, `a_race` (1988) or `prdtrace` (2003+), `a_hga`, `p_stat`.
- **Files:**
  - `cpsmar{YYYY}.zip` (`data.nber.org/cps_asec/raw/{YYYY}/`): the raw records, one per year;
  - `cpsmar{YYYY}.sps` (`data.nber.org/cps_asec/{YYYY}/`): the column layout for our parser;
  - `cpsmar{YYYY}.pdf` or `.ddf`: the code books, for the code tables;
  - `cpsmar1988.oldformat.Z`: the old layout of 1988, only if the new file does not match IPUMS;
  - `cpsmar2014r.zip`: the redesigned 3/8 part of 2014 (D-71);
  - `cpsmar2001chip.zip`: the separate CHIP file of 2001, whose role is to be checked;
  - `asec{YYYY}_pubuse.zip` (`www2.census.gov/programs-surveys/cps/datasets/{YYYY}/march/`, 1994+,
    names vary by year): the same data from Census, the fallback for NBER;
  - the Census swap archive of the topcode phase; it joins on `h_seq` and `pppos` directly.
- **Context:** `plans/topcodes-and-cps-sources.md` (local, not in git): measurements, thresholds,
  method details, open checks.
- **Decisions:** D-71, D-92, D-93, D-106; the tolerance of the comparison, asked at the start.
- **Done when:** counts, topcoded shares, mean log wages and P90/P50 are compared with IPUMS per
  year, and each gap above the tolerance has a reason.

## Phase draft: Hourly and weekly wages from the CPS ORG

After `asec_census`. A wage on the current job, not a copy of the March wage: ORG has no annual
earnings and no weeks worked, so annual hours and earnings inequality stay with the March data.

- **Layer:** raw, bronze, config folders `org_nber` and `org_ipums`, silver, gold.
- **Goal:** consistent hourly and weekly wage series for prices by cell and wage inequality.
- **Sources:** first NBER MORG `morg{YY}.dta`, 1979–2024, which spends no IPUMS quota; then an IPUMS
  extract of the basic months with `EARNWEEK2`, `HOURWAGE2`, `EARNWT` and `MISH`, from 1982.
- **Scope, topcodes:** weekly thresholds 999, 1,923 and 2,884.61 with a Pareto tail; from April 2023
  the value is already the mean of the top 3% and is kept as delivered. From April 2023 to March 2024
  only `MISH` 4 has the new rule, so a threshold needs the month and `MISH`, not only the year. The
  change years of the thresholds are checked in the data, since the sources disagree on them.
- **Scope, other:** the rounding from April 2023 applied to earlier months; allocated earnings,
  whose flags are missing from January 1994 to August 1995; the low-wage limit of $1.675.
- **Robustness:** every year censored at one common percentile, below P92 because about 7.5% were
  topcoded by 2022, with a Pareto tail everywhere.
- **Variables, NBER MORG** (names read from the files of 1979, 1988, 1993, 1995, 2003, 2015, 2024):
  - `hhid`, `hhnum`, `lineno`, `minsamp` (month in sample), `intmonth`, `year`, and `serial` and
    `hrhhid2` where present: the key; `earnwt`: the weight;
  - `earnwke` (weekly earnings), `earnhre` (hourly pay), `paidhre` (paid by the hour), `uhourse`
    (usual hours), `hourslw` (hours last week);
  - `i25a`–`i25d`: allocation flags; `uearnwke` (to 1988) and `uearnwk` (to 1993): unedited earnings,
    to find allocated rows without a flag in 1989–1993;
  - `age`, `sex`, `race`, `ethnic`; `gradeat` and `gradecp` (to 1991), `grade92` (from 1992);
  - `class`, `classer`, `class94`; `occ70`, `occ80`, `occ00`, `occ002`, `occ2012`, `occ18` by period.
- **Variables, IPUMS basic monthly:** `EARNWEEK2`, `HOURWAGE2` (1982+, rounded alike in all years),
  `EARNWEEK`, `HOURWAGE` (unrounded, to March 2023), `EARNWT`, `MISH`, `ELIGORG`, `PAIDHOUR`,
  `UHRSWORK1`, `UHRSWORKORG` (1989+), `AHRSWORKT`; `QEARNWEE`, `QHOURWAG`, `QPAIDHOU`,
  `QUHRSWORKORG`; `CLASSWKR`, `OCC1990`, `OCC2010`, `EDUC`, `AGE`, `SEX`, `RACE`, `CPSIDP`.
- **Files:**
  - `morg79.dta` … `morg24.dta` (`data.nber.org/morg/annual/`): one file per year;
  - `cpsx.pdf` (`data.nber.org/morg/docs/`): the code book; `errata.txt`
    (`data.nber.org/morg/sources/`): known errors. The docs folder refused an automated download, so
    the user may have to save `cpsx.pdf`.
- **Context:** `plans/topcodes-and-cps-sources.md` (local, not in git): measurements, thresholds,
  method details, open checks.
- **Decisions:** D-92, D-93, D-106; the ORG silver key and the hours measure for workers not paid by
  the hour, asked at the start.
- **Done when:** `org_nber` and `org_ipums` agree per year within a set tolerance, and their trends
  are compared with the March hourly wage.
