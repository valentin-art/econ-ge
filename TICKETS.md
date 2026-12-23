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

## Phase EP-76 — Provenance and data quality

Commit prefix: `EP-76`. Branch `EP-76-provenance-data-quality`.

Decisions: D-5, D-6, D-18 (pipeline hash from the step list, `FunctionStep` module file),
D-19 (null `YEAR` raises).

- [x] **76.1** *(M)* Pipeline hash from the step list.
      Files: `src/cleaning/base.py`; `tests/unit/cleaning/test_cleaning_base.py`, `tests/unit/cleaning/test_pipeline_from_config.py`
      Rules:
      - `Step.fingerprint() -> dict`: `{"type": "<module>.<qualname>", **vars(self)}`. Canonical form: `frozenset`/`set` become a sorted list, dict keys are sorted, and a value that is not JSON-serialisable raises `TypeError`. No `default=str`: a `<function at 0x..>` repr changes on every run. (D-18)
      - `Pipeline.compute_hash() -> str`: sha256 of `json.dumps([s.fingerprint() for s in steps], sort_keys=True)`. Depends on step order; excludes `name`, `known_input_columns`, `validate_between_steps`, `fail_on_warning`.
      - `Pipeline.apply` sets `RunReport.pipeline_hash = self.compute_hash()` for every pipeline; the `source_hash` argument is removed and `pipeline_hash` becomes `str`. (D-18)
      - `from_config` and a direct `Pipeline(...)` with the same steps give the same hash.
      Tests: same steps give the same hash; changing one kwarg (`BandFilter.min_value`), the step order or a step name changes it; a `MembershipFilter` built from values in a different order gives the same hash; `from_config` equals the equivalent direct build; an attribute that cannot be serialised raises `TypeError`.
      Methodology: unchanged
      **Done (2026-12-23):** `_canonical`, `Step.fingerprint()` and `Pipeline.compute_hash()` in `base.py`; `source_hash` removed, `RunReport.pipeline_hash` is `str`, set on every run. Outside the Files list: `MembershipFilter.fingerprint()` sorts `allowed_values` (`key=repr`), so their order does not change the hash. Assumptions: `vars(self)` puts `name`, `required_columns` and `produced_columns` in the fingerprint; a non-serialisable attribute raises `TypeError` inside `apply()`. Landed through one gate run with 76.2: at this commit the three `FunctionStep` pipeline tests fail until 76.2. Hand mutations: `pipeline_hash=""` → `test_apply_sets_pipeline_hash_for_direct_pipeline`; steps sorted by name → `test_compute_hash_changes_with_kwarg_name_and_order`; no set sorting in `_canonical` → `test_fingerprint_turns_sets_into_sorted_lists` (killed under `PYTHONHASHSEED=1`; it survives by chance 1 in 120 seeds); no `allowed_values` sorting → `test_membership_filter_value_order_does_not_change_hash`; `str(value)` instead of raising → `test_fingerprint_rejects_unserialisable_attribute`.

- [x] **76.2** *(S)* `FunctionStep` fingerprint covers the function's module.
      Files: `src/cleaning/steps/function_step.py`; `tests/unit/cleaning/steps/test_function_step.py`
      Rules:
      - `FunctionStep.fingerprint()` replaces `fn` with `{"function": "<fn.__module__>.<fn.__qualname__>", "params": <partial.keywords, sorted>, "source_sha256": ...}`, after unwrapping `functools.partial` and `inspect.unwrap`. (D-18)
      - `source_sha256` is the sha256 of the bytes of `inspect.getsourcefile(fn)`. (D-18)
      - When the source file cannot be found (`OSError`/`TypeError`, or `None`), raise `ValueError` naming the step. (D-18)
      Tests: a module written to `tmp_path` and imported; editing the function body and reloading changes the hash; editing a helper in the same module changes it; changed `params` change it; a builtin function raises `ValueError`.
      Methodology: unchanged
      **Done (2026-12-23):** `FunctionStep.fingerprint()` builds its own dict (the base one would raise on `fn`) with `fn` as dotted name, `partial` keywords (nested partials merged, the outer one wins) and the module file's sha256. Hand mutations: hash over empty bytes → `test_fingerprint_names_function_params_and_file_hash`, `test_fingerprint_changes_when_function_body_or_helper_is_edited`; partial keywords dropped → `test_fingerprint_changes_with_params`; `source_file is None` check off → `test_fingerprint_of_builtin_raises_value_error_naming_the_step`.

- [x] **76.3** *(S)* Null `YEAR` raises in `TopcodeAdjuster` and `DeflatorMergeStep`.
      Files: `src/cleaning/steps/topcode_adjuster.py`, `src/cleaning/steps/deflator_merge.py`; `tests/unit/cleaning/steps/test_topcode_adjuster.py`, `tests/unit/cleaning/steps/test_deflator_merge.py`
      Rules:
      - Both steps raise `ValueError("<Step> <name>: N rows have a null YEAR; YEAR must be non-null")` under both `uncovered_years` values. (D-19)
      - The raise comes before the coverage check and the sorting of years, so the earlier `TypeError` regression stays fixed.
      - The `no_threshold - n_null_year` subtraction and the null-`YEAR` warnings are removed.
      Tests: null `YEAR` raises under `warning` and under `error` in both steps; non-null uncovered years behave as before. Rewrite `test_null_year_is_reported_separately_from_an_uncovered_year`, `test_null_year_raises_a_value_error_not_a_type_error_under_error_policy` and `test_null_year_is_reported_separately_from_a_missing_table_entry`.
      Methodology: unchanged
      **Done (2026-12-23):** both steps raise the D-19 `ValueError` before band matching, the coverage check and the year sort; the null-`YEAR` warnings and the subtraction are gone, `_check_coverage` takes `list[int]`, docstrings updated. The three old tests are replaced by raise tests under both policies. Assumptions: a reserved-column clash (`TopcodeAdjuster`) or a missing table (`DeflatorMergeStep`) raises before the null check; no other test or fixture feeds null `YEAR`. Hand mutation: both raises disabled → both topcode null-year tests and both deflator parametrizations failed (the deflator one with the old `TypeError`, so the raise-before-sort order is pinned).

- [x] **76.R** *(S)* Review fixes of phase EP-76.
      Files: `src/cleaning/base.py`, `src/cleaning/steps/function_step.py`, `docs/cleaning_known_issues.md`; `tests/unit/cleaning/test_cleaning_base.py`, `tests/unit/cleaning/steps/test_function_step.py`
      Rules (round 1, `reviews/EP-76-round-1.md`):
      - `Pipeline.apply` computes `pipeline_hash` once before the step loop, so a fingerprint error fails before any step runs (principle 5). (must-fix)
      - `FunctionStep.fingerprint()` keeps positional `partial` args (`"args"`). (cheap-fix)
      - A source path that does not exist on disk raises the D-18 `ValueError` naming the step, not `FileNotFoundError`. (cheap-fix)
      - The set-sorting test uses a deterministic input. (cheap-fix)
      - `docs/cleaning_known_issues.md` §2 and §3, resolved by D-18/D-19, are removed. (cheap-fix)
      Tests: added `test_apply_computes_the_hash_before_running_any_step`, `test_fingerprint_changes_with_positional_partial_args`, `test_fingerprint_of_function_whose_source_file_is_missing_raises_value_error`; changed `test_fingerprint_turns_sets_into_sorted_lists` (`frozenset({8, 1})` with a premise check).
      Methodology: unchanged
      **Done (2026-12-23):** round 1 on Sonnet. Hand mutations: hash back at the `RunReport` build → `test_apply_computes_the_hash_before_running_any_step`; no `args` accumulation → `test_fingerprint_changes_with_positional_partial_args`; `read_bytes` outside the `try` → `test_fingerprint_of_function_whose_source_file_is_missing_raises_value_error`; no set sorting → `test_fingerprint_turns_sets_into_sorted_lists`.
      Round 2 (`reviews/EP-76-round-2.md`, no must-fix, cheap-fix only, Sonnet, no review after): the nested-partial check now uses an inner `partial` with an instance attribute, which CPython does not flatten (a subclass is flattened too), so the `args` order is pinned — mutation `args = args + fn.args` → `test_fingerprint_changes_with_positional_partial_args`; the missing-source `ValueError` chains its cause (`from exc`).
