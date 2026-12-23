# Open questions

Questions only the user decides, grouped by phase (`## Phase EP-n`, questions `Q-n`). An
answer becomes a `DECISIONS.md` entry, its rule goes to `ARCHITECTURE.md`, and the question
is removed from here. Numbers are never reused.

## Unassigned

Seeded on 2026-12-23 from `docs/cleaning_known_issues.md` and
`docs/harmonization_cleaning_plan.md`. A phase that touches one of these moves it under
its own heading.

### Q-1. Is `CleaningContext` immutable by guarantee or by convention?

The `MappingProxyType` views guard only the accessors; `ctx.__dict__['deflators_']` stays
mutable, so `compute_hash()` can describe a context that was altered after construction.
Deep-freezing broke `pickle` and `model_dump(mode="json")`
(`tests/unit/cleaning/test_context.py::test_context_survives_pickle_deepcopy_and_json_dump`).
- A: custom `__deepcopy__`/`__reduce__` that keeps the frozen mappings and survives pickling.
- B: declare immutability a convention and say so in the class docstring.

Recommendation: B now (cheap, honest), A if a mutation bug ever shows up.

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

### Q-4. What happens to the pandas `src/harmonization/` layer?

`cps_filters.py` and `cps_transformers.py` are imported by nothing in `src/`, only by tests;
`cps_tables.py` is the transcription source for `config/cleaning/cps/*.yaml`. Two layers
drifted once already (the CPI-2000 bug was fixed twice).
- A: delete the dead modules, keep `cps_tables.py` as the transcription source.
- B: keep all, mark them as legacy reference.

Recommendation: A.

### Q-5. Where does the OCC → task-quadrant crosswalk come from?

Occupation mapping is blocked: the legacy `occ1990dd-recode.csv` (AA2011) is not in the
repo and the `adjust_occ19{60,70,80,90}_occ1990dd.do` bridge files are empty. Options: the
Dorn `occ1990dd` crosswalk, a DOT/O*NET task-index table, or another source the user names.
No recommendation without the user's research choice.

### Q-6. Which CPS sample filter does the wage analysis use?

`docs/harmonization_cleaning_plan.md` records the legacy Stata rule (exclude self-employed
`CLASSWLY` 10/13/14 and government 24–28), while `config/cleaning/cps/pipeline.yaml`
keeps wage *and* self-employed workers including government (a universe filter). Is the
narrower wage-sample filter a later step, or was the rule changed?
