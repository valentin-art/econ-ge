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

## 2. Two provenance holes

`RunReport` carries two hashes that are meant to identify a run's inputs. Both have gaps.

- **`pipeline_hash` is `None` for any directly-constructed `Pipeline`.** It is populated
  from `self.source_hash`, which only `Pipeline.from_config` sets (`src/cleaning/base.py`,
  in the `from_config` return). A `Pipeline(steps=[...], name=...)` built in a notebook or
  a test reports no pipeline identity at all.
- **Neither hash covers `FunctionStep` bodies.** `context_hash` covers the YAML
  methodology and `pipeline_hash` covers the pipeline YAML text, but a `FunctionStep`
  resolves a dotted path into `src/cleaning/custom_functions.py`. Editing a function there
  — say the default in `bridge_weeks_pre_1976` — changes results while both hashes stay
  byte-identical.

**Why it was left.** Hashing function source is a design decision with real trade-offs
(`inspect.getsource` is brittle under decorators and re-exports; hashing the module file
makes every unrelated edit invalidate every run). It deserves its own change.

**A fix would need** a decision on granularity — per-function source hash, module hash, or
recording the resolved dotted path plus a package version — and then folding it into
`compute_hash()` alongside the existing inputs.

## 3. `TopcodeAdjuster`'s null-`YEAR` warning sits outside the policy

A row with a null `YEAR` matches no threshold band, so it passes through unadjusted. It is
always reported as a `StepReport` warning and **never raises — even under
`uncovered_years: "error"`**, because the raise is guarded by the list of uncovered
*non-null* years, which is empty when every uncovered row has a null year.

Arguably it should raise: those rows do pass through unadjusted, which is exactly what the
`error` policy exists to prevent.

**Why it was left.** `DeflatorMergeStep` behaves identically — verified side by side — so
the two steps are currently consistent, and consistency across the step family is the more
valuable property. A one-sided change would make the two steps disagree about what `error`
means.

**A fix would need** to change **both** steps together, and to decide whether a null
`YEAR` is a coverage problem (config's fault, so `uncovered_years` governs it) or a data
quality problem (input's fault, so it belongs to a separate validation step). The current
messages treat it as the latter.

---

## Lower priority

- **`src/harmonization/` is imported by nothing in `src/`** — only by tests.
  `cps_tables.py` is load-bearing as the transcription source of truth for
  `config/cleaning/cps/deflators/*.yaml` and `topcode/*.yaml`, so it cannot simply be
  deleted, but `cps_filters.py` and `cps_transformers.py` appear to be dead. The pandas
  layer duplicating the Polars cleaning layer is a standing drift risk — the CPI-2000
  transcription bug had to be fixed in two places for exactly this reason.
- **Module-level `assert`s** at `src/harmonization/cps_tables.py` (the
  `KM_1982_DEFLATOR_REF` and `EDUCOMP_LOOKUP` length checks) vanish under `python -O`.
  Impact is low since both invariants are also covered by tests in
  `tests/unit/harmonization/test_cps_tables.py`.

## Separately tracked, not deferred

The `MAXWG` wage topcode anomaly for survey years 1996-2002 is **not** listed here — it is
enforced by a deliberately-failing test,
`tests/unit/cleaning/test_context.py::test_wage_topcode_has_no_unexplained_threshold_collapse`,
and documented inline in `config/cleaning/cps/topcode/wage.yaml`.
