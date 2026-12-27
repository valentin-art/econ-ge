# Harmonization / cleaning plan: functions from harmonization.md + legacy Stata

Status: **superseded in shape, not in substance.** This document planned a
pandas package of *domain* modules (`demographics.py`, `labor_status.py`,
`wages.py`, ...). That package was not built: cleaning is the Polars
`src/cleaning/` layer (D-2, D-5), and `src/harmonization/` holds only
`cps_tables.py` (year- and code-keyed constants transcribed from `aa_clean/`;
tests in `tests/unit/harmonization/test_cps_tables.py`). The pandas
`cps_filters.py` and `cps_transformers.py` were deleted (D-17). Read the
sections below as the **methodological requirements** (which variables need
what treatment, and why), with the per-item status and the target `Step`.

## Context

`notebooks/harmonization.md` (a personal working file, not in the repo, D-15) records a Q&A that classifies every ASEC/CPS
variable AKK (Autor-Katz-Kearney) touches into three blocks relative to
IPUMS's own harmonization: (1) AKK applies safely as-is, (2) AKK composes
with IPUMS in ways that require a *switchable* stage (risk of
double-treatment), (3) AKK doesn't apply at all and needs a modern
replacement. The legacy Stata scripts in `cps_clean/` (not in the repo, gitignored; `cps_clean.do`,
`cps_clean_upd1.do`, `cps_clean_for_wages.do`,
`cps_clean_for_wages_upd.do`) are the actual historical implementation of
these ideas. `cps_clean/` is obsolete (D-43): `aa_clean/` is the only porting source. Code today: the steps were
ported from `aa_clean/` instead (Q-9 in QUESTIONS.md).

The goal is a first draft of the Block 1 + Block 2 (+ two Block 3 pieces)
cleaning steps as `Step`s of the `src/cleaning/` pipeline (see "Design"). Any place needing information not
present in the repo (dictionaries, crosswalk tables) is called out rather
than guessed at (see "Explicit gaps" below), and dataset *content* is read
only through the saved JSON variable dictionaries in
`data/reference/ipums/cps/`, never by opening the raw `.dat.gz`/`.xml`.

User decisions already made (via clarifying questions):
- The worker class of the wage samples is a gold setting (D-68,
  `cps_worker_class`): private and government wage workers by default, `private`
  drops government workers. The self-employed are never in the wage samples.
- Block 3 covers only the two pieces that need **no external crosswalk
  data** — weights documentation and quality-flag passthrough.
  `occupation.py` (OCC→task-quadrant mapping) is **deferred entirely**;
  it is not scaffolded until the crosswalk gap below is resolved.

Code today: silver drops no worker class; it writes the flags `wage_worker`,
`self_employed` and `government_worker` (D-39), and gold builds the samples (D-68).

## Explicit gaps — external information needed (flag, don't guess)

1. **INCWAGE topcode/swap methodology per year** (blocks the switchable
   topcode stage, harmonization.md Block 2 / lines 23-24). The saved
   dictionary `data/reference/ipums/cps/cps_00032.json` has **zero value
   labels** for `INCWAGE` (it's continuous), so there is no per-year
   "raw vs. IPUMS-swapped" signal anywhere in what's on disk. This has to
   come from IPUMS's published income-topcode documentation
   (cps.ipums.org "Income Top Codes" tables), which isn't in this repo.
   Settled by D-59, D-63, D-64: the multiplier applies only in years where
   the file holds the topcode itself, set per band in
   `config/cleaning/cps/topcode/wage*.yaml`; until the user supplies that
   table every year through 2009 keeps 1.5.
2. **QINCWAGE availability is extract-dependent**: present in
   `cps_00030.json`, absent from the newer `cps_00032.json`. The
   allocation-exclusion function needs to detect this per-extract rather
   than assume the flag always exists — per harmonization.md: "flag
   present → filter; flag absent → `allocation_exclusion_unavailable`",
   not an error. `SourceProfile.available_flags` (`src/cleaning/context.py`)
   carries the flags of the extract.
3. **CPI/deflator series** (`cpi_old` in the legacy `.do` files) is not in
   this repo. Real-wage construction (dividing by CPI) is **out of scope**
   for `src/harmonization/` — that's silver/feature-layer work analogous to
   `src/transforms/bea/deflators.py`, and will need a CPI-U or PCE series
   wired in separately later. Code today: `config/cleaning/cps/deflators/{cpi,gdp_pce}.yaml`
   and `DeflatorMergeStep` (step `deflator_merge`) exist and merge the deflator
   columns; real wages divide by the PCE one (D-60, D-65).
4. **WKSWORK1/WKSWORK2 bridge should eventually be shared with PSID**
   (harmonization.md's explicit point — same bridge function must be used
   on both sources so the weeks metric doesn't diverge). No PSID cleaning
   code exists in this repo yet. Building it CPS-only for now is correct,
   but it should be written source-agnostically (pure function on a
   `WKSWORK1`/`WKSWORK2`-shaped input) once PSID work starts.
5. **OCC→task-quadrant mapping** needs a crosswalk that isn't in the repo:
   the legacy Stata referenced an external `occ1990dd-recode.csv` (AA2011)
   at an unreachable absolute path, and the
   `adjust_occ19{60,70,80,90}_occ1990dd.do` bridge files in `cps_clean/`
   are **empty (0 bytes)** — the actual occ1960/70/80/90 → OCC1990DD
   adjustment logic was never committed. `occupation.py` stays deferred
   until this crosswalk (or a DOT/O*NET task-index table) is sourced.

## Design

Per D-5 and D-3, every item below becomes a `Step` built from
`config/cleaning/cps/pipeline.yaml` through `STEP_BUILDERS`
(`src/cleaning/steps/registry.py`). One-off logic is a `FunctionStep` over a
function in `src/cleaning/custom_functions.py`; code tables live in
`config/cleaning/cps/*.yaml`; the availability of extract-dependent flags
comes from `SourceProfile.available_flags`. Nothing inside `src/cleaning/`
uses `Settings`, paths or `get_variable_info`; the caller passes everything in
through `CleaningContext.from_config(...)`. Target step names follow
`docs/instructions/cleaning_architecture.md`; `known_input_columns` of the
pipeline must list every column a step reads.

Status vocabulary: built, partial, conflicts (code contradicts a rule here),
not built.

### Block 1

| Item | Status | Where / target |
|---|---|---|
| `working_age_filter` (AGE 16-64) | partial | `src/cleaning/steps/band_filter.py:BandFilter`, step `age_band_filter`: AGE min 16, no upper bound. Code today: Q-6 |
| `validate_demographic_cells` (SEX, RACE, HISPAN, MARST, RELATE; cells, not values to clean) | not built | no step; would only audit codes against the extract's dictionary |
| `employed_in_labor_force_filter` (`EMPSTAT==10`, `LABFORCE==2`) | not built | `EMPSTAT` and `LABFORCE` are not in `known_input_columns`; a `MembershipFilter` per column would do it |
| `wage_salary_sample_filter` (exclude `CLASSWLY` 10/13/14 and 24-28) | conflicts | `src/cleaning/steps/membership_filter.py:MembershipFilter`, step `wage_or_self_employed_filter`, allowed `[20, 22, 24, 25, 27, 28, 10, 13, 14]` (keeps self-employed and government). Code today: Q-6 |
| `passthrough_industry_control` (`INDLY`) | not built | needs no step: the column just stays in the frame |

Built steps this plan did not foresee:

| Step / function | Where | In `pipeline.yaml` |
|---|---|---|
| `TopcodeCapStep` | `src/cleaning/steps/topcode_cap.py`, step `age_topcode` (AGE ceiling 90) | yes |
| `TopcodeAdjuster` | `src/cleaning/steps/topcode_adjuster.py`, step `wage_topcode` | yes |
| `DeflatorMergeStep` | `src/cleaning/steps/deflator_merge.py`, step `deflator_merge` | yes |
| `DerivedWeightsStep` | `src/cleaning/steps/derived_weights.py` | no |
| `age_last_year` | `src/cleaning/custom_functions.py` (`FunctionStep`) | no |
| `bridge_weeks_aa_cell_means`, `impute_hours_aa_regression` | `src/cleaning/pre1976.py` (`FunctionStep`) | no |

Tests: `tests/unit/cleaning/`.

### Block 2

| Item | Status | Target |
|---|---|---|
| `apply_topcode_multiplier` (switchable AKK 1.5x; years missing from the per-year table stay untouched) | conflicts | `steps/topcode_adjuster.py:TopcodeAdjuster` + `config/cleaning/cps/topcode/wage.yaml`; uncovered years follow its `uncovered_years` policy. Multiplier rules: D-59, D-63, D-64 |
| `allocation_exclusion` on `QINCWAGE` | built (EP-79) | `AllocationFlag` `wage_allocation` + `allocation/wage.yaml`: `_prov_wage_allocation_allocated`, null when `QINCWAGE` is absent (D-41, D-42); from survey year 1988 the flag comes from `QINCLONG` and `QOINCWAGE` where `SRCEARN` = 1 (D-66); no filter |
| `allocation_exclusion` on `QWKSWORK`/`QUHRSWORKLY` | built (EP-81) | `AllocationFlag` `weeks_allocation`, `hours_allocation` + `allocation/weeks.yaml`, `allocation/hours.yaml` (D-50); no filter |
| `bridge_weeks_worked` (`WKSWORK1`/`WKSWORK2`) | built (EP-82) | `FunctionStep` `bridge_weeks_aa_cell_means` (weeks) and `impute_hours_aa_regression` (hours) in `src/cleaning/pre1976.py`, donors from 1976-78 in the context (D-53, D-56..D-58); `bridge_weeks_pre_1976` removed |
| `uhrsworkly_filter` (per-year bounds, `impossible_value` flag) | built (EP-81) | `RangeCheck` `usual_hours`/`weeks_worked` with year bands in `pipeline.yaml`, `_out_of_bounds` flag, no rows dropped (D-48); hours topcode 98 |
| `bridge_educ_to_4level` | built (EP-80) | `CrosswalkMap` step `education_bridge` with the crosswalk named by `crosswalk_key`, `cps_educ_educ5` by default (D-45..D-47, D-79); `cps_tables.EDUCOMP_LOOKUP` is still only a pandas-era constant |
| `top_decile_wage_by_year` | out of the cleaning layer | diagnostic only: a notebook or a dbt check |

### Block 3 (`occupation` deferred, gap #5)

| Item | Status | Target |
|---|---|---|
| `document_weight_controls` (`ASECWT`/`ASECWTH`, `weight_controls_revised=True`) | not built | passthrough; "document, don't fix" |
| `carry_quality_indicators` (`QEDUC`, `QOCC`, `QOCCLY`) | not built | keep as indicator columns; list them in `known_input_columns` |
| `sensitivity_drop(df, flag_col)` | not built | include-vs-exclude comparison |
| OCC to task quadrant | deferred | sources chosen (D-112 to D-114); phase draft "Occupation mapping" |

The shared weeks bridge for PSID (gap #4) stays source-agnostic: a pure
function of `WKSWORK1`/`WKSWORK2`.

## Critical files referenced

- `notebooks/harmonization.md` (not in the repo, D-15): block classification and rationale.
- `aa_clean/` (`clean6275km.do`, `clean7678km.do`, `clean7909km.do`, `cpi.do`,
  `gdpmar.do`) and `docs/aa_clean_cleaning_procedures.md`: the porting source
  actually used. `cps_clean/cps_clean_for_wages_upd.do` (topcode lines
  242-360, weeks bridge 206-235, education 157-198, CLASSWLY line 40) is not
  in the repo (Q-9).
- `data/reference/ipums/cps/cps_00032.json`: current variable dictionary
  (45 variables); `INCWAGE` has no value labels (gap #1).
- `src/cleaning/` and `config/cleaning/cps/`: the pipeline, steps and YAML.
- `src/harmonization/cps_tables.py`: transcribed constants.
- `docs/instructions/cleaning_architecture.md`: the step and config spec.
- `src/transforms/bea/deflators.py`: style precedent for deflator code.

## Verification

- `uv run pytest tests/unit/cleaning -q` and
  `uv run pytest tests/unit/harmonization -q`; synthetic frames, not real
  bronze data.
- No UI verification: pure data transforms.
