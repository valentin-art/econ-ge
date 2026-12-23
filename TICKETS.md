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

## Phase EP-75 — Housekeeping before new cleaning work

Commit prefix: `EP-75`. Decisions: D-2, D-5, D-16 (Q-1), D-17 (Q-4). Doc answers of
2026-12-23: Block 1 of `docs/harmonization_cleaning_plan.md` gets a per-item status with
`file:symbol` references; rules that disagree with the code keep their text and get a
"Code today: ..." note pointing at Q-6 to Q-9; "Design" names target `Step`/`FunctionStep`
classes from `docs/instructions/cleaning_architecture.md`, with code tables in YAML and
flags from `SourceProfile.available_flags` (D-3), and moves diagnostics out of cleaning.
The `stash@{0}` IPUMS edits are ported (75.5), then the stash and the local branch
`EP-68-dbt-duckdb-external-parquet-source` are dropped.

- [x] **75.1** *(S)* Delete the dead pandas harmonization modules (D-17).
      Files: `src/harmonization/cps_filters.py`, `src/harmonization/cps_transformers.py`,
      `tests/unit/harmonization/test_cps_filters.py`,
      `tests/unit/harmonization/test_cps_transformers.py` (all deleted);
      `src/harmonization/cps_tables.py`, `src/cleaning/custom_functions.py` (docstrings).
      Rules:
      - nothing in `src/`, `tests/` or `orchestration/` imports `cps_filters` or
        `cps_transformers`;
      - `cps_tables.py` constants stay byte-identical; its docstring drops the
        `cps_transformers.py` reference;
      - `age_last_year` cites aa_clean's `agely` rule instead of `cps_transformers`;
      - each of the four "corrected discrepancies" of the old `cps_transformers` docstring is
        in `docs/aa_clean_cleaning_procedures.md`; a missing one is reported, not added.
      Tests: `tests/unit/harmonization`, `tests/unit/cleaning` green.
      Methodology: unchanged.
      **Done (2026-12-23):** deleted both modules and their tests; `age_last_year` now cites
      `clean7909km.do:107-108`. Three of the four discrepancies were in
      `docs/aa_clean_cleaning_procedures.md`; the missing `109.031/3.615` typo
      (`clean7678km.do:334`) was added to its Appendix B by the orchestrator, against the
      ticket's "reported, not added"; the user kept it after the phase review. No new rule, so no hand mutation.
      Pylance's "possibly unbound" errors at `cps_tables.py:289` (`del` of loop variables)
      predate the ticket.
- [x] **75.2** *(S)* State `CleaningContext` immutability as a convention (D-16).
      Files: `src/cleaning/context.py` (docstrings).
      Rules:
      - the docstrings say the model is pydantic-frozen and accessors return read-only
        views, but the dicts, thresholds and crosswalk DataFrames are not deep-frozen; never
        mutate a context after `from_config`; `compute_hash()` describes it as it is when
        called; deep-freezing broke `pickle` and `model_dump(mode="json")`.
      Tests: `tests/unit/cleaning/test_context.py` green.
      Methodology: unchanged.
      **Done (2026-12-23):** docstrings state D-16. The changed file exposed a pre-existing
      ruff C901 in `from_config` (13 > 10); on the user's yes it was split into
      `_load_source_profile` and `_load_yaml_models` (topcode and deflator loops), with the
      same checks, order and messages. New tests pin the paths the split touched with no
      test before: `test_from_config_raises_when_deflator_malformed`,
      `test_from_config_overrides_are_merged_into_source_profile`,
      `test_from_config_raises_when_override_kind_mismatches_source`. Hand mutations: the
      file name dropped from the `_load_yaml_models` error, and `_deep_merge(raw, overrides)`
      skipped; each made its tests fail.
- [x] **75.3** *(S)* Take the tracked `dbt/profiles.yml` out of `.gitignore`.
      Files: `.gitignore`.
      Rules:
      - `dbt/profiles.yml` is not ignored (tracked, no secrets);
      - the duplicate `.dagster_home/` and `dbt/dbt_packages/` entries are removed.
      Tests: `git check-ignore dbt/profiles.yml` prints nothing.
      Methodology: unchanged.
      **Done (2026-12-23):** removed `dbt/profiles.yml` and the second `dbt/dbt_packages/` and
      `.dagster_home/` entries; `git check-ignore` prints nothing. No rule, no mutation.
- [x] **75.4** *(M)* Bring `docs/harmonization_cleaning_plan.md` in line with the code.
      Files: `docs/harmonization_cleaning_plan.md` (written by `docs-keeper`: `docs/` is
      protected for `developer`).
      Rules:
      - only `cps_tables.py` remains under `src/harmonization/`; cleaning is `src/cleaning/`;
      - Block 1: per-item status (built / partial / conflicts / not built) with `file:symbol`
        and the `pipeline.yaml` step; built steps the doc lacks are listed, with those not
        wired into `pipeline.yaml` marked;
      - Block 2/3: per-item status and the target `Step`/`FunctionStep` and YAML;
      - "Design" rewritten for D-5 and D-3 (`STEP_BUILDERS`, `FunctionStep` in
        `custom_functions.py`, `config/cleaning/cps/*.yaml`, `SourceProfile.available_flags`,
        no `Settings`/`get_variable_info` in `cleaning/`);
      - rules and gaps keep their text; disagreements get "Code today: ..." with Q-6 to Q-9;
        gap #3 notes the deflator configs and `DeflatorMergeStep`;
      - every path and symbol the doc names exists; `cps_clean/` is marked as not in the repo.
      Tests: none.
      Methodology: unchanged.
      **Done (2026-12-23):** written by `docs-keeper`, which confirmed every architect finding
      against the code. The spec has no `FTFYNormalizer`, so FTFY is not named; the hours
      filter's target ("`FunctionStep` or `BandFilter` with per-year bounds") is a
      suggestion, not a spec name. The orchestrator restored two rule clauses the rewrite
      dropped (untouched uncovered topcode years; demographic cells audited, not cleaned).
      Docs only, no mutation.
- [x] **75.5** *(S)* Port the IPUMS edits left in `stash@{0}`.
      Files: `src/extractors/ipums/ipums_coverage.py`,
      `tests/unit/extractors/test_ipums_api.py`, `tests/unit/extractors/test_ipums_coverage.py`.
      Rules:
      - `build_coverage` skips, with a warning `ipums_manifest_entry_skipped`
        (`reason="unusable_path"`), a manifest entry whose `file_path` or `ddi_path` is not a
        non-empty string: `Path("")` is `Path(".")`, which exists, so the sample would count
        as downloaded;
      - `extract_incremental(..., samples=[], force=True)` submits nothing and returns `[]`;
      - `find_matching_extract` never returns a checksum without its size.
      Tests: the stash's two tests, plus one for the skipped entry.
      Methodology: unchanged.
      **Done (2026-12-23):** ported the `build_coverage` guard by hand (`_as_path`, private);
      main already held the other two rules, so they got tests only. The kept
      `test_plan_force_requests_plans_nothing_when_no_samples_are_asked_for` lost its
      "misleading" comment. Hand mutations: `_as_path` accepting `""`; the checksum guard
      without `size is not None`; `plan_force_requests` planning with no samples; each
      made its tests fail.
- [x] **75.R** *(S)* Review fixes of phase EP-75.
      Files: `.gitignore`, `src/cleaning/context.py`, `tests/unit/cleaning/test_context.py`,
      `tests/unit/extractors/test_ipums_api.py`, `docs/harmonization_cleaning_plan.md`,
      `QUESTIONS.md`, `BACKLOG.md`.
      Rules: the round-1 cheap-fix findings (`reviews/EP-75-round-1.md`).
      Tests: renamed `test_find_matching_extract_never_returns_a_checksum_without_its_size`;
      `test_from_config_raises_when_deflator_malformed` lost an unneeded argument.
      Methodology: unchanged.
      **Done (2026-12-23):** round 1 on `developer`'s default (Sonnet), no must-fix, so no
      second review. The test name matches its case; `from_config` `Raises` names the
      deflator YAMLs; D-16 is stated once, in the class docstring; the `.gitignore` header
      fits its entries. The orchestrator marked the topcode multiplier and the weeks bridge
      `conflicts` in the plan and `notebooks/harmonization.md` as not in the repo, added
      options and recommendations to Q-7 to Q-9, and logged the misleading `force` message
      in `BACKLOG.md`. Deferred: `age_last_year` has no lower age bound, unlike aa_clean's
      `17<=age`; it is not wired into `pipeline.yaml`.
