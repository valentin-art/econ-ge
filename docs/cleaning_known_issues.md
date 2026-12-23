# Cleaning layer — known issues

Real findings from the `src/cleaning/` reviews (`reviews/PR-8*.md`) that are **not** fixed
in the code today. Recorded here so they are not lost between sessions. Each entry states
the symptom, how to reproduce it, why it was left, and what a fix would involve.

Nothing here is a silent unknown — every item is a deliberate deferral.

---

## 1. Immutability is skin-deep

`CleaningContext` exposes `topcode`, `deflators` and `crosswalks` as read-only
`MappingProxyType` views, but the views guard only the public accessor. The underlying
dicts stay mutable through `__dict__`:

```python
ctx.__dict__['deflators_']['hacked'] = None   # succeeds
ctx.compute_hash()                            # silently different
```

That matters more than a normal mutability wart because `compute_hash()` is the
provenance record: a context can be altered after construction and still look like a
legitimately-built one.

**Why it was left.** The obvious fix — deep-freezing at construction — is what the
`MappingProxyType`-everywhere design originally did, and it broke both `pickle` (needed by
multiprocess executors such as Dagster's) and `model_dump(mode="json")`. The regression
test at `tests/unit/cleaning/test_context.py::test_context_survives_pickle_deepcopy_and_json_dump`
exists precisely to stop that being reintroduced.

**A fix would need** either a custom `__deepcopy__`/`__reduce__` pair that survives
pickling while keeping the frozen mappings, or an explicit decision that immutability here
is by convention only — in which case the class docstring should say so rather than
implying a guarantee the code does not provide.

---

## Lower priority

- **Resolved by D-18 / D-19 (EP-76):** the two provenance holes (`pipeline_hash` for a
  directly built `Pipeline`, `FunctionStep` bodies) and the null-`YEAR` warning outside the
  `uncovered_years` policy in `TopcodeAdjuster` and `DeflatorMergeStep`.
- **Resolved by D-17:** `cps_filters.py` and `cps_transformers.py` (dead pandas duplicates
  of the Polars cleaning layer) were deleted. `src/harmonization/cps_tables.py` remains as
  the transcription source of truth for `config/cleaning/cps/deflators/*.yaml` and
  `topcode/*.yaml`; it is imported by nothing in `src/`, only by tests.
- **Module-level `assert`s** at `src/harmonization/cps_tables.py` (the
  `KM_1982_DEFLATOR_REF` and `EDUCOMP_LOOKUP` length checks) vanish under `python -O`.
  Impact is low since both invariants are also covered by tests in
  `tests/unit/harmonization/test_cps_tables.py`.

## Separately tracked, not deferred

The `MAXWG` wage topcode anomaly for survey years 1996-2002 is **not** listed here — it is
enforced by a deliberately-failing test,
`tests/unit/cleaning/test_context.py::test_wage_topcode_has_no_unexplained_threshold_collapse`,
and documented inline in `config/cleaning/cps/topcode/wage.yaml`.
