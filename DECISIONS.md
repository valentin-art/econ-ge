# Decisions

Why econ-ge is built the way `ARCHITECTURE.md` describes, and what was rejected. The user
takes decisions; the rule lives in `ARCHITECTURE.md`, `CLAUDE.md` or,
if it is methodological, `docs/methodology/` (D-130). Entries are only
appended and numbers are never reused. A reversed decision gets a new entry that says
"Supersedes D-k"; the old entry changes only its "Superseded by" line.

D-1 … D-9 were made before this file existed and were recorded on 2026-12-23 from the
sources each entry names.

## D-1. Flat `src/` package

Recorded 2026-12-23 (decided during the BEA notebook refactor). `src/` itself is the one
package; there is no `src/econ_model/` wrapper. Why: one package root needs no extra
directory level. Rejected: the literal `src/econ_model/...` example of the original
architecture note.

## D-2. Polars for new cleaning code, pandas stays where it is

Recorded 2026-12-23 (cleaning layer, EP-42/43). New cleaning-layer code is Polars; the
BEA, parser and schema code stays pandas. Why: the cleaning layer handles the large CPS
microdata; the pandas half works and is the larger half. Rejected: rewriting working
pandas to Polars as a drive-by.

## D-3. `Settings` and `CleaningContext` never meet

Recorded 2026-12-23 (`docs/instructions/cleaning_architecture.md` §1). Infrastructure
(`Settings`, env-driven) and methodology (`CleaningContext`, frozen, from versioned YAML)
are separate objects that never import each other; they meet only in a `pipelines/`/`jobs/`
caller or a Dagster asset. `cleaning/` and `harmonization/` hold no paths, warehouse,
Dagster or `Settings`. Why: an infrastructure change must never change a scientific result,
and the same cleaning code must run unchanged in notebooks, tests, jobs and assets.

## D-4. Three Python environments

Recorded 2026-12-23. Root `.venv` (3.14) for `src/` and tests, `orchestration/` (3.14,
Dagster, editable dep on the root), `dbt/` (3.10). Why: dbt-core's mashumaro pin does not
import on 3.14.

## D-5. Hybrid cleaning architecture with a YAML step registry

Recorded 2026-12-23 (`docs/instructions/cleaning_architecture.md` §2, §6.4). Methodological
steps are classes; inside them, plain Polars expressions. Steps are assembled from
`pipeline.yaml` through an explicit whitelist `STEP_BUILDERS`; one-off logic uses
`FunctionStep` with a dotted import path. The registry was built at about 8 steps instead
of the planned 15, so that a non-advanced user can reconfigure a pipeline by editing YAML.
Rejected: a generic Filter/Map/Drop atomic layer (dilutes provenance), sklearn-style
interfaces, a YAML expression DSL, anonymous `Step.from_function(fn)`.

## D-6. Methodology is config, with one narrow exception

Recorded 2026-12-23 (`docs/instructions/cleaning_architecture.md` §1, principle 4).
Per-year and per-source behaviour is YAML under `config/cleaning/<source>/`, and every
change there is a methodological decision. Exception: a step may fit a statistic from the
DataFrame it receives when the switch is a structural fact about the source, not a policy
(e.g. `bridge_weeks_pre_1976`: `WKSWORK1` does not exist before 1976). A fit from data
outside the DataFrame goes back to config. Amended by D-53: such a fit uses donors the
pipeline passes into the context, never committed tables.

## D-7. Parquet bronze/silver, DuckDB as the warehouse

Recorded 2026-12-23 (`docs/instructions/postgres_vs_duckdb.md`, EP-53, EP-68). Bronze and
silver stay Parquet partitioned by year; gold moves from Postgres to native DuckDB through
dbt; model-input features are exported to Parquet. Why: a solo project on WSL2 with limited
RAM and no concurrent users; DuckDB reads partitioned Parquet directly and streams.
Status: done in EP-68 (2026-12-23): dbt reads silver Parquet in place, Postgres removed.
Superseded in part by D-22 (model input).

## D-8. Deliberately inconsistent naming

Recorded 2026-12-23. Distribution `econ-model`, import root `src`, directory `econ-ge`,
dbt project and profile `econ_ge`. Why: `dbt_project.yml`'s `profile:` must match
`profiles.yml`; renaming toward consistency breaks dbt silently.

## D-9. No `git_commit` in `RunReport`

Recorded 2026-12-23 (`docs/instructions/cleaning_architecture.md` §4.3). `context_hash`
identifies a run's methodology; code and config versioning belongs to future MLflow work.
Accepted gap: `pipeline.yaml` and `FunctionStep` bodies are covered by no hash (Q-2).

## D-10. A phase is one EP branch

2026-12-23. Work runs in phases. Phase `EP-n` is the branch `EP-n-<slug>` with tickets
`n.1`, `n.2`, …, commits `EP-n: <past-tense summary>` whose body starts with `Ticket n.M.`,
and one PR at the end. `/run-phase` drives it with agents (`CLAUDE.md`, «Autonomous mode»).
Why: phase, branch, commits and PR share one id, as the existing EP history does.
Rejected: a local `phase/N` branch (meal-planner style); one PR per ticket.

## D-11. Who writes the tests is a setting

2026-12-23. `TESTS=user|agent` in `.claude/run-phase.env`, default `user`. In `user` mode
`developer` returns a test brief (rule, cases with expected values and arithmetic, nearest
sibling test) and the orchestrator waits for the user's tests. Why: the user is learning to
write tests and wants to draft them. `test-writer` runs only with `TESTS=agent` or in audits.

## D-12. Docs are committed with the work; review reports stay local

2026-12-23. Supersedes the earlier practice of keeping `docs/*.md` out of code PRs. Ticket
checkboxes, decisions, questions and phase reports are committed on the phase branch as they
happen. Review reports are written in Russian to `reviews/` (gitignored) and are not
committed; the English summary goes into `docs/reports/EP-n.md`. Committed docs are in
English. Why: the work should be transparent, and reviews should read without ambiguity.

## D-13. Hand mutations now, mutation testing later

2026-12-23. `developer` proves each new rule's test by breaking the rule by hand (at most
five per ticket). Porting mutmut and `mutate.sh` is in `BACKLOG.md`. Why: the port is the
largest part of the agent setup and needs golden data fixtures to pay off.

## D-14. One import root: `src`

2026-12-23. Every import of project code starts with `src.` (`from src.extractors.cps.cps
import ...`), including `monkeypatch` targets; every package directory has an
`__init__.py`. Why: EP-72 imported the moved extractors as `extractors.*`, which resolved
only because `.envrc` puts `src/` on `PYTHONPATH`; without direnv (Dagster, CI, a fresh
shell) the import failed, and one module loaded under two names, so a monkeypatch of one
name missed the other. Rejected: making the bare `extractors.*` root official.

## D-15. Editor workspace and notebooks are not tracked

2026-12-23. `*.code-workspace` and `notebooks/` are gitignored and removed from the index
(the files stay on disk). Why: they are personal working files; notebooks return to the repo
when they become relevant.

## D-16. `CleaningContext` is immutable by convention

2026-12-23 (Q-1). The model is pydantic-frozen and its accessors return read-only views, but
the underlying dicts, the topcode thresholds and the crosswalk DataFrames are not
deep-frozen. Code must not mutate a context after `from_config`; `compute_hash()` describes
the context as it is when called. Why: deep-freezing broke `pickle` and
`model_dump(mode="json")`, and Polars DataFrames cannot be frozen at all, so a guarantee
would stay partial. Rejected: custom `__deepcopy__`/`__reduce__` with nested read-only
mappings; revisit if a mutation bug shows up.

## D-17. The dead pandas harmonization modules are deleted

2026-12-23 (Q-4). `src/harmonization/cps_filters.py` and `cps_transformers.py`, imported only
by their own tests, are deleted with those tests; `cps_tables.py` stays as the
transcription source for `config/cleaning/cps/*.yaml`. Why: the cleaning layer is
`src/cleaning/` (D-2, D-5), and two parallel layers already drifted once (the CPI-2000 bug
was fixed twice). Rejected: keeping them as legacy reference.

## D-18. `pipeline_hash` is computed from the step list and covers `FunctionStep` modules

2026-12-23 (Q-2). `Pipeline.compute_hash()` hashes each step's class, name and constructor
parameters in order, for a pipeline built by `from_config` and one built directly alike;
`RunReport.pipeline_hash` is always set, and the YAML-text hash goes. Pipeline-level
settings (`name`, `known_input_columns`, `validate_between_steps`, `fail_on_warning`) are
excluded: they do not change the output. A `FunctionStep` adds the sha256 of the source file
of the module that defines its function, so any edit to that module changes the hash; a
function with no retrievable source raises `ValueError`. `CleaningContext.compute_hash()` is
unchanged. Limits: code the function imports from other modules, and the `apply()` code of
`Step` classes, are mechanism, not methodology, and are left to tests and git. Why: the
dotted path is already in the YAML and the package version is never bumped, so path plus
version would miss a body edit. Rejected: per-function `inspect.getsource` (misses edits to
module helpers and constants); dotted path plus package version.

## D-19. A null `YEAR` is an input fault, not a coverage gap

2026-12-23 (Q-3). `TopcodeAdjuster` and `DeflatorMergeStep` raise `ValueError` on any null
`YEAR`, whatever `uncovered_years` says. Why: `uncovered_years` governs years the tables do
not cover, not rows whose year is unknown, and passing them through let unadjusted rows into
silver. Rejected: letting `uncovered_years` govern it; a separate `NotNullCheck` step, which
has one use so far (rule of two).

## D-20. Rows and columns are dropped only where the layer allows it

2026-12-23 (EP-77). raw is never changed. bronze parses and types only: source names and
codes, missing codes included, no row dropped (splitting a file by record type is allowed),
columns as the extract defines them. silver drops only invalid or technical records
(duplicates, corrupt and non-person records) and records outside the project-wide universe,
which is fixed once in its own entry; the counts go to `StepReport`. Analysis samples (wage
sample, full-time full-year, class of worker, outliers) are boolean flags in silver, applied
in gold intermediate models. silver's columns are its contract; source codes behind a
harmonized variable stay beside it. gold filters samples, aggregates and narrows columns
freely; model input holds no row logic. Why: one universe serves several samples (labour
supply is counted over all workers and wages over full-time full-year workers, as in
Autor-Katz-Kearney 2008 and Acemoglu-Autor 2011), weighted shares need the whole
denominator, and most sample criteria depend on cleaned values. Rejected: filtering silver to
the analysis sample, as `config/cleaning/cps/pipeline.yaml` does today; no drops in silver at
all, the universe included.

## D-21. Harmonization across sources is a silver contract, not a layer

2026-12-23 (EP-77). Harmonization within a source over time (`EDUC` before and after 1992,
PSID variable names by wave) and across sources both happen in each source's silver, which
follows the core column contract in `ARCHITECTURE.md` plus columns of its own. Sources are
combined only in gold. PSID code waits for PSID (rule of two); the contract names are fixed
now. Rejected: a separate `harmonized` layer between silver and gold.

## D-22. Model input is a frozen Parquet snapshot of gold marts

2026-12-23 (EP-77). Supersedes D-7 in part (model input). Each model version reads a Parquet
export of the marts it needs, with a manifest of the upstream hashes; the export selects and
copies, it holds no logic. Model code does not read the DuckDB file. Why: a run can be
repeated from its snapshot, and the single-writer warehouse is not held open by a model.
Rejected: model code reading gold read-only; model input built from silver, as
`docs/instructions/postgres_vs_duckdb.md` allowed.

## D-23. Layer names: raw, bronze, silver, gold, model input, outputs

2026-12-23 (EP-77). `Settings.paths.external` becomes `raw` and `features` becomes
`model_input`; the Dagster asset `bea_external` becomes `bea_raw` in group `raw`;
`src/features/bea/` becomes `src/transforms/bea/` (the user accepted the phase going over
`MAX_FILES`). "Mart" is not a layer: gold is the dbt models (staging views one-to-one over
silver, intermediate models, marts), and the DuckDB file is its storage. `reference/` and
`config/` are side inputs to steps, not layers. dbt's `external_location` keyword keeps its
name. Why: one vocabulary in documents, code and Dagster; "features" named both a layer and
the BEA silver package. Rejected: keeping the names and documenting the mapping.

## D-24. BEA is an exception to the layer rules until the model specification

2026-12-23 (EP-77). The BEA silver panel aggregates asset lines into IT and non-IT buckets, a
change of grain that D-20 places in gold, and the BEA bronze parser drops years outside
`YEAR_START`…`YEAR_END`, renames `TimePeriod` to `Year` and keeps four columns, which D-20
forbids in bronze. Both stay as they are and are documented as the exception; the
model-specification phase, which decides the capital concepts, revisits them (`BACKLOG.md`).
Rejected: moving them now; a phase of its own to bring BEA to the contract.

## D-25. NBER CPS bronze is for validation only

2026-12-23 (EP-77). CPS silver is built from IPUMS CPS; the NBER CPS bronze does not feed it
and serves to check IPUMS against the original files. The form and order of that check are
decided separately (`BACKLOG.md`). Rejected: retiring the NBER branch; a second CPS silver.

## D-26. Real wages and potential experience are row-level silver variables

2026-12-23 (EP-77). Nominal values stay beside real ones, and the deflator base year goes
into the silver metadata. Which draft computes them, and the base year (the CPS deflator
tables use 2008, `REF_YEAR` is 1990), are asked at that draft. Rejected: computing them in
gold.

## D-27. Survey year, weights, missing codes and the provenance chain in silver

2026-12-23 (EP-77). `survey_year` and `income_year` are separate columns, since ASEC and PSID
report the previous year's income; partitions follow the survey year, analysis the income
year. Source weights are carried unnormalized, and aggregated only in gold. Missing codes
become null plus a flag; topcode, allocation and imputation flags are never dropped. The
provenance chain runs from the raw sha256 in `_MANIFEST.yaml` through bronze, silver's
`context_hash` and `pipeline_hash` and dbt's `manifest.json` to the model-input manifest. The
CPS silver phase implements them.

## D-28. Lowercase columns are harmonized, UPPERCASE columns are source codes

2026-12-23 (EP-77). A lowercase column is a project variable with one meaning in every
source; an UPPERCASE column is a source code as delivered (`INCWAGE`, `CLASSWLY`). The names
of the core contract are fixed in `ARCHITECTURE.md`; types, units and codes go into
`src/schemas/silver/` in the CPS silver phase, which also asks whether the derived UPPERCASE
columns of today (`CPI_DEFLATOR`, `WGT_WKS`, `WGT_HRS`, `WGT_HRS_FT`) are renamed. Rejected:
a topic doc of its own (it drifts from the code); fixing the whole contract at CPS silver.

## D-29. Raw manifests store paths relative to their directory

2026-12-23 (EP-77), left to the orchestrator by the user ("as is most natural for the
project"). `_MANIFEST.yaml` records file paths relative to the directory that holds it, and
readers resolve them against that directory; an old absolute path that no longer exists is
resolved by file name in the same directory. Why: the IPUMS cache, coverage and parse look
files up through the manifest, so moving `data/external` to `data/raw` (D-23), or moving
`DATA_ROOT`, must not break them. Rejected: a one-off `sed` over the manifests, which breaks
again on the next move; a fallback without relative paths.

## D-30. The CPS universe: civilians aged 16+ in the income year with a valid weight

2026-12-23 (EP-78, Q-10). Silver keeps only rows with `POPSTAT` = 1, `AGE` ≥ 17 at the
survey (≥ 16 in the income year) and a non-null `ASECWT` ≥ 0; there is no upper age bound
and no class-of-worker scope, so `wage_or_self_employed_filter` leaves silver. Why: the
`aa_clean` universe without its sample parts; the armed forces are not asked some
questions, and an invalid weight is an invalid record. Rejected: `AGE` ≥ 16 alone; an upper
bound of 64 in silver (a sample choice, a gold flag under D-20). Non-ASEC records and the
2014 split sample are counted on real data and decided later.

## D-31. "No new cleaning steps" allows FunctionSteps and optional parameters

2026-12-23 (EP-78, Q-11). A phase without new steps may add functions to
`custom_functions.py` and optional constructor parameters to existing `Step` classes, but no
new `Step` class. Why: row-level methodology stays inside `pipeline_hash` (D-18). Rejected:
deriving columns in `src/pipelines/`, outside the hash.

## D-32. The CPS silver columns and the lowercase derived names

2026-12-23 (EP-78, Q-12, Q-14). CPS silver holds the core columns this phase can produce
(`survey_year`, `income_year`, `sex` as `Int8` 1 = male, 2 = female, other codes null plus a
flag, `age`, `weight`), the derived columns, the `_prov_*` flags, and every bronze UPPERCASE
column as delivered. The other core columns arrive with their own phases. Derived columns
are lowercase: `cpi_deflator`, `gdp_pce_deflator`, `wgt_wks`, `wgt_hrs`, `wgt_hrs_ft`,
`agely`, `weeks_worked`. Rejected: all ten core columns filled with nulls; a Boolean
`female`; an explicit bronze column list; keeping the UPPERCASE derived names.

## D-33. Topcode steps keep the source and flag the row

2026-12-23 (EP-78, Q-13). With `output_column` set, `TopcodeAdjuster` and `TopcodeCapStep`
leave the source column unchanged and write the result to the new column (`INCWAGE` →
`wage_annual_nom`, `AGE` → `age`), plus a Boolean `_prov_{step}_hit`: True when the rule
changed the value, False when checked and not hit, null when the source is null or no band
covers the year. Rejected: a per-row branch string; the name `incwage_tc`.

## D-34. CPS silver runs per survey-year file over all bronze years, with a run-report sidecar

2026-12-23 (EP-78, Q-16, Q-17). Every bronze year is cleaned, one `Pipeline.apply` per
survey-year file, into `silver/cps/{survey_year}.parquet`; the sample window is applied in
gold. `silver/cps/_RUN_REPORT.json` holds the pipeline name, `context_hash`,
`pipeline_hash`, timestamps, the sha256 of each bronze file and the StepReports. The raw →
bronze link stays outside this phase. Rejected: the window in silver; the whole collection
in one apply; Parquet key-value metadata.

## D-35. The wage topcode ships as provisional

2026-12-23 (EP-78, Q-18). `wage_topcode` stays in `pipeline.yaml` while Q-7 is open; the
schema describes `wage_annual_nom` as provisional and `INCWAGE` stays beside it. The user's
real-data run counts `INCWAGE` ≥ 99999998 per year; if any occur, the missing codes are
excluded from a hit. Rejected: removing the step until Q-7; handling missing codes now.

## D-36. Source codes that collide with a core name take a `_SRC` suffix in silver

2026-12-23 (EP-78, Q-15). DuckDB resolves identifiers case-insensitively: in a Parquet with
`age` and `AGE`, `select *` renames one to `age_1` and `"age"` silently reads `AGE` (ticket
78.1). So a bronze UPPERCASE column whose name equals a core column case-insensitively is
renamed in silver with a `_SRC` suffix (`AGE` → `AGE_SRC`, `SEX` → `SEX_SRC`); other source
codes keep their names (amends D-28). dbt models quote UPPERCASE source codes, so sqlfluff
CP02 needs no config. Rejected: renaming the core columns; dropping the source copies; a
`.sqlfluff` policy.

## D-37. dbt models name every column in lowercase

2026-12-23 (EP-78). The UPPERCASE source-code marker of D-28 lives in silver Parquet only; dbt
staging and later models read the codes unquoted, so they come out lowercase (`incwage`,
`age_src`, `classwly`). Why: sqlfluff RF06 removes the quotes and its fix hook rewrites them,
and DuckDB does not tell the cases apart anyway. Amends D-36's rule on quoting. Rejected: a
`.sqlfluff` RF06 setting; `noqa` on each source-code line.

## D-38. The CPS run report keeps one provenance record per survey year

2026-12-23 (EP-78 review). Each year's entry in `silver/cps/_RUN_REPORT.json` carries its own
`context_hash` and `pipeline_hash`, is merged into the existing report rather than replacing
it, and is written right after that year's Parquet file. Why: a `--year N` run or a run that
fails midway would otherwise leave files on disk with no record of the methodology that
built them, while dbt reads them all as one table. Rejected: partial runs only into a
separate `out_dir`; leaving it as a known limit.

## D-39. Silver writes three class-of-worker flags; gold picks the wage sample

2026-12-23 (EP-79, Q-6). Silver adds Boolean `wage_worker` (`CLASSWLY` 20/22/24/25/27/28),
`self_employed` (10/13/14) and `government_worker` (24/25/27/28); 99 and null give null,
code 20 gives null in `government_worker` (sector unknown), 0 and 29 give False. Why: under
D-20 silver records the groups and the gold wage-marts phase chooses the sample, so either
the `aa_clean/` rule (wage plus self-employed) or a private-wage-only rule can be built
there. Rejected: the legacy `cps_clean/` rule as the only flag; `aa_clean/`'s two flags
without the government one.

## D-40. Wage-sample flag names and step classes

2026-12-23 (EP-79, Q-A). Class-of-worker flags are lowercase project variables
(`wage_worker`, …, D-28); the allocation flag is provenance, `_prov_wage_allocation_allocated`
(as `_prov_wage_topcode_hit`, D-33). The steps are `AllocationFlag` and a generic
`MembershipFlag`; silver holds no combined `wage_sample` flag, gold combines the flags
(D-20). Rejected: an `is_` prefix; `wage_allocated` without `_prov_`; filter steps.

## D-41. `QINCWAGE` 1/2/3 mean allocated in every survey year

2026-12-23 (EP-79, Q-B). One band 1962–2025: `QINCWAGE` in {1,2,3} gives True, 0 gives
False, any other code null with a warning, a year in no band raises. Why: the extract's own
flag for the variable used; it equals `aa_clean/` §5 wherever the IPUMS codes are as
expected, to be confirmed by the user's count of `QINCWAGE` by survey year. Rejected: a
band-by-band port of `aa_clean/` with `QINCLONG`/`SRCEARN` from 1988; forcing 1962–67 to
null.

## D-42. An absent allocation column is a null flag, not an error

2026-12-23 (EP-79, Q-C). When the frame has no `QINCWAGE` column, `AllocationFlag` writes an
all-null flag, a `flag_column_absent` branch and a warning; the frame's own columns decide,
`SourceProfile.available_flags` stays documentation. The `skip | flag_only` strategy of the
spec goes away (no filtering under D-20). Flags for weeks and hours allocation are left to
the hours phase (Q-D). Rejected: raising on an absent column.

## D-43. `aa_clean/` is the only porting source

2026-12-23 (EP-79, Q-9). `cps_clean/` is obsolete and is not restored; ported steps cite
`aa_clean/`. Rejected: restoring `cps_clean/` and its line references.

## D-44. A class-of-worker code in no list is False with a warning

2026-12-23 (EP-79 review). `MembershipFlag` takes explicit `false_values`; a non-null code in
none of `true_values`, `false_values`, `missing_values` gives False, an `unexpected` branch
and a warning listing the codes. The CPS flags list every other D-39 group as false
(0, 29 and the other classes). Why: IPUMS `CLASSWLY` also has 21/23 (private, nonprofit) and
26 (Armed forces); a silent False would drop such workers from the gold sample without a
trace. Rejected: confirming by hand that the codes are absent; adding them to the flags now.

## D-45. `educ4` has four levels from IPUMS `EDUC` alone

2026-12-23 (EP-80, Q-A..Q-D). `educ4` is `Int8`: 1 less than high school, 2 high school,
3 some college, 4 bachelor's or more (`aa_clean` CLG and GTC merged; pre-1992 `EDUC` 120
cannot split them). Before survey year 1992 `EDUC` is highest grade completed; from 1992
attainment. Only `EDUC` is read: "12 completed, 13th attended" goes to high school, a
documented departure from `aa_clean`'s `HIGRADE` rule (D-43); `HIGRADE` is in BACKLOG.
1992+ code 71 (12th grade, no diploma) is high school; code 0 is less than high school;
1, 999 and null give null with `_prov_education_bridge_missing`. The crosswalk may gain
columns later (a five-level or years-of-schooling column). Rejected: `educ5`; adding
`HIGRADE` now; a diploma-based 71.

## D-46. Crosswalks are year-ranged CSVs mapped by a generic `CrosswalkMap`

2026-12-23 (EP-80, Q-E..Q-J). Crosswalks live in `config/cleaning/crosswalks/*.csv`
(`CleaningContext.crosswalks`, keyed by file stem) with `start_year`/`end_year` per row,
inclusive, against survey `YEAR`; a code outside its range is unmapped. `CrosswalkMap` is
one generic step (the occupation mapping reuses it): unmapped code → null output, flag True,
an `unmapped` branch and a warning listing (year, code) pairs. No `EducationBridgeConfig`;
`QEDUC` gets no flag this phase (BACKLOG). Rejected: a dedicated `EducationBridge` step;
YAML crosswalks; raising on an unmapped code.

## D-47. Pre-1992 `EDUC` also lists the group codes

2026-12-23 (EP-80 review). The 1962–1991 crosswalk rows add 70 (Grade 12) → 2 and 10, 20,
30 → 1, so a group code that occurs in a grade-completed year maps instead of going
unmapped. Rejected: adding codes only after the user's real-data check of observed codes.

## D-48. Hours and weeks are range-checked values, not a filter

2026-12-23 (EP-81, Q-C..Q-E). A generic `RangeCheck` step writes `usual_hours` (`UHRSWORKLY`,
survey years 1976–2025, [1, 99], 999 NIU) and `weeks_worked` (`WKSWORK1`, 1976–2025,
[0, 52], 0 is a value) as Float64; a value outside its band is null with
`_prov_{step}_out_of_bounds`, a missing code null with `_prov_{step}_missing`, a year in no
band null with a warning. Bands are step parameters in `pipeline.yaml`, so an alternative
range is an edited YAML with a new `pipeline_hash`. Hours are topcoded 99 → 98 by
`TopcodeCapStep` (`aa_clean/clean7909km.do:60`). No rows dropped (D-20). Rejected: a row
filter; a `bounds/` sub-context; a `FunctionStep`; one band per topcode period.

## D-49. Full-year and full-time are separate Boolean flags; FTFY is combined in gold

2026-12-23 (EP-81, Q-A, Q-B). `full_year` = `WKSWORK2` ∈ {4,5,6} (40–52 weeks, all years,
`clean7909km.do:124`); `full_time` = `usual_hours` ≥ 35 (AKK 2008, `clean7909km.do:122`
comment); `full_time_self` = `FULLPART` == 1 (aa_clean's coded `fulltime`, all years; null
with a warning while `FULLPART` is absent from bronze). Silver has no combined `ftfy`
column and no FTFY-equivalent: gold computes the equivalent as Σ`wgt_hrs` / 2080 per cell.
Rejected: `FTFYNormalizer`/`_prov_ftfy_years`; a continuous `ftfy_equiv` column; `FULLPART`
as the only full-time rule.

## D-50. Allocation flags for weeks and hours

2026-12-23 (EP-81, Q-F). `AllocationFlag` steps write `_prov_weeks_allocation_allocated`
(`QWKSWORK`) and `_prov_hours_allocation_allocated` (`QUHRSWORKLY`): 1 True, 0 False, one
band 1962–2025, `uncovered_years: error`, absent column → null flag (D-42).

## D-51. `race3`, `educ_years` and `pexp` follow aa_clean in full

2026-12-23 (EP-81, Q-G, Q-H). `race3` (`Int8`): `RACE` 100 → 1 white, 200 → 2 black,
every other code (post-2003 multiracial included) → 3 other; `HISPAN` is not read.
`educ_years` comes from a crosswalk keyed by `EDUC` × `sex` × `race3`: pre-1992 grade
completed as years (group codes at midpoints), 1992+ the six-cell constants of
`aa_clean/cps_exper_post92.do`. `CrosswalkMap` gains optional `key_columns`.
`pexp = max(min(age − educ_years − 7, age − 17), 0)` on survey age after topcode
(`clean7909km.do:103`). Rejected: one constant per `educ4`; the white-male row only; Mincer
`age − S − 6`; age in the income year.

## D-52. Labour-supply weights from the cleaned hours and weeks

2026-12-23 (EP-81, Q-J). `DerivedWeightsStep` gains `hours_column` and runs on
`weeks_worked`/`usual_hours` → `wgt_wks`, `wgt_hrs`, `wgt_hrs_ft` (D-32 names), placed after
the pre-1976 bridges. Rejected: products in gold; reading raw `UHRSWORKLY` (999 would leak).

## D-53. Pre-1976 bridges fit on donors passed in by the pipeline

2026-12-23 (EP-81/82, Q-K, Q-8, P-A..P-G, S-1..S-8). Years before 1976 are in scope. A fit
on data outside the frame uses donors the pipeline passes into the context
(`CleaningContext.donors`, key `cps_1976_78`: silver 1976–78), never committed tables:
fitted values depend on the dataset and the study, not the product. The silver runner builds
1976+ first; the donors' sha256 enters `context_hash`. Each method is one `FunctionStep`
function that fits and applies in one call, chosen by name in `pipeline.yaml`:
- weeks: `bridge_weeks_aa_cell_means` (the refactored `bridge_weeks_pre_1976`): unweighted
  mean `weeks_worked` by `sex` × `race3` × `WKSWORK2` bracket (`clean7678km.do:134-140`);
  interval midpoints are a later option (BACKLOG).
- hours: `impute_hours_aa_regression` (default; aa_clean §6.4 weighted OLS per
  `sex` × `race3`, the NILF-men double constant of `clean7678km.do:201` kept) or
  `impute_hours_cell_means` (the same design as saturated cell means). Only rows that worked
  last year (`WKSWORK2` 1–6) are imputed; a term with no variation gets 0 and a warning, as
  Stata. Hours-last-week brackets are internal; `nilf` (`EMPSTAT` 30–36) is a silver column,
  its removal is a gold decision.
- donor sample: aa_clean's (civilians, weeks 1–52, age ≥ 17, valid weight) over silver.
- `full_time` before 1976 is an option: `aa` (default; null where hours are imputed,
  `BandFlag.null_where`) or `imputed_threshold`.
- fitted values go to `silver/cps/_PRE1976_FITS.json` (under `data/`, not committed).
- missing or stale donors (other `pipeline_hash`) raise, naming each year, its reason and the
  rebuild command; `clean_cps_silver --with-donors` rebuilds them in the same run.
This amends D-6 (the exception for fits outside the frame) and D-16 (the context carries a
side input). Rejected: an offline fit job with stored tables; committing tables to `config/`;
appending donors to the target frame; a `CellMeanBridge` step class; raising on a collinear
term.

## D-54. Real wages are a separate phase

2026-12-23 (EP-81, Q-I). Real wages, the deflator past income year 2008, the base year and
Q-7 go to a phase "CPS real wages" before the wage marts.

## D-55. `RACE` 999 is missing, provisionally

2026-12-23 (EP-81, ticket 81.3). `RACE` 999 ("Blank") gives null `race3` with
`_prov_race_bridge_missing`, so `educ_years` and `pexp` are null for such rows. Provisional:
revisited in Q-9. Rejected for now: 999 → 3 (other).

## D-56. Pre-1976 bridge details

2026-12-23 (EP-82, Q-A..Q-H). `AHRSWORKT` 999 (NIU, not at work) is 0 hours and 99 falls in
the 60+ bracket in every year; other codes above 99 are null with a warning. Pre-1976
`WKSWORK2` 0 gives `weeks_worked` 0, not flagged as imputed; 9 gives null. A row with a null
hours input (`full_time_self`, `nilf`, `AHRSWORKT`) is not imputed (branch `missing_input`)
and such donors leave the fit. An imputed `usual_hours` outside [1, 98] is clipped to the
band. Donors are stale when their `pipeline_hash`, donor-free `context_hash` or
`bronze_sha256` differs from the current run; a missing file or report entry is "missing".
`nilf`: True for `EMPSTAT` 30–36, False for 1, 10, 12, 20, 21, 22, null for 0, other codes
False with a warning. The weeks cell is the `WKSWORK2` code, with a `donor_bracket_mismatch`
count. The bronze columns are already extracted for every year, so no re-extract is needed.
Rejected: 99 → 0 in 1964–67; 999 → null; Stata's missing-as-0 indicators; null or a schema
change for out-of-band hours; staleness by `pipeline_hash` alone.

## D-57. The NILF-men double constant is not kept; one hours method

2026-12-23 (EP-82). `clean7678km.do:201` adds the constant twice for NILF men, about 10–20
hours a week; treated as an aa_clean error. `impute_hours_aa_regression` uses `b_NILF` for
both sexes. Since the design is saturated, its predictions equal weighted cell means, so
`impute_hours_cell_means` is not built (BACKLOG). This amends D-53. Rejected: keeping the
quirk as the default; keeping it as an option.

## D-58. NILF rows need no last-week hours; FULLPART is required

2026-12-23 (EP-82 review). A row with `nilf` True has 0 hours last week whatever its
`AHRSWORKT` (`clean7678km.do:54`), so a null or invalid `AHRSWORKT` there is not a missing
input: the row is imputed and such donors stay in the fit. This narrows D-56. `full_time_self`
raises when `FULLPART` is absent (`absent_column: error`), since the hours bridge depends on
it and the column is in every bronze year. Rejected: `missing_input` for NILF rows; a null
flag for an absent `FULLPART`.

## D-59. Annual wage: aa_clean's components, multiplier only on real topcodes

2026-12-23 (EP-83, Q-7). From survey year 1988 the annual wage is aa_clean's `incer1+incwg1`:
IPUMS `INCLONGJ` (for wage earners, by `SRCEARN`) + `OINCWAGE`, each against its own topcode
(MAXER 99999/150000/200000 for 1988–95/1996–2002/2003–09, MAXWG per year,
`clean7909km.do:526-576`); before 1988 `INCWAGE`. This needs an `OINCWAGE` backfill extract by
the user. The 1.5 multiplier applies only in years where the public file holds the topcode
value itself; it is off where Census or IPUMS replaced topcoded values (cell means, swaps),
checked against the IPUMS "Income Top Codes" tables. Survey years 2010–2025: no multiplier by
rule. Missing codes 99999998/99999999 give null `wage_annual_nom`, no hit and
`_prov_wage_topcode_missing` True (D-27; closes D-35's deferral). Rejected: `INCWAGE` in every
year; 1.5 everywhere; off everywhere; a warning gap after 2009.
Amended by D-107: `cps` keeps 1.5 in every year through 2009, with no check by year.
Amended by D-132: `cps` has no thresholds from 2010.

## D-60. Real wages: PCE, base 2008, one rebuilt series

2026-12-23 (EP-83). `wage_real_wk`/`wage_real_hr` use the PCE deflator, base year 2008 = 1.0
(aa_clean's base). Both deflator tables are rebuilt for income years 1961–2024, 1962 included,
from one current vintage (PCE: BEA NIPA T1.1.4 line 1; CPI-U: CUUR0000SA0 annual average),
with source and vintage in the yaml; the user supplies the values. Rejected: CPI-U; both
pairs; base 1990 (`REF_YEAR`) or the latest year; splicing onto aa_clean's values at 2008;
null real wages for income year 1962.

## D-61. Wage rates in silver

2026-12-23 (EP-83). `wage_nom_wk = wage_annual_nom / weeks_worked` for any row with both > 0,
`wage_nom_hr = wage_nom_wk / usual_hours`; gold filters on `wage_worker` (D-20, D-39). Rate
topcode flags `_prov_wage_rate_topcode_wk/_hr` (the hourly flag also marks the cap); bottom-code
flags `wage_low_wk/_hr` ($40/week, $1/hour in 1982 dollars) and `wage_low_wk_km/_hr_km` ($67,
$1.675), null where the rate is null (D-27). Rejected: only `wage_worker` rows; Stata's
missing-as-0 flags.

## D-62. aa_clean wage-flag quirks are fixed

2026-12-23 (EP-83). The `3.615` typo for 53.615 (`clean7678km.do:334`) is fixed. Hourly cap
bands match on survey year everywhere (as `clean7909km.do:620-625`); the cap applies in every
year, 1962 and 1964–67 included; the 1962–64 rate-flag threshold is that years' topcode 90000.
Rate-flag and cap thresholds use the same multiplier as the annual topcode in that year.
Rejected: replicating each quirk; a fixed T×1.5.
Amended by D-132: `cps` has no cap from 2010.

## D-63. A `gte` topcode hit takes the threshold times the multiplier; PCE is line 2

2026-12-23 (EP-83 review). A `gte` hit is replaced by threshold × multiplier, as aa_clean
does (`replace incer1=MAXER*1.5 if incer1>=MAXER`, `clean7909km.do:575-576`); an `exact` hit
still multiplies the value, which equals the threshold. Correction to D-60: the PCE price index
is BEA NIPA T1.1.4 line 2 (line 1 is GDP). The silver run needs `OINCWAGE` in every bronze
year and raises until the user's backfill; the phase merges with this gap recorded. The 1988+
allocation flag stays on `QINCWAGE` for now; aa_clean's component flags for wage earners
(`clean7909km.do:431-434`) are in BACKLOG, to settle before the wage marts phase. Rejected:
value × multiplier on `gte`; holding the merge for the backfill; optional components.

## D-64. A `gte` hit with multiplier 1.0 keeps its value

2026-12-23 (EP-83 review round 2). Where the multiplier is 1.0 (survey years 2010+, and years
whose file replaced topcoded values, D-59), a `gte` hit keeps the value as delivered; the hit
flag is still True for a value ≥ the threshold. Only a multiplier other than 1.0 replaces the
value with threshold × multiplier (amends D-63). Rejected: cutting the value to the threshold.
Amended by D-132: `cps` has no thresholds from 2010, so its flags there are null.

## D-65. One PCE vintage from FRED, uncovered years raise

2026-12-25 (EP-84). The PCE table is replaced as a whole by FRED `DPCERG3A086NBEA` (BEA NIPA
T1.1.4 line 2, 2017=100) for income years 1961–2024, value = index[2008]/index[year], and
`uncovered_years` becomes `error` (completes D-60, D-63 for PCE). Old values move by at most
2.2%. The CPI table stays as it is, since no mart reads it (BACKLOG). Rejected: adding only the
missing years, which mixes two vintages.

## D-66. From survey year 1988 the wage allocation flag comes from the components

2026-12-25 (EP-84). `QINCWAGE` is null in every bronze year from 1988, so there the flag is
True when `SRCEARN` = 1 and (`QINCLONG` in {1,2,3} or `QOINCWAGE` = 1), as
`clean7909km.do:433-434`, with codes 2 and 3 added to agree with D-41. `SRCEARN` other than 1 or
null gives False; for `SRCEARN` = 1 a null component with no True one gives null. Before 1988
`QINCWAGE` stays (refines D-41, D-42, amends D-63). Rejected: only code 1; keeping `QINCWAGE`.

## D-67. CPS wage marts: samples, weights and cells

2026-12-25 (EP-84). Two marts, `cps_wages_weekly` and `cps_wages_hourly`, one row per
`income_year` × `sex` × `educ4` × ten-year `pexp` bin ([0,10) … [30,40), 40+ out, as AKK 2008
and AA 2011). Each uses its own Katz-Murphy low-wage flag. Topcoded and pre-1976 imputed rows
stay; `nilf` is not a filter (closes the question left by D-53); zero weights are out. Columns:
weighted arithmetic mean, weighted mean of logs, `n_obs`, weight sum. A thin cell stays with its
`n_obs` and an empty cell has no row; smoothing by regression belongs to the model phase.
Rejected: a minimum `n_obs`; a full grid; one long table; the hourly threshold for both marts.

## D-68. CPS mart samples are user settings in dbt `vars`

2026-12-25 (EP-84). `dbt/dbt_project.yml` holds the settings; an unknown value fails the build.
First value = default:

- `cps_weekly_sample`: `ftfy` | `all_workers`; `cps_hourly_sample`: `all_workers` | `ftfy`;
- `cps_full_time_flag`: `self` (`full_time_self`) | `hours_from_1976` (`full_time` from survey
  year 1976, `full_time_self` before) | `hours` (`full_time`);
- `cps_worker_class`: `private_and_government` (aa_clean, AKK, AA) | `private`;
- `cps_age_min` / `cps_age_max`: 17 / 65, survey age, i.e. 16–64 in the income year;
- `cps_allocated`: `drop_earnings` | `drop_earnings_weeks_hours` (all three, in both marts) |
  `keep`; a null flag is kept;
- `cps_weights`: `akk` (`wgt_wks` weekly, `wgt_hrs` hourly) | `person` (`weight`, AA 2011);
- `cps_labor_sample`: `wage_and_self_employed` | `all_workers` (adds unpaid family workers).

Replaces the note in `docs/harmonization_cleaning_plan.md` that excludes government workers.
A friendlier interface is in BACKLOG. Rejected: fixed choices; defaults spread over the models.

## D-69. Labour-supply mart for the Katz-Murphy model

2026-12-25 (EP-84). `cps_labor_supply` has one row per `income_year` × `sex` × `educ4` × single
year of `pexp` (0–39, rounded down), as AKK 2008, appendix E: hours of all in `cps_labor_sample`,
with the weekly and the hourly mean wage of the same cell beside them, so the model can run on
either price while ORG data is absent. Of the settings only the age range and
`cps_labor_sample` affect hours; the others describe the price sample. Efficiency units stay in
the model phase. Rejected: a separate later phase; ten-year cells for hours.

## D-70. Longest-job earnings keep their losses and are not called a wage

2026-12-25 (EP-84). IPUMS `INCLONGJ` is negative for some self-employed (business or farm losses,
down to -9999): 13,197 civilians aged 17+ in survey years 1988–2025. The silver schema required
`wage_longest_job_nom` >= 0, so a rebuild stopped at 1988. The column becomes
`earn_longest_job_nom` and may be negative. `wage_other_nom`, `wage_annual_nom` and the wage rates
stay >= 0: the annual wage takes `INCLONGJ` only for a wage-code `SRCEARN` (D-59). Rejected: the
old name with negative values; null outside `SRCEARN` = 1, which loses self-employed earnings.

## D-71. The 2014 split sample keeps both parts, weighted 5/8 and 3/8

2026-12-25 (EP-84, found on the first real build). In survey year 2014 `HFLAG` 0 (the 5/8 file,
traditional income questions) and 1 (the 3/8 file, redesigned questions) each carry `ASECWT` for the
whole population (313.4 million each), so pooled hours and weight sums were doubled. Silver `weight` is `ASECWT` × 5/8
for `HFLAG` 0 and × 3/8 for `HFLAG` 1, in that year only; `wgt_wks` and `wgt_hrs` follow, and the
source `asecwt` stays as it is. The factors are the sample design shares, a practice from the IPUMS forum and not an
official rule; IPUMS and Census advise one part per comparison (0 with earlier years, 1 with later
ones). Closes the 2014 question of D-30. Rejected: only one part.

## D-72. Pre-1992 `EDUC` 73 is high school, 12 years

2026-12-25 (EP-84). Before survey year 1992 code 73 marks those who finished grade 12 and less than
one year of college (IPUMS forum), which D-45 puts in high school, but the crosswalks lacked the
code: 3–4% of wage workers had no `educ4`. `cps_educ_educ4.csv` gives 2 and `cps_educ_years.csv` 12
years, as for code 72; mean log weekly wages of the two codes differ by at most 0.021 in 1976, 1985
and 1991. Rejected: some college; leaving it null.
Superseded by D-89.

## D-73. The labour-supply mart starts at income year 1963

2026-12-25 (EP-84). In survey year 1962 a quarter of the weighted sample has a missing `INCWAGE`, and
45 million are wage workers against 65 million in 1964, so 1961 hours are about 30% too low.
`cps_labor_supply` drops income year 1961; the wage marts keep it. Income year 1962 is in no mart,
because survey year 1963 has no education (aa_clean skips it too). Rejected: dropping 1961 from all
marts; keeping it with a note.

## D-74. The model layer comes first, proven by `college_gap`

2026-12-25 (EP-85). EP-85 builds the framework; the trial Katz-Murphy model is the next phase, with
its own methodological questions. A model is one or several pure functions in `src/models/`: Polars
frames and parameters in, result tables and diagnostics out, no other `src` import. A connector in
`src/pipelines/` runs it from `config/models/<run>.yaml`. The first model is `college_gap`, the
college/high-school log wage gap with fixed sex × experience weights (a cell's share averaged over all
years and education groups), as in the user's notebook; it does not settle the Katz-Murphy weights.
Rejected: one phase; a toy model, which checks nothing on real data.

## D-75. The model-input manifest records facts read from storage

2026-12-25 (EP-85), amends D-27. `_MANIFEST.json` holds the sha256 and row count of each exported
file, the SQL of the staging and intermediate views read from the warehouse (it shows the `cps_*`
settings in force), and the distinct `context_hash`/`pipeline_hash` pairs of the silver run reports. dbt's
`manifest.json` is not used: `dbt parse` rewrites it without building anything. Known gap: a mart
table older than its view is not detected.

## D-76. A model run overwrites its folder

2026-12-25 (EP-85). Snapshot and results live in one folder per run name (the YAML file name), under
`model_input/<run>/` and `outputs/models/<run>/`, and a new run replaces them. A variant worth keeping
gets its own YAML. Run history is left to MLflow later (BACKLOG). Rejected: a folder per content hash.

## D-77. Model results are Parquet, read back by dbt outside the normal build

2026-12-25 (EP-85). The connector writes Parquet to `outputs/`, never to DuckDB. dbt reads it as a
source through views tagged `model_outputs`; the default selector in `dbt/selectors.yml` excludes the
tag, because on a fresh warehouse the files do not exist yet. After a model run:
`dbt build --select tag:model_outputs`. Rejected: direct writes to DuckDB; a dbt `var`.

## D-78. One Dagster asset per model YAML, started by hand

2026-12-25 (EP-85). Each file in `config/models/` becomes an asset that depends on its marts, which
Dagster knows from the dbt code location. A job cannot span two code locations, so the order is by
hand: dbt build, model, read-back. Automatic runs come later (BACKLOG). Rejected for now:
automation conditions, which could overwrite results unasked.

## D-79. Education is `educ_group`, with the grouping named in `educ_scheme`

2026-12-25 (EP-86), amends D-28, D-45, D-67 and D-69, where the column was `educ4`. Silver, the wage
sample and the marts carry one neutral column `educ_group`; its crosswalk is chosen by
`crosswalk_key` in `config/cleaning/cps/pipeline.yaml`, one grouping at a time. `CrosswalkMap`
writes that key into `educ_scheme` on every row, so the name cannot drift from the crosswalk used.
The CSV defines the codes: the schema and dbt check only `>= 1`. The default is `cps_educ_educ5`
(4 bachelor's, 5 post-college); `cps_educ_educ4` stays as the alternative. Before survey year 1992
`EDUC` 110 and 121 (4 and 5 years of college) are group 4 and 122 (6 and more) group 5, as in
`aa_clean/clean7909km.do:76-77`; from 1992, 111 is 4 and 123-125 are 5. D-45 rejected `educ5` because of
code 120 (5+ years), but stored silver has no such row; `educ5` leaves 120 unmapped, so it would
warn. To check in the Katz-Murphy phase: code 120, and the 17-year boundary (the appendix of
Autor, Goldin and Katz 2020 says "exactly 16" and "17+"). Rejected: a dbt variable choosing
between two silver columns; both groupings stacked in the marts; run metadata only.

## D-80. The connector checks the grouping a model expects

2026-12-25 (EP-86). A model YAML may have a fourth key, `schemes`, naming the expected value of
each input column that ends in `_scheme`. The connector compares it with the data before the model
runs, and an unnamed scheme column is an error. The model stays pure. Rejected: a check inside each
model, which a new model can omit.

## D-81. `college_gap` joins bachelor's and post-college at fixed shares

2026-12-25 (EP-86), amends D-74. The user asked for consistency with the literature: this is a
replication on wider data. Autor, Katz and Kearney (2005, NBER 11627, appendix D) and Acemoglu and
Autor (2011, figure 1) average 40 sex × education × experience cell means with fixed weights, each
cell's mean share of hours over the years. So inside a sex × experience cell the college codes are
averaged with fixed shares, each code's mean share over all years; across cells the D-74 weights
stay. With one code the result is unchanged. Growth of the post-college share no longer raises the
gap. Still different from the papers, for the Katz-Murphy phase: they weight by hours of all
workers (we use the mart's `weight_sum`), take predicted wages from a regression, and use
four experience groups. Rejected: each year's own shares (kept as `gap_raw`); bachelor's only.

## D-82. `college_gap` follows the papers: predicted wages and hours weights, as settings

2026-12-25 (EP-87), amends D-74 and D-81. The user asked for a closer replication, with the variants
switchable in the model YAML. `wage_method: predicted` takes cell wages from a regression per year and
sex of log wage on education dummies, quartics in experience by education and race dummies (Acemoglu
and Autor 2011, figure 1; Autor, Katz and Kearney 2005, appendix D). `weights: hours` takes the fixed
shares from the hours of all workers in `cps_labor_supply`. `max_experience` is 39 or 48, and 48 adds a
fifth experience group. `college_gap` runs on predicted wages, hours weights and 39; the EP-86 variant
stays available through `cell_means` and `wage_sample`. Region, which the papers include, is left out:
silver does not carry it. Correction to D-81: it lists four experience groups as a difference from the
papers, but the gap has had them since D-67. Rejected: adding region now; keeping the old default.

## D-83. Marts carry experience up to 48 years, and a wage-cell mart feeds the regression

2026-12-25 (EP-87), amends D-69. `pexp_year` and `cps_labor_supply` go to 48 years, the most that ages
17-65 allow, and each model cuts at 39 or 48. The authors' replication package of Acemoglu and Autor
counts 0-48 and has a fifth wage group at 45 years; Autor, Katz and Kearney stop at 39. `cps_wages_weekly`
and `cps_wages_hourly` keep their four ten-year bins (D-67). The new mart `cps_wage_cells` has mean log
wages by year, sex, education, race and single year of experience: weighted least squares on cell means
equals the regression on persons, because every regressor is constant in a cell. Rejected: 0-39 in the
marts; person-level input to a model.

## D-84. Relative supply uses relative wages averaged over years

2026-12-25 (EP-87). A cell's efficiency unit is its wage relative to men with high school and 10 years
of experience in the same year, averaged over years (`efficiency: average`), as in the do-file of the
Acemoglu and Autor package. `annual`, each year's own relative wage as the text of Autor, Katz and
Kearney (2005, appendix E) says, stays as an option: on the package's own cells it gives a supply
coefficient of +0.09 for 1963-1987, where the published one is about -0.61. `wage_years` sets the years averaged,
null for all. Some college counts half to each side. Hours in cells with no unit are left out and their
share is reported. Rejected: a ratio of average wages; filling cells without a wage.

## D-85. Two Katz-Murphy runs, each against its own table

2026-12-25 (EP-87). `katz_murphy_aa` is compared with Acemoglu and Autor (2011, table 8) and
`katz_murphy_akk` with Autor, Katz and Kearney (table 2); each repeats the paper's windows and trends
and adds windows to 2024. AA: experience to 48, weight and wage years 1963-2008. AKK: experience to 39,
weight years 1967-2002, wage years 1963-2003. AKK give no averaging period, because they describe yearly
wages; the paper's whole sample is used, as the AA code does. All periods are YAML settings, so a run can be
extended to the full period without code. Rejected: one run for both papers; `annual` for AKK.

## D-86. The 17-year boundary before 1992 stays as in `aa_clean`

2026-12-25 (EP-87), closes the checks left by D-79. Before survey year 1992 `EDUC` 121 (5 years of
college) stays in group 4: the cell program of the Acemoglu and Autor package also puts 16 and 17 years
in college and 18 and more in post-college. Code 120 stays unmapped, because stored silver has no such row.
Rejected: "17+" as post-college, as the appendix of Autor, Goldin and Katz (2020) words it.

## D-87. Each education group is averaged with its own cell shares

2026-12-25 (EP-87), amends D-74 and D-81. `cell_shares: own` weights a cell of sex, education and
experience by its own mean share of hours, so college and high school each keep their own mix of sex
and experience. `common`, the rule so far, gives both sides the same sex × experience shares. All
three shipped runs use `own`. Acemoglu and Autor (2011) describe both: the text gives each group's share of
hours, the note to figure 1 the share of each sex by experience group. Their published series settles
it: for 1963-1987 the difference from it has a standard deviation of 0.003 with `own` and 0.008 with
`common`, and the supply coefficient is -0.598 and -0.489, against -0.612. Rejected: `common` as the
default; no setting.

## D-88. Experience is rounded to the nearest year

2026-12-25 (EP-87), amends D-67, D-69 and D-83. The dbt variable `cps_experience_rounding` is
`nearest` (default, as the cell program of Acemoglu and Autor) or `floor`, the rule so far. It sets
`pexp_year` and the ten-year `pexp_bin`, so the values of all four marts change. It matters from
survey year 1992, when years of schooling, and so experience, stop being whole numbers: with `floor`
the gap steps up against the published series from income year 1991 (mean difference 0.014, with
`nearest` 0.004). Silver keeps the unrounded `pexp`. Rejected: `floor` as the default; no setting.

## D-89. Pre-1992 `EDUC` 73 is some college

2026-12-25 (EP-87), replaces D-72. Before survey year 1992 code 73 means grade 12 finished and less
than one year of college. `aa_clean/clean7678km.do:89` puts these people in some college
(`educomp==12 & grdcom==2`), so both `cps_educ_educ5.csv` and `cps_educ_educ4.csv` now give 3. Years
of schooling stay 12, as in the same file. The code holds about 3.5% of hours; with it in high
school our log relative supply was 0.06 below the authors' series up to income year 1990, and
without it the largest difference is 0.014. Silver has to be rebuilt. Rejected: changing `educ5`
only, which would give code 3 two meanings; keeping D-72.

## D-90. What stays different from the authors' cells

2026-12-25 (EP-87). The predicted wages in the Acemoglu and Autor package fit ours better when
bachelor's and post-college share a quartic in experience (standard deviation of the difference
0.017 against 0.086), but the user keeps one quartic per group in `katz_murphy_aa` and
`college_gap`; `quartic_groups` switches it. The supply coefficient changes by 0.005 for 1963-1987.
Their fixed weights are built on weeks of labour, while the text and we use hours; this moves the
gap by at most a few thousandths.

## D-91. The GE model specification is the last phase

2026-12-26. The draft "Model specification" meant the general-equilibrium model, but stood first in
the plan, before the work it depends on. The user moved it to the end, as "GE model specification":
it needs further data sources, occupations, a generalised framework and harmonised data. It does not
start before the phases ahead of it are closed. So Q-5 on occupations no longer waits for the
specification and is answered at the start of the occupation phase. The BEA exception (D-24) stays
until the specification, as before.

## D-92. One config and one silver folder per research

2026-12-26 (EP-88). `config/cleaning/<name>/` builds `silver/<name>/`; `cps` is the Katz-Murphy
research. Its universe, core columns and its wage, education and labour rules bind that config
only. Why: the user chooses the microdata variables and the cleaning steps, also for research
that is not about income, and a trial must not touch the published numbers. Amends D-20, D-28,
D-30 and D-32. Rejected: one configurable pipeline for every research.

## D-93. The general silver check is a key and a weight

2026-12-26 (EP-88). `survey_year`, `SERIAL`, `PERNUM` and `weight` are required, and the first
three are non-null and unique together. Any other schema column is checked only if present. General
limits: `usual_hours` 0-99, `age` >= 0 and nullable, `educ_years` >= 0. Checked on real silver:
the key holds in all 64 years, while `CPSIDP` is empty in part or whole in 27. Accepted: a lost
Katz-Murphy column is caught by a config test or by dbt, not by the schema, and no check caps
`educ_years`. Rejected: the ten core columns as required; `income_year` as required.

## D-94. Descriptions give the meaning, the config gives the method

2026-12-26 (EP-88, Q-10). A silver column's description says what it means, its unit, codes and
what null means; the schema and dbt staging share the text. The method is in the function and in
`pipeline.yaml`. The config folder that built a year is copied beside silver, in
`_config/<pipeline hash>_<context hash>/`, and named in the year's report record; crosswalk CSVs
are not copied, the hash covers them. A run warns when a folder mixes versions. Extends D-38,
amends D-26 (the base year is in the copy). Rejected: method text generated from the steps; a
method text in YAML; copying `pipeline.yaml` alone, which hides a topcode change.

## D-95. A function step may work on columns

2026-12-26 (EP-88). `inputs: {argument: column}` and `output: <column>` in YAML bind a function
that takes and returns Polars expressions, so column names are not fixed in the code;
`potential_experience` is the first. Functions that write several columns or read the context
keep the table form. A research's own functions go to `src/cleaning/functions/`, because
`custom_functions.py` is hashed whole and a new function there would change the hash of every
config. Amends D-18.

## D-96. The extraction request is `extract.yaml` in the research's config

2026-12-26 (EP-88). It lists the IPUMS samples and variables, and replaces `CPS_VARS` and
`IPUMS_EXTRACTS`. Its samples also set the years a run cleans by default. Bronze stays shared,
with one sample per year, and its column contract stays in `config/parsing/`. Amends D-34.
Rejected: a separate `config/extraction/`; cleaning every bronze year, which breaks one research
when another downloads a year.

## D-97. Shared inputs do not leak between researches

2026-12-26 (EP-88). Donors are read only for steps that have a `donor_key`, and a crosswalk is
loaded, and hashed, only if a step names it. Accepted: a variable downloaded for one research also
appears as a source column in the others' silver. Amends D-46 and D-53.

## D-98. A rebuild reports changed numbers

2026-12-26 (EP-88). Before a year's file is replaced, row counts, null shares and means are
compared, and a difference is a warning, not an error. A change that keeps all three is not seen.
A test keeps `split_sample_weight` and `wage_rate_topcode` in the Katz-Murphy config, because
dropping them changes numbers without failing any check.

## D-99. CPS staging is `select *`

2026-12-26 (EP-88). The view passes every silver column, so only columns that gold names are
needed. Source codes keep their UPPERCASE names there and lose their DuckDB comments; queries
work in either case. Amends D-37. Rejected: an explicit list; filling a missing column with nulls,
which empties the samples silently.

## D-100. Gold tables are declared in YAML

2026-12-26 (EP-89). `config/gold/<name>.yaml`, one file per research, names the silver folder and
the tables. A table has cells (columns) and blocks; a block has a sample, a weight and statistics
from a closed list. The file has no formulas, thresholds or branches: they would grow into a
home-made SQL. A table that does not fit stays SQL, and the existing Katz-Murphy marts are kept.
The approach is tried on copies of the Katz-Murphy marts before a new model; if a copy needs a
formula in the YAML, work stops and the user decides. The user starts before a second research
exists, an accepted exception to the rule of two. The trial shows that the numbers are right, not
that the format suits other models. Rejected: conditions and expressions in YAML; a file of named
settings only, which leaves a new user writing SQL.

## D-101. Silver marks, gold selects

2026-12-26 (EP-89). Silver prepares variables, weights and Boolean flags; a gold block combines the
flags with `include` (each must be true) and `exclude` (none may be true). A null flag therefore
fails `include` and passes `exclude`, as a null allocation flag does in the Katz-Murphy sample.
Another variant of a sample rebuilds gold only; a new flag, or a new age limit, still needs silver.
Silver drops only rows that no variant needs. A column absent from some year's silver file is an
error: `union_by_name` reads it as null, and the year would leave the table silently. Extends D-92.

## D-102. What gold computes and what the model computes

2026-12-26 (EP-89). A statistic that needs the individual records of a cell (mean, median,
percentile) belongs to gold, because the model receives only cells. What needs only the finished
table (differences, ratios, values relative to a base year, window functions) belongs to the model.
The list starts with what Katz-Murphy uses: mean, mean of the log, total. Others are added when a
model needs them. The weight is always written in the file: its choice is methodology that no check
can confirm. The number of observations is always in the table and shows thin cells. A flag that
compares a record with a mean over several years, or over a sample that varies, is prepared in gold
in SQL, because the cleaning pipeline sees one year at a time and the sample is chosen in gold.
Rejected: such a mean as a cleaning step, which would silently give the mean of one year.

## D-103. A command writes the dbt SQL; dbt stays for EP-89

2026-12-26 (EP-89). dbt cannot build a model from a YAML file, so `src.jobs.build_gold_models`
writes plain SQL from `config/gold/` to `dbt/models/generated/`, which is committed; a unit test
fails when the files are out of date. `src/gold/` returns a SELECT and knows nothing of dbt, so
leaving dbt later does not touch the format. Whether dbt stays after EP-89 is decided later
(`BACKLOG.md`): it is more tool than ten models need, but its tests and the stop on a failed one
would have to be rebuilt, and changing it now would blur the cause of a difference in numbers.
Rejected: a macro, which the tests cannot run; generated SQL outside git; YAML tables built by
Python beside dbt marts, which keeps every cost of dbt and adds a second builder.

## D-104. Rows, nulls and totals of a YAML table

2026-12-26 (EP-89). A null in a cell column fails the build by the column's name. Within a block's
sample, a row leaves the whole block if its weight is null or zero or any value of the block is
null, so `n_obs` describes every number of the block; statistics with different samples need
different blocks. A cell appears if any block has a row, or, with `rows_from: <block>`, only if
that block has one. `total: true` is the sum of the weights themselves (hours, people), written as
`<block>_total`; the total of weight times value is the mean times the weight sum. Rejected:
dropping rows with a null cell, a silent loss; a separate sample per statistic within a block.

## D-105. The manifest follows `ref()` to its silver

2026-12-26 (EP-89). From each exported mart, `ref()` is followed through the `.sql` files to the
staging views, and the silver folder is read from the SQL of those views in the warehouse. `views`
holds only the views reached. A table older than its `.sql` file is not detected. The Katz-Murphy
manifest hash changes once, the data do not. Amends D-75. Rejected: a `silver` key in the model
YAML, which nothing checks; dbt's `manifest.json`.

## D-106. Census and NBER CPS files may build their own silver

2026-12-26. IPUMS ASEC stays the main CPS source. Beside it, the March files of the Census Bureau
and the ORG files (NBER and IPUMS) may each feed a silver folder of their own (D-92), so that a
consistent series exists when IPUMS is unavailable or unwanted. A research names one source, and
series from different sources are compared, not spliced. The Mare-Winship and basic monthly bronze
already loaded keeps its role of validation. Amends D-25, which rejected a second CPS silver.
Rejected: only thresholds changed in the IPUMS config, since the ORG measures another wage and the
Census files have other codes.

## D-107. `inequality`: Pareto to 1993, Census swap values 1994–2010

2026-12-27 (EP-90). A new research, `inequality`, replaces topcoded wages by survey year: through
1993 from a Pareto tail (D-108), 1994–2010 with the person's value from the Census swap archive,
from 2011 nothing, since the file is already swapped. For now it runs the Katz-Murphy model, so
that a difference from `cps` comes from the top values; the user rebuilds it for the new model
later. Swap values before 1994 rest on data Census itself censored (Hoffmann, Lee and Lemieux see a
jump at 1993/94). A topcoded row without a swap value takes the same year's Pareto tail; the
number is reported by year, and a share above a set limit stops the run. No paper read gives a rule
for such a row. `cps` keeps 1.5. Rejected: the delivered value as the fallback, which is the
threshold in 1994–95 and wrong in 2000; `swapvalues.csv`, which lacks the lowest values.

## D-108. The Pareto tail of `inequality`

2026-12-27 (EP-90). One alpha per year and group, by weighted maximum likelihood with topcoded rows
as censored, on positive wages from the 90th percentile up, allocated rows included. A topcoded row
gets a random draw with a fixed seed: the tail mean overstates mean logs (the college gap by up to
0.0035 in 1993), while the draw's noise is at most 0.0009. The value (draw, mean, mean log) and the
percentile are settings. At the 90th percentile mean/threshold is close to the Census cell means
(1981 1.36 against 1.33, 1988 1.50 against 1.48); the 80th gives more. Self-employed longest-job
earnings have their own alpha, as in Heathcote et al. (2023). `OINCWAGE` takes the alpha of
wage earners' longest job, because few of its values are near the threshold: a departure from
Heathcote et al., who fit each component, for 13 rows in 1988–93.

## D-109. Thresholds and the hit rule of `inequality`

2026-12-27 (EP-90). Thresholds are the official ones of the IPUMS "Income Top Codes" table, also
where no row reaches them: `INCWAGE` 1962–67 is 99,999 although the data stop at 99,900, and
`OINCWAGE` is 99,999 in all of 1988–95 (aa_clean's 95,000 and 90,000 are file maxima).
**Exception: `INCWAGE` 1968–75 is 50,000.** IPUMS prints 99,999 there as inferred, but the data have
34–154 rows a year at exactly 50,000 and none above, as in 1976, where 50,000 is official. A hit is
value >= threshold, but strictly above it in 1996–2010, where Census replaced only higher values;
the count then equals the swap archive for `INCLONGJ` in 1997–2003 and 2006–10. From 2011 the flag
also marks true reports equal to the threshold (2012: 117 of 931); wages are not affected.

## D-110. Hourly cap and low-wage limit of `inequality` are settings

2026-12-27 (EP-90). The hourly cap is off by default. Threshold × 1.5 / 1400 is 2.14 thresholds at
2,000 hours, and mean swap values are 2.0–2.2, so it would cut genuine wages. The other value applies
that cap through 2009. Accepted: until the 260-hour limit comes with the new model, the hourly
table keeps outliers from tiny hours; the Katz-Murphy runs use weekly wages. The low-wage limit is
$67 a week and $1.675 an hour in 1982 dollars, as in `cps`; the other value is $40 and $1.

## D-111. No credentials in git, not even encrypted

2026-12-27 (EP-90). `secrets.enc.env` leaves the repository and stays a local, gitignored file;
`.env.example` names the variables. Why: the repository is public and has one author, the keys
belong to one account, so others need their own, and published ciphertext rests on one private key
for good. Rejected: keeping it, which pays off in a private repository shared by several people or
machines; rewriting the history, since the old versions are encrypted and new keys make them
useless.

## D-112. Occupations are harmonized to `occ1990dd`

2026-12-27 (occupation mapping draft; answers Q-5). `OCC` (current job) and `OCCLY` (longest job last
year) both go to `occ1990dd` (Dorn 2009; Autor and Dorn 2013). Survey years 1968–2019 use Dorn's
crosswalks from the codes as delivered; 2020–2025 use our own table, 2018 Census code → `OCC10LY` →
`occ1990dd`, because no published one is available to us. Every 2018 code in our data has exactly one
`OCC10LY`. Detailed occupations start in 1968 and are reliable from 1983; a column names the source
classification. Before 1968 the survey has 37 (`OCC`) and 25 (`OCCLY`) coarse codes: they map to the
categories of D-113 only, and detail is not imputed. `OCC90LY` → `occ1990dd` is the robustness route.
Rejected: `OCC90LY` or `OCC10LY` as the main classification, since more of their codes appear and
vanish with the classification (codes present in every scheme since 1983 hold 96.0% and 92.1% of
employment, against 99.1%), and the task data are keyed to `occ1990dd`.

## D-113. Four task groups and agriculture

2026-12-27 (occupation mapping draft). The model uses five categories, 1962–2025 for `OCC` and
1963–2025 for `OCCLY`: non-routine cognitive, routine cognitive, routine manual, non-routine manual
and agriculture. They are an extra column beside the detailed code. The groups come from the table of
Acemoglu and Autor (2011), `occ1990dd-recode.csv`; protective services are non-routine manual, as
there (Cortes and Gallipoli put them in non-routine cognitive). Agriculture, which Acemoglu and Autor
drop, is a category of its own, because a general-equilibrium model needs all employment. Teaching
assistants stay routine cognitive after 2019, as under the 2010 codes. Rejected: the group of the
highest task index, which agrees with the table for only 41–54% of employment. Accepted: breaks of
up to 2.7 points in the shares at classification changes; if the one of 1983 disturbs calibration,
it is corrected with the double-coded sample of Census Technical Paper 59.

## D-114. Routineness from DOT, occupational distance from O*NET

2026-12-27 (occupation mapping draft). Two separate measures are built on `occ1990dd`. Routineness is
RTI = ln R − ln M − ln A (Autor and Dorn 2013) from DOT 1977, checked on O*NET. Distance is
(1 − AngSep) / 2, AngSep being the cosine between the standardized task vectors of two occupations
(Gathmann and Schönberg 2010; Cortes and Gallipoli 2018), from detailed O*NET features, checked on the
five DOT indices: with only five, drivers and janitors come out almost identical (0.04). O*NET is
one fixed version, computed for all years and interpreted from 2003, when its regular data
collection starts. DOT and O*NET are never spliced into one series: their routine indices correlate
at 0.16–0.27, so a splice would look like technological change.

## D-115. The task measures are a phase of their own

2026-12-27 (EP-91). EP-91 builds the occupation codes, the five categories and the reports on them;
routineness and distance (D-114) move to a later phase. Nothing in silver depends on the measures,
and they still need decisions on the O*NET version, zeros in RTI and missing scores.

## D-116. Occupation columns in silver

2026-12-27 (EP-91; answers Q-20). `occ1990dd` and `occ1990dd_ly` (Int16), `occ_group` and
`occ_group_ly` (Int8), `occ_ambiguous` and `occ_ambiguous_ly` (Boolean), for `OCC` and `OCCLY`; one
`occ_class` (String) names the source classification, which the two share within an interview. The
groups are numbers, like `educ_group` and `race3`: 1 non-routine cognitive, 2 routine cognitive,
3 routine manual, 4 non-routine manual, 5 agriculture. `occ_quadrant` is dropped from the core
contract. Military codes (905; 9840 from 2003) are null with the missing flag, and the rows stay:
dropping them would change the sample of every wage result (D-20), and a sixth category would
contradict D-113.

## D-117. Codes missing from Dorn's files go through `OCC90LY`

2026-12-27 (EP-91; adds to D-112). 2003–10 use `occ2000_occ1990dd`, code × 10. Its gaps (34 codes,
0.13% of civilian employment) and those of `occ2010_occ1990dd` in 2011–19 (44 codes, 0.05%) are filled
from the same person's `OCC90LY`, IPUMS's recode of `OCCLY` to 1990 codes, through
`occ1990_occ1990dd`. Each gap code has exactly one `OCC90LY`, so a filled row is a constant of the
table and holds for `OCC` too. The filled codes are listed beside the table. Rejected: leaving them
null; `occ2005_occ1990dd`, which never contradicts `occ2000` but closes only a sixth of the gap.

## D-118. The ambiguity flag has selectable criteria

2026-12-27 (EP-91). The code table holds one Boolean column per criterion and the YAML names the one
that fills `occ_ambiguous`: `routes` (the default: the main route and the `OCC90LY` route give
different `occ1990dd`), `census2018` (a 2018 code whose 2010 origins have different `occ1990dd`),
`tp59` (a 1970 code that splits in Census Technical Paper 59) or `any` of them. The threshold of
`tp59` is set after its table is extracted. The flag is evidence, not proof: false means that no
disagreement was found, and in 1992–2002 `OCC90LY` is almost the source code itself. By `routes` the
flagged share of employment is 11.5% in 1968–70, 3.0% in 1971–82, 2.0% in 1983–2002 and 5–6% later,
and `any` widens it only where a source exists. So its level is not compared across classifications,
and it serves robustness checks, not the default sample.

## D-119. Group tables: one exception, and the coarse codes

2026-12-27 (EP-91; adds to D-113). `occ1990dd-recode.csv` covers all 330 codes, agriculture included:
managers, professionals and technicians → 1; sales, office → 2; production, operators and laborers →
3; protective, food and cleaning, personal services → 4; agriculture → 5. One exception: 472, animal
caretakers except on farms, is a service, so 4 and not 5. The coarse codes follow the same groups:

| Group | `OCC` 1962–67 | `OCCLY` 1963–67 |
|---|---|---|
| 1 | 1–6, 8–10 | 1–6, 8–10 |
| 2 | 11–14 | 11–14 |
| 3 | 15–28, 35–37 | 15–20, 25 |
| 4 | 29–32 | 21–23 |
| 5 | 7, 33, 34 | 7, 24 |

99 is NIU and null.

## D-120. Mobility is reported for all employed

2026-12-27 (EP-91). The mobility report covers all employed people in silver (17+), weighted. Pairs
between two surveys share `CPSIDP` and sex, with age up by 0–2 years, and take the weight of the first
survey. `CPSIDP` links adjacent March surveys only from 1978–79, and not 1985–86 or 1995–96, so the
changes of 1968 and 1971 are seen only within an interview. Rejected: ages 25–64, the sample of the
first measurements, whose levels are therefore not comparable with the report.

## D-121. Occupation tables built from published files stay out of git

2026-12-27 (EP-91). The repository is public, and the files of Dorn and of Acemoglu and Autor state no
licence. `cps_occ1990dd.csv` and `occ1990dd_group.csv` are therefore built by a job from
`data/raw/occupations/` into `config/cleaning/crosswalks/`, where git ignores them; the README there
names the sources, their sha256 and the command. The extracted table of Technical Paper 59 and its
corrections stay local too, in `data/reference/occupations/`. The coarse tables of D-119 are ours and
are committed. The content still enters `context_hash`. Cost: a fresh clone cannot build silver before
the files are downloaded and the job is run, and tests on the real tables are skipped there.

## D-122. Dorn's target 874 is read as 873

2026-12-27 (EP-91). `occ1990_occ1990dd` sends 873 to 874, which is not an `occ1990dd` code, and 874 to
873, "Production helpers". The 1980 file sends both to 873, so 874 is taken for a slip and becomes
873. Rejected: null, which would lose the occupation in 1992–2002.

## D-123. A 1970 code is split from a share of 20%

2026-12-27 (EP-91; completes D-118). By `tp59` a 1970 code is ambiguous if at least 20% of its workers
in Technical Paper 59 would get another `occ1990dd` through their 1980 code than through our table:
81 of 424 codes, 22% of employment in 1971–82. The threshold is a judgement, not a standard of the
literature; it is a setting in YAML, and the share itself stays in the table. On average 14.2% of
workers move to another `occ1990dd` and 3.9% to another of the five categories, much of the latter from
managers not elsewhere classified. Rejected: 50% (7% of employment), which misses those managers with
their 45%; 10% (34%), which flags codes that hardly split.

## D-124. The task distance uses the O*NET scores of the Acemoglu–Autor archive

2026-12-27 (EP-92; answers Q-19, Q-21 and Q-22 for the distance; adds to D-114). The vector of an
occupation is the importance (IM) of 93 O*NET features, 52 Abilities and 41 Work Activities, in the
version of the Acemoglu–Autor archive. Its scores are mostly from 2003–09, the start of the period D-114
interprets, and it covers the occupations that later classifications merged. O*NET 31.1 is the check:
over the same features the distances of the two versions correlate at 0.86, the two editions of DOT at
0.93, but O*NET and DOT only at 0.47–0.49. So the source matters far more than the version.

SOC goes to 2000 Census codes with the archive's weights, and from there to `occ1990dd` with Dorn's
`occ2000_occ1990dd`, not the archive's own mapping; its employment weights are kept. The two differ in 7 of 471 codes (2.4% of the weight):
the archive sends air traffic controllers (227), three groups of supervisors (303, 503, 803) and three
more to 22, "managers n.e.c.". With Dorn's table 328 of 330 codes have all features. 349 (other telecom
operators) and 415 (supervisors of guards) stay null: their only SOC is a residual one that O*NET does
not score. They hold under 0.1% of employment. Rejected: filling them from similar occupations, since the
neighbours would have to be chosen without task data and the distance to them would be near zero by
construction.

Features are standardized without weights over the codes with complete vectors, so no base year is
chosen; the cost is that finely split groups of occupations count more. A 5×5 matrix of the categories
is left out until the model asks: its employment weights depend on the model.

## D-125. The floor of RTI comes from CPS 1980

2026-12-27 (EP-92; answers Q-21 for RTI; adds to D-114). Dorn's manual score is zero for 19 codes and the
abstract one for one code, and RTI takes logarithms. Autor and Dorn (2013, footnote 27) give the 5% of
workers with the lowest manual score the score of the 5th percentile, and the same for abstract; they do
not mention routine, which has no zeros. We apply this rule to the employed of CPS 1980 (`OCC`, `ASECWT`),
since we do not have their 1980 Census: the floors are about 0.592 for abstract and 0.015 for manual. The
percentile must be weighted: over codes it is zero for manual. Known weakness: ln 0.015 = −4.2, so the
floored codes get a very high RTI from the manual term alone, and a flag marks them. The floor moves to
the Census when it enters the project (`BACKLOG.md`). RTI is stored unstandardized; its user standardizes
it on their own sample.

RTI is checked on O*NET with z(routine) − z(non-routine cognitive) − z(non-routine manual physical) from the
composites of Acemoglu and Autor, which are z-scores and take no logarithm, and index by index. The
check is a report without a threshold.

## D-126. Entry requirements and knowledge distance, beside the task distance

2026-12-27 (EP-92; widens D-114). How hard it is to enter an occupation is measured separately from the task
distance, because the latter is symmetric and entry is not: a physician can become a manager or a
programmer, the reverse is unlikely. Cortes and Gallipoli (2018) attribute at most 15% of the cost of
moving to task distance for most pairs of occupations, and the rest mainly to entry costs of the
destination (read in the abstract). Three measures come from O*NET 31.1, because the archive has none of them:

- required education, the mean of the O*NET categories 1–12 weighted by their frequency: the main measure
  of entry. It separates physicians (10.9), chief executives (7.2) and programmers (5.9);
- Job Zone, preparation including experience and training on the job. It has four levels, and
  physicians and chief executives are both 5, so it is not enough alone;
- the distance between vectors of the 33 Knowledge features, by the formula of D-114: physician–nurse 0.08,
  physician–programmer 0.64 (measured on single SOC codes, as the education figures above; on `occ1990dd`,
  where 84 is all physicians: education 11.3, distances 0.02 and 0.67). Codes filled by D-127 enter the mean and the spread of the
  standardization, so that all distances follow one rule; successors then count twice.

They are kept as separate columns and tables, not mixed into one number. Only levels are stored; the
directed cost, for example only moves upwards, is defined by the model, where they will serve the effect
of technological progress on mobility given the conditions of entry. The O*NET categories are ordinal,
so their mean is an approximation. Rejected: O*NET Related Occupations (20 ranks per occupation, partly
chosen by experts); observed flows, which belong to the mobility work because of coding errors in CPS.

## D-127. Occupations merged in 2018 take the scores of their successor

2026-12-27 (EP-92; for the O*NET 31.1 measures of D-126 and the check of D-124 only). 31.1 reaches `occ1990dd`
through the 2018 Census codes, where 24 of the 330 codes no longer exist and one more (336) has no scores.
They hold 1.9% of employment in 1968–82 and 0.07% in 2020–25. Such a code takes the scores of the 2018 occupation
its workers went to: its most frequent `OCC10LY` in 1968–2019, if that holds at least 50% of its workers,
then the 2010 → 2018 table of EP-91. If the 2010 code was split, it takes the mean of the parts, weighted by
employment in 2020–25. A flag marks every filled code. This fills 24 of 25; 349 stays null, because its
successor has no scores either.
Required education is also missing for farmers (473) and farm managers (475): 31.1 has no education data for
their SOC 11-9013, so 23 of 26 codes are filled in that measure.

This is imputation: a filled occupation is indistinguishable from its successor in these measures.
It is a fair approximation: in the archive, where both have scores of their own, the median task distance
between a merged code and the `occ1990dd` code that absorbed it is 0.18, against 0.51 for a random pair
(measured on 18 codes, with a slightly different rule). The 50% threshold is a judgement. The archive needs no such rule, since it scores
these occupations directly.

## D-128. Task tables live in `silver/occupations/`

2026-12-27 (EP-92). The measures are Parquet tables keyed to `occ1990dd` in `data/silver/occupations/`, built by
their own job. Cleaning does not read them, so `config/cleaning/crosswalks/` is the wrong place; `data/` is
outside git, as D-121 requires, and dbt can read them like `silver/bea/`. Distances hold all ordered pairs,
330 × 330, with nulls: a join needs no rule for the order of the codes and loses none silently.

They are an exception to the layer rules: they combine DOT, O*NET and CPS employment, and are built from
`silver/cps/`, while silver otherwise holds one source and reads only bronze. The user keeps them in silver as
reference tables of occupations, not records of a survey.

## D-129. The data methodology is a set of documents in `docs/methodology/`

2026-12-27 (EP-93). The reader is an economist who knows the CPS and the Katz-Murphy method but not the
code. The documents are in English, in Markdown, one per large block. What they cover in the old files of
`docs/` moves there, and a file moved whole is deleted, so that a rule is described once.

The phase starts before `asec_census` and the CPS ORG, not after them as decided on 2026-12-25: the documents
describe what the code does now, and each of those phases adds its own section.

## D-130. Methodological rules live in `docs/methodology/`, not in `ARCHITECTURE.md`

2026-12-27 (EP-93). `ARCHITECTURE.md` restated most CPS rules and had drifted from the code (the 1.5 multiplier of
`cps`). It keeps how the system works: steps, hashes, donors, run commands, the column contract. A new
methodological rule goes to `docs/methodology/`, an engineering rule to `ARCHITECTURE.md`; both keep their
`D-n` here. Rejected: both places, with only the errors corrected.

## D-131. The BEA method is recorded as it stands

2026-12-27 (EP-93). The BEA panel was built before this file and had no entry except D-24. This one covers the
method as the code has it: the asset list with its depreciation rates (Fraumeni 1997) and IT bucket (computers,
communication equipment and structures, software, R&D), nonresidential assets only, the window 1975–2024, the
centred 3-year average of price changes with a floor of −40%, net operating surplus from NIPA T11600 and
output from T10305/T10306. The formulas are in `docs/methodology/bea-capital.md`. Where no reason was recorded,
that document says so; the user may add it. The model specification revisits the capital concepts (D-24).

A small CPS or occupation rule without an entry is cited by its place in the code. Rejected: an entry for each
rule; code references only.

## D-132. `cps` has no topcode thresholds from survey year 2010

2026-12-27 (EP-93). Wages from 2010 pass as delivered, with a warning. The flags for a hit and for weekly and
hourly wages are null, which means not checked, and there is no cap on the hourly wage. This records what the
code does since EP-83. Why: `cps` is a replication through 2009, and better top values belong to `inequality`
(D-107). Amends D-59, which rejected a gap after 2009, and D-64, which expected thresholds with the multiplier
1.0 there; the rule of D-64 for that multiplier stays. Amends D-62, whose cap ends in 2009. Rejected: thresholds with 1.0, which would leave the
annual wage alone but switch on the hourly cap.

## D-133. PSID comes before the GE model, the NBER and ORG files after it

2026-12-27. The next data source is the PSID: demographics, labour supply, earnings and occupational mobility, in
small phases, each one PR of a usual size that is easy to review (a guide of 400–500 lines of code). Top values and
a lower wage limit follow the principle of the CPS where the PSID data need it; their values and methods come from
the PSID literature and conventions, not from the CPS. The GE model specification follows them. The drafts
`asec_census` and CPS ORG move to the end of the plan: the user does not work on them for now and prepares other
data for the model first. Amends D-91: the specification is no longer the last phase and does not wait for these
two drafts; it still waits for every phase ahead of it. The details of each PSID phase are decided at its start.

## D-134. PSID: agents write code and never see the data

2026-12-28. The PSID conditions of use restrict AI tools in conjunction with PSID data, so agents work on the PSID
phases without the data. The user reads the restriction as a ban on AI reading or processing the data, not on
writing code without access to it. The full text was not read by an agent; the user checks the current version.

Agents may use: variable names, column positions and types; codes and their labels without frequencies; published
papers; synthetic data; and from a run of the user, only the name of a check, the wave, the variable and pass or
fail. Agents may not use: PSID files or anything derived from them (bronze, silver, gold, warehouse, reports,
logs), aggregates from the user's runs, also when debugging, and messages that hold values. They do not run PSID
jobs on the real data.

The user keeps the data where an agent session cannot reach them, runs the jobs, reads the reports and checks the
data. Numbers from the PSID do not enter git. Checks in the code print no values. The user reviews all PSID code
before it is merged. Rejected: aggregate reports for debugging, because small cells, extremes and rare codes can
point to single persons.

## D-135. Agents may read the official PSID codebooks, frequencies included

2026-12-28. Official PSID documentation that opens without a login may be read whole, with its frequencies: it is
published, like the papers of D-134. The user checked that the variable descriptions and their frequencies open
after a logout. The frequencies are not copied into code, tests or documents, and the synthetic files do not
reproduce them. Numbers from the user's runs stay closed, also when they equal the codebook: the user compares
them. The setup files and codebooks are kept in `docs/psid/`, outside git. Amends D-134, which allowed code labels
only without frequencies. Rejected: cutting the frequencies out of the PDF files, which is fragile and protects
nothing that is not already public.

## D-136. PSID bronze: sources, place and variables

2026-12-28 (EP-94). Bronze takes the 43 family files of 1968–2023 and the individual file `IND2023ER`. The column
layout, the labels and the expected row count come from the Stata setup file inside each archive, so that layout
and data are of one release. The Retrospective Occupation–Industry files are not used: the family files of
1968–1980 already hold their three-digit codes for heads and wives, added in 2013.

The archives and all PSID output are under `PSID_ROOT` (`raw/`, `bronze/`), an absolute path outside the
repository without a default. `DATA_ROOT` never stands in for it. The job stops before it creates anything when
the setting or `raw/` is missing: an unmounted container leaves an ordinary folder, and the output would land on
an unencrypted disk.

Bronze keeps only the variables listed in `config/parsing/psid/variables.yaml`: at first the interview and person
numbers, sequence numbers, relation to the head and all individual weights. This is an exception to the rule that
bronze drops no columns; rows, names and codes are unchanged. A later phase adds its variables and the user runs
the job again. Rejected: all columns (up to 5,632 in a file); the variables of all later phases now, which would
settle their measures before those phases.

## D-137. PSID bronze: types and decimals

2026-12-28 (EP-94). A variable marked `str` in the setup file stays a string, without outer spaces. The others are
`Int64`; the field width is in the manifest, so a leading zero can be restored. Blank is null, and codes such as 0,
9 and 999 stay. A record of another length than the layout fails the file.

The setup files do not mention decimals. The codebook formats and the field widths show that the point is written
in the text, so the numbers are stored as they are, without scaling. The YAML list marks the decimal variables
(`Float64`), and the check `decimal_point` fails when a marked variable has no point in any value. Without the
check, a point that is only implied would be a silent factor of 10 or 100.

## D-138. The PSID job may print the class and the place of an unexpected error

2026-12-28 (EP-94). An unexpected error is reported as the file, the class of the exception and the module and line
of our code, without its message and without a traceback, which can quote values. Amends D-134, which allowed only
the check, the wave, the variable and pass or fail. The place in the code holds no data and makes errors easier to
fix without access to them.

## D-139. PSID panel: every sample stays, with a column that names it

2026-12-29 (EP-95). The rows of all PSID samples stay in silver, and `sample` is built from the 1968 interview
number: `src`, `seo`, `immigrant_1997`, `immigrant_2017`, `latino`. The sample for analysis is SRC and SEO up to 1996,
and SRC, SEO and the immigrants from 1997, because the published weights are made for these. Unweighted work must leave
out `latino` itself. Rejected: dropping the Latino rows, which can remove one member of a mixed family; SRC only, and
SRC with SEO, which have no weight of their own from 1997; SRC, SEO and Latino, possible only in 1990–1995.

## D-140. PSID panel: two weights and no `weight` yet

2026-12-29 (EP-95). Silver carries `weight_long` (the longitudinal weight, 1968–2023) and `weight_cross` (the
cross-section weight, from 1997, null before), as delivered. They differ in scale and coverage: a person who joined a
family by marriage has 0 in the first, and the 2017 immigrants have 0 there in 2017. The choice of one weight for a
table belongs to the gold phase. An exception to the `weight` of the core contract. Rejected: the longitudinal weight
alone, which never counts spouses who married in; a joined series, with a break in scale and coverage in 1997.

## D-141. PSID panel: a row for everyone the wave lists, with a status

2026-12-29 (EP-95). A person has a row in a wave when the sequence number is above 0. `fu_status` says whether the
person was in the family unit, in an institution, had moved out or had died. The wave 1968 has no sequence number: a
person has a row when the relation to the head (`ER30003`) is above 0, and the person number gives the status. The
1968 family file is joined by `V3`, which its codebook calls the link with later interviews. Family data and weighted
statistics are used only for persons in the family unit. Rejected: only persons in the family unit, which loses the
reason why a person leaves; every person with an interview number, which includes people who joined later.

## D-142. PSID panel: reference person and spouse

2026-12-29 (EP-95). The reference person has relation code 1 to 1982 and 10 from 1983. The spouse or partner has code
2, and from 1969 to 1982 also 9 (husband of the head); from 1983 the codes 20, 22, 88 and 90, and from 2017 also 92.
In 1968 code 9 means "not available" and code 8 a spouse who had left, so neither is a spouse. `role` is given only to
persons in the family unit: for the others the code can refer to the head of the previous wave. Two reference persons
in one family are an error; two spouses are allowed and counted. The family files may have no spouse data for the codes
9, 88, 90 and 92; later phases check this. Rejected: only 2, 20 and 22.

## D-143. PSID silver has a pipeline and a key of its own

2026-12-29 (EP-95). A small pipeline builds PSID silver from `config/cleaning/psid/panel.yaml`, with its own schema and
the key `survey_year`, `person_id`. No CPS file changes, so `cps` and `inequality` cannot move. Silver and its reports
are under `PSID_ROOT` (`silver/psid/`, `reports/psid/`), never under `DATA_ROOT`. The file is not called
`pipeline.yaml`: `clean_cps_silver` accepts any folder with one and would write to `DATA_ROOT`. Amends D-93: the key
`SERIAL`, `PERNUM` is that of the CPS. Extends D-136. Rejected: one general pipeline, which touches the CPS path and
its logs with row counts and shares little code.

## D-144. One deny rule for every PSID job

2026-12-29 (EP-95). The project settings deny every command `uv run python -m src.jobs.*psid*` to agents, so the jobs of
later phases are covered when their names contain `psid`. The rule matches one way of writing the command: the closed
container stays the real barrier. Extends D-134.

## D-145. PSID silver requires only its key and weights

2026-12-29 (EP-95). The schema requires `survey_year`, `person_id`, `weight_long` and `weight_cross`, as D-93 does for
the CPS. Every other known column is checked if present, and unknown columns pass. In `panel.yaml`, `person` requires
only `ER30001` and `ER30002`; a research can leave out `stratum`, `cluster` or `ER32006`, or add a variable of the
individual file, without a change of code. The names of the panel's own columns are reserved. Amends D-143. Rejected: a
closed list of 16 columns in a fixed order, which makes every research carry data it does not use.

## D-146. PSID values are repaired between waves in silver

2026-12-30 (EP-95). Before silver is written, the cleaned waves are joined into one table, sorted by person and wave, and
missing or contradictory values are repaired there; the result is written by wave as before. Each variable has its own rule
in the config, and a variable without a rule is not repaired. A repair uses only the person's own records in other waves,
never a mean of a sample. It adds no rows (D-141). The value as reported stays beside the repaired one (D-20), and a
`_prov_` column says whether the value was reported, filled or corrected (D-27). Hours, earnings, employment and
occupation are never filled from other waves: that would add false stability and lower mobility. A family is not followed
by `family_id`, which is new in every wave, but through its persons. The rules and tolerances are decided in the phase that
adds the variable. This fits the layers: one source, the same grain, and harmonization over time belongs to silver (D-21).
D-102 leaves to gold what depends on a sample; its remark that cleaning sees one year at a time is about the CPS. Rejected:
repair in gold, which every table would repeat; a general forward and backward fill, which moves the dates of marriages
and divorces.

## D-147. `relation_code` of the PSID is a source code with a lowercase name

2026-12-30 (EP-95, review). `relation_code` holds the relation to the reference person as delivered, and its codes change
between waves: the reference person is 1 to 1982 and 10 from 1983. It keeps its lowercase name, an exception to D-28,
because the source name differs in every wave. Analysis uses `role`, which has one meaning in all waves (D-142). Rejected:
`RELATION_CODE`, which is not a source name either and needs a rebuild of silver.

## D-148. PSID age is the survey year minus one birth year

2026-12-30 (EP-96). `age` grows by exactly one a calendar year. The birth year is the most frequent of the person's own
reports (asked from 1983; a tie goes to the latest report); without a report it is the median of `survey_year` minus the
reported age. The reported age stays beside it: two correct answers can differ from this age by a year, because the month
of the interview moves, so only a difference of two years or more is marked as an error of the report. PSID-SHELF also
computes age from the birth year. Rejected: correcting the reported ages only above a tolerance, which leaves an age that
stands still or jumps by two.

## D-149. PSID education: years, four groups, and the code 0

2026-12-30 (EP-96). `educ_years` comes from the individual file, which has exact years for heads and wives in 1968, 1972,
1975 and every wave from 1976; 17 stays, although in 1976–1982 it was recoded to 16 for them. `educ_group` has four
groups: below 12, 12, 13–15, 16 and more. The one-digit categories of the family files (heads 1969–1971, 1973, 1974; wives
1973, 1974) only check the result and never enter silver as education. The code 0 has several meanings (no schooling, not
applicable, still in school in 1968), so it is missing at first, and becomes 0 years only for a person who gave it as a
reference person or spouse after 1968 and has no other answer in any wave. No schooling did exist: 2.3 percent of persons
of 25 and over in the 1960 census. The remaining zeros are reported by birth year and sample. Rejected: midpoints of the
categories, which make false jumps; five groups as in the CPS, because 17 means some postgraduate work and is absent in
1976–1982; 0 always missing, which loses the least educated.

## D-150. PSID education is repaired in steps

2026-12-30 (EP-96). (1) Special codes and 0 become missing. (2) From three answers, the series becomes the non-decreasing
one nearest to the answers in absolute distance: this removes an odd value in the middle and keeps growth. (3) From four
answers and at age 25 or over, a single odd first or last answer takes its neighbour's value. (4) Heads and
wives were asked when they were new and in a few waves (all in 1975, 1985 and 2009, all wives in 1972, wives with a
questionnaire of their own in 1976, everyone aged 5-49 in 1995, an update in every wave from 2013); in between their answer
was copied. A rise between two real answers is placed by the school dates of 1985, 1995 and 2009: E is the year that
belongs to the new answer (high school graduation for 12, the degree for 16, the last year in college for 13-15 and 17,
the last year in school in 1995). Copies from E on take the new answer, earlier copies take the larger of the old answer
and the new one less one year for each year before E, at any age. Without a usable date (none given, E not later than the
last real answer, still in school) and with the last real answer given before age 25, the copies grow by one year a
calendar year up to the next answer; from age 25 the rise stays in the wave that reports it. Real answers do not change. (5) Missing years between equal answers are
filled; between different answers of one group only the group is filled; at 25 or over, the nearest earlier answer is
used, or the nearest later one if there is none. (6) The group follows from the years. With one or two answers nothing is
corrected. The age 25 is the usual lower limit of attainment tables. Rejected: the median or the maximum over life, which
erase schooling in progress or keep one high error for ever.
Some jumps will stay; the notebooks of the phases show them.

## D-151. PSID race is the person's most frequent own answer

2026-12-30 (EP-96). Race is asked about the head from 1968 and the wife from 1985. `race3` (white, black, other) is the
most frequent first mention among the person's own records as reference person or spouse, for all waves; a tie goes to the
latest. The records of 1973–1984 count only if there is no other, because they are copies of 1972 and a family that split
off got the race of its main family. A person with no record of their own has null: race is not taken from the parents, the
head or the husband. PSID-SHELF uses the same majority rule. Rejected: the last answer, which one error decides; the
median, because race codes are names; filling from parents, which fails for adoption and hardly matters for reference
persons and spouses, who answer themselves.

## D-152. PSID marital status and children

2026-12-30 (EP-96). `marital_status` covers reference persons and spouses only and comes from the generated family
variable, which counts permanent cohabitation as marriage: married or cohabiting, never married, widowed, divorced,
separated. It is not repaired between waves, since filling can hide a divorce and a new marriage. `children_in_family` is
the number of persons under 18 in the family unit other than the reference person and spouse, counted from the rows of
silver. Rejected: a status for other members from the married pairs indicator, which never says who is single, widowed or
divorced; own children, which need the Childbirth and Adoption History file.

## D-153. PSID: no marital status for a first-year cohabitor

2026-12-30 (EP-96, phase review). Relation code 88, the partner in the first year, has an empty `marital_status`; every other
spouse keeps 1. The family variable counts only permanent cohabitation as marriage, so the reference person of such a couple
stays single, widowed, divorced or separated, and the partner's own status is not recorded. `role` stays `spouse`. Rejected:
1 for the partner, which contradicts the reference person of the same couple; 1 for both, which departs from the PSID variable
and cannot be done before 1983, when such partners have no code of their own.

## D-154. PSID age: rounding, impossible values, and the children count

2026-12-31 (EP-97). Three gaps of D-148. A median birth year that ends in .5 is rounded down, because before a birthday the
survey year minus the age is one too high, never too low. Where the survey year minus the birth year is outside 0–125, `age`
is null and the reported age stays beside it; the phase notebook counts such rows. Children under 18 (D-152) are counted by the
repaired age, so that every use has one age. Rejected: the reported age where the computed one is impossible, which mixes two
definitions in one column; children by the reported age, which leaves out those whose age is missing or wrong.

## D-155. PSID race: a Latino answer counts only without another

2026-12-31 (EP-97). Refines D-151. Latino or Spanish American was an answer to the race question in 1968–1984 (code 3) and
1990–2003 (code 5), not in 1985–1989 or from 2005. It is an origin, not one of the three groups, so it counts for the most
frequent race only if the person has no other independent answer; with Latino answers only, `race3` is other. Example: Latino in
1997 to 2003 and white in 2005 and 2007 gives white. The copies of 1973–1984 still come last, as in D-151. Rejected: a Latino answer
as an ordinary "other", where the group depends on the years a person was interviewed; answers from 2005 above all, which
ignores 1985–1989.

## D-156. PSID education: which records are answers, and GED holders

2026-12-31 (EP-98). Refines D-150. The nearest series and the limit of three answers use only a person's own answers, not the
copies between them. Heads and wives answer when the checkpoint of the wave says they are new, and in the waves that asked
everyone. From 2013, and for heads in 1972, their record is an answer only if it differs from the previous one. Other
members of the family were asked every wave, so each of their records is an answer. A person's first valid record always is
one; otherwise a record outside the family unit is not. In 1995 the answer of a head or wife is the grade of the
education module, because the individual file holds a copy. In 1985–1990 the individual file gives a head or wife with a GED the completed
grade, while the waves before and after give 12: with a GED status in the family file, a grade below 12, also 0, becomes 12. This
needs twelve new variables in bronze (FAM1985–FAM1990). `educ_years_reported` keeps the delivered value. Rejected: every record as an
answer, where the longest copied value wins; a GED correction for 1985 only, which leaves those who became heads or wives in
1986–1990 one group too low.

## D-157. PSID education: nearest series, one filling rule, no step for the ends

2026-12-31 (EP-98). Amends D-150. Step 2 stays; between equally near series the one with the values given more often wins, then the
one that keeps the later answers: 12, 10, 12 becomes 12, 12, 12 and 12, 10, 14 becomes 10, 10, 14. Step 3 is dropped: after step 2 a single odd first or last
answer can only be a rise, and the step would erase real degrees; the phase notebook marks such answers and says if a school
date confirms them. Steps 4 and 5 become one rule for copies and for waves without a value: equal answers fill the gap; a rise is placed
by the school date, or grows by a year a calendar year if the earlier answer was given before 25; otherwise the earlier answer holds until
the next. After the last answer a copy keeps it, and a row without a value takes it only from 25; before the first answer
rows are filled only from 25. A school date counts in the wave of its own year. Rejected: D-150 step 3 with five conditions, much
rule for few cases; empty years between answers of different groups.

## D-158. PSID education: the rows that get zero years

2026-12-31 (EP-98). Refines D-149, whose condition does not change. Such a person gets 0 years in each row where they gave 0 as
reference person or spouse, at any age, and in every other row from age 25. The zeros are marked as filled. Rejected: 0 in every row, also in childhood;
0 only where it was given, which leaves gaps.

## D-159. PSID education: the GED correction of 1985–1990 stays as a safeguard

2026-12-31 (EP-98). Adds to D-156. The codebook says that the individual file of 1985–1990 gives a head or wife with a GED the
completed grade. The user's run showed that the file already holds at least 12 for them, so today the correction changes nothing. It
stays: if another release holds the completed grade, the answer is repaired without a new decision. The phase notebook shows by wave whether it
acted. Rejected: removing it, which leaves the question open; a check that stops the wave, because the right value is already known.

## D-160. PSID checks: stop only where the data would be wrong and no rule can decide

2026-12-31 (EP-98). A failed check of one wave leaves the user without any silver, and one short line does not tell a user who does not
know the code what to do. A check therefore stops the job only if the result would be wrong and no rule covers the case.
An unknown or empty checkpoint code has such a rule: the record is an answer if it is the person's first or differs from the previous one, as
from 2013. The job writes the data and prints a warning with the wave and the variable. The checks that still stop
will also say what happened and what to do, in a phase of its own. Rejected: stopping the wave; a copy without a comparison, which loses a real answer.

## D-161. PSID jobs: every failed check says what to do, and two problems are only warnings

2026-12-31 (EP-99). Under the line of a failed check the job prints what happened and what to do, once per check and run, without
a value or a count. At the end it says whether silver was written. A problem the user cannot fix leads to an issue in the project
repository, with the output of the command and no data files. A damaged list of finished bronze files is a warning, and the requested files
are built again; a report that cannot be written is a warning, because the data are already complete. A missing wave still stops the
panel: age, race and education use all waves, so the values of the other waves would change without notice. Extends D-160.

## D-162. PSID settings errors name the key

2026-12-31 (EP-99). A mistake in a settings file is reported with the file, the key and the rule, or with the line number if the YAML is
broken. Variable names, waves and codes written in the file may be printed: they are public codebook names. Any other typed text is not.
The settings hold no PSID data, and an error class alone does not help the user. Amends D-138.

## D-163. A PSID research is a folder, as for the CPS

2026-12-31 (EP-99). `config/cleaning/<name>/pipeline.yaml` holds the choices of one PSID research, and `build_psid_panel --config <name>`
(default `psid`) writes `silver/<name>/` and `reports/<name>/` under `PSID_ROOT`. The name starts with `psid`, which is how the PSID and the CPS
jobs refuse each other's folders. Variable names and codes are in `config/parsing/psid/panel.yaml`, shared by all PSID researches, so
an extra variable appears in all of them, as in D-97. Sample and weight are chosen in the gold tables (D-101).
Why: it is one framework, and a trial must not overwrite the main panel (D-92). Amends D-143 (the name of the file and the
folders) and D-145 (each research chose its variables). Rejected: a copy of the codes in every folder; a block of choices in `panel.yaml`.

## D-164. PSID rules the user can change

2026-12-31 (EP-99). Ten rules on which researchers can differ become settings: the birth year if reports differ, the difference that marks an
age as corrected, the race if answers differ, the Latino answer, the number of answers from which falling education is smoothed (or never), the
age until which education grows, the age from which it is filled, the code 0, the partner of the first year, and the age limit of children.
The defaults are the rules in force, so silver does not change. The alternatives rejected in D-149, D-151 and D-155 are now allowed,
but not the default. The age of filling is not below the age of growth: a child would get the education of the adult. A partner of
the first year who is not a spouse counts as a child if below the age limit, because the definition stays "neither reference person
nor spouse". A setting may change values, never columns, types or codes. What follows from how PSID asks or codes stays fixed. Amends
D-142, D-148, D-149, D-151 to D-153, D-155, D-157 and D-158.

## D-165. PSID annual hours are the total of the PSID

2027-01-01 (EP-100). `annual_hours` is the total the PSID publishes for the reference person and the spouse in every wave, 1968–2023. Zero
stays zero. A total above `labor.max_annual_hours` (default 8,760, the hours of a year; the
codebooks since 1980 end at 5,840, so a limit of 5,840 changes only 1968–1979) or equal to a wild
code named in the codebook is missing. Changes in what the total covers are documented, not corrected.
Why: Heathcote, Perri and Violante (2010) and Guvenen (2009) use this total, and the validation study of Bound et al. (1989) finds little bias in it.
The family files hold it in 1994–2003 too, so the separate hours files of the PSID are not needed. An option that rebuilds hours from weeks
and weekly hours comes with the raw answers of 1968–1993 (D-167): from 1994 the PSID itself uses that formula.

## D-166. Hours assigned by the PSID are kept and marked

2027-01-01 (EP-100). `_prov_annual_hours` is `reported`, `assigned` or `unknown`; the last one covers 1993–2007, which have no accuracy code for
the total. Papers differ: Heathcote et al. keep assigned hours, Bound et al. leave them out, and both stay possible in gold.
Rejected: minor and major assignments, because the PSID draws that line only to 1992; missing values, because 1993–2007 cannot be told apart.

## D-167. PSID weeks and weekly hours from 1994

2027-01-01 (EP-100). `weeks_worked` and `usual_hours` are the values the PSID computed, which exist from 1994. `hours_scheme` marks that they cover
the main jobs to 2001 and all jobs from 2003. The raw answers of 1968–1993 are a phase of their own: more than 200 variables in several branches of the
questionnaire. The CPS bridge of weeks stays for the CPS only.

## D-168. Full-time work in the PSID

2027-01-01 (EP-100). `full_time_year` is at least `labor.full_time_hours` annual hours (default 1,820, as in the CNEF), in every wave.
`full_time` (35 hours a week) and `full_year` (40 weeks) have the definitions of the CPS and exist from 1994.

## D-169. PSID employment status in six codes

2027-01-01 (EP-100). `employment_status` describes the date of the interview, in the six codes of 1968–1975, into which the eight codes since 1976
fold. The delivered code stays beside it. From 1980 it is given to everyone in the family unit, before that to the reference person and,
in 1976 and 1979, the spouse. Rejected: eight codes, which break the series at 1976; three groups, which lose the reason for not working.

## D-170. PSID self-employment in three values

2027-01-01 (EP-100). `self_employment` is someone else only, both, or self only, for the current main job at the interview. Where "both" belongs is
decided in gold and in the earnings phase. Rejected: a yes/no column, which decides it for every table.

## D-171. Limits on PSID hours belong to gold

2027-01-01 (EP-100). Silver drops no one for too few or too many hours. The published limits are sample rules of wage analyses, and they differ: 260
hours or more (Heathcote et al.), 520–5,110 (Guvenen), 520–5,200 (Kaplan 2012). Earnings without hours and hours without earnings are settled in the
earnings phase, which has both. The years between the waves after 1997 are not filled; none of the papers read does it.

## D-172. The PSID total is checked against its parts

2027-01-01 (EP-100). From 1994 the codebooks give the formula of the total: weeks × weekly hours + overtime, and extra jobs to 2001. The job
recomputes it and warns if fewer than 95 percent of the persons agree within the rounding of the parts. It is a check that the right variables
were named, not a correction: the PSID total stays. Totals at the ceiling of 5,840 are left out, because the PSID cut them.
Rejected: a check that stops the job, because the PSID may have edited single totals.

## D-173. PSID hours for reference persons and spouses; other members later

2027-01-01 (EP-100). Annual hours, weeks, weekly hours and self-employment are given to the reference person and the spouse only, as in D-165.
The individual file also has annual hours of the other family members, but by its labels only in the waves 1968–1993. In the two waves read so far,
1968 and 1973, zero also stands for "does not apply", the questions are shorter and missing answers were not assigned.
The next phase, on weeks and weekly hours, reads the literature and the codebooks to find what can be used. For whom hours are counted
then becomes an option of the dataset in `pipeline.yaml`, with reference persons and spouses as the default.

## D-174. The share of `hours_identity` is an option

2027-01-01 (EP-100). The share of persons whose hours must agree with the PSID total is the option `labor.hours_match_share`, 0.95 by default,
from 0, which switches the warning off, to 1. No source gives this number, so the researcher sets it. It changes no data. The tolerance stays
in the code, because it follows from the rounding of the parts: weeks to a tenth, in 2019 to a whole week, and weekly hours to a whole hour.
Wild codes of overtime and extra jobs named in the codebooks are left out of the check. Amends D-172, which fixed the share at 95 percent.

## D-175. A spouse the interview did not ask about has no hours, 1994–1996

2027-01-02 (EP-100). In 1994–1996 the codebooks count different numbers of families with a wife by the interviewer's checkpoint G49 (ER3475,
ER6476, ER8593) and by the couple status made after the interview; the two agree in the waves from 1997. If a family has a spouse with a record
of their own but G49 is 5, no wife in the family unit, a zero in annual hours or weeks may mean "not asked", so it is missing with its flag.
Values above zero stay. The opposite case, hours of a spouse in a family without one, also occurs in 1999: the files do not show whose hours
these are, so nobody gets them, not even a partner of the first year (code 88), whose hours would then exist in these waves only. Rejected:
keeping the zeros, which look like a year out of work. Amends D-165 and D-167.
