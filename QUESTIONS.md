# Open questions

Questions only the user decides, grouped by phase (`## Phase EP-n`, questions `Q-n`). An
answer becomes a `DECISIONS.md` entry, its rule goes to `ARCHITECTURE.md`, and the question
is removed from here. Numbers are never reused.

## Unassigned

Seeded on 2026-12-23 from `docs/cleaning_known_issues.md` and
`docs/harmonization_cleaning_plan.md`. A phase that touches one of these moves it under
its own heading.

### Q-2. What should the provenance hashes cover?

`pipeline_hash` is `None` for a directly built `Pipeline`, and neither hash covers
`FunctionStep` bodies in `custom_functions.py`.
- A: per-function source hash (`inspect.getsource`; brittle under decorators).
- B: hash of the `custom_functions.py` module file (any edit invalidates every run).
- C: record the resolved dotted path plus the package version.

Recommendation: C, folded into `compute_hash()`, plus computing `pipeline_hash` from the
step list for directly built pipelines.

### Q-3. Is a null `YEAR` a coverage problem or a data-quality problem?

`TopcodeAdjuster` and `DeflatorMergeStep` both pass null-`YEAR` rows through with a warning,
even under `uncovered_years: "error"`. Any change must touch both steps together.
- A: coverage — `uncovered_years` governs it, so `error` raises.
- B: data quality — a separate validation step rejects null `YEAR` before these steps.

Recommendation: B; the current warning messages already read it that way.

### Q-5. Where does the OCC → task-quadrant crosswalk come from?

Occupation mapping is blocked: the legacy `occ1990dd-recode.csv` (AA2011) is not in the
repo and the `adjust_occ19{60,70,80,90}_occ1990dd.do` bridge files are empty. Options: the
Dorn `occ1990dd` crosswalk, a DOT/O*NET task-index table, or another source the user names.
No recommendation without the user's research choice.

### Q-6. Which CPS sample filter does the wage analysis use?

`docs/harmonization_cleaning_plan.md` records the legacy Stata rule (exclude self-employed
`CLASSWLY` 10/13/14 and government 24–28), while `config/cleaning/cps/pipeline.yaml`
keeps wage *and* self-employed workers including government (a universe filter). Is the
narrower wage-sample filter a later step, or was the rule changed? The same doc's working-age
filter is 16–64, while the `age_band_filter` step has no upper bound.

### Q-7. Does the topcode multiplier apply to IPUMS `INCWAGE`?

`docs/harmonization_cleaning_plan.md` gap #1 keeps the multiplier off by default, for fear of
treating IPUMS-adjusted top codes twice, while `config/cleaning/cps/topcode/wage.yaml` applies
1.5 (aa_clean bands). Which one holds for the IPUMS extract?

- A: off for IPUMS `INCWAGE`, as gap #1 says.
- B: 1.5 on, as aa_clean does for the original CPS files.

No recommendation before IPUMS's `INCWAGE` top-code documentation is checked year by year.

### Q-8. Which method bridges pre-1976 interval weeks worked?

The doc's rule assigns interval midpoints (7/20/33/43.5/48.5/51); the code
(`custom_functions.py:bridge_weeks_pre_1976`) fits cell means from 1976–78 (aa_clean
`clean7678km.do`, `clean6275km.do`). Which method is the project's?

- A: interval midpoints, the doc's rule.
- B: cell means fit from 1976–78, as aa_clean and the code do.

Recommendation: B (ported from aa_clean and tested; a fit from the data is allowed for a
structural fact about the source).

### Q-9. Which legacy code is the porting source: `cps_clean/` or `aa_clean/`?

The doc cites `cps_clean/` line references, but `cps_clean/` is not in the repo; the cleaning
steps are ported from `aa_clean/`. Is `cps_clean/` obsolete, or should it be restored?

- A: `cps_clean/` is obsolete; `aa_clean/` is the only porting source.
- B: restore `cps_clean/` and keep its line references.

Recommendation: A (every ported step cites `aa_clean/`).
