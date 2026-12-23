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

## Phase EP-77 — Data layer contract

Commit prefix: `EP-77`. Branch `EP-77-data-layer-contract`. Tests: `TESTS=agent` for this
phase (the user's choice; `.claude/run-phase.env` unchanged).

Decisions: D-7 (superseded in part by D-22), D-20 (what each layer may drop), D-21
(harmonization is a silver contract), D-22 (model input is a frozen snapshot of gold marts),
D-23 (layer names and renames), D-24 (BEA exception), D-25 (NBER CPS for validation only),
D-26 (real wages and experience in silver), D-27 (cross-cutting silver rules), D-28 (column
naming), D-29 (relative manifest paths).

Order: 77.1 → 77.2 → the user moves `data/external` → `data/raw` by hand → 77.3 → 77.4, 77.5.

- [x] **77.1** *(M)* Raw manifests store paths relative to their directory.
      Files: `src/extractors/manifest.py`; `src/extractors/ipums/ipums_api.py` (`find_matching_extract`); `src/extractors/ipums/ipums_coverage.py` (`build_coverage`, `_as_path`); `src/extractors/ipums/ipums_ddi.py` (`collection_flag_registry`); `src/pipelines/ipums_parse_pipeline.py` (`_collection_manifest_entries`, the parse loop); tests in `tests/unit/extractors/` and `tests/unit/pipelines/test_ipums_parse_pipeline.py`. Doc (orchestrator): `docs/ipums_cps_extraction.md` «On-disk layout».
      Rules:
      - `resolve_manifest_path(source_dir, value) -> Path | None` in `manifest.py` (D-29): a non-str or empty value → None; a relative value → `source_dir / value`; an existing absolute path → unchanged; a missing absolute path → `source_dir / Path(value).name` if that exists, else the absolute path unchanged.
      - `append_to_manifest` writes `file_path` and the metadata keys in `MANIFEST_PATH_KEYS = ("ddi_path", "sps_path")` relative to `source_dir` (POSIX) when under it, absolute otherwise; only the written copy changes, `record.file_path` and `record.metadata` stay as built; existing entries are not rewritten.
      - All five IPUMS readers resolve paths through `resolve_manifest_path`; a None is skipped (build_coverage keeps its `reason="unusable_path"` warning). Cache matching, checksum checks and the "no manifest entries" error are unchanged.
      Tests: `resolve_manifest_path` for relative, existing absolute, missing absolute with and without the file by name, and "", None, 5; `append_to_manifest` for IPUMS, BEA and CPS shapes, a file outside `source_dir`, and an unchanged record; the move scenario: extract into `tmp/external`, move to `tmp/raw`, then cache hit (also for an old-style absolute manifest), `build_coverage`, `parse_ipums_extracts` and `collection_flag_registry` all work; an empty `file_path` is skipped.
      Methodology: unchanged
      **Done (2026-12-23):** helper and `MANIFEST_PATH_KEYS` in `manifest.py`; `append_to_manifest` writes relative paths on a copy of the metadata; the five readers resolve through the helper. Assumptions: `_as_path` removed (replaced by the helper); the parse loop re-resolves already filtered entries with an `assert` for mypy; `summary_from_metadata` keeps the raw `ddi_path` string as a marker; the `collection_flag_registry` test puts the codebook under `downloads/` so the loose `*.xml` sweep cannot hide a broken resolve. Hand mutations: no name fallback → 4 tests failed (unit, cache hit, coverage, parse); "" → `source_dir` → 4 empty-value tests failed; in-place metadata mutation → 2 tests failed. `find_matching_extract`'s empty `file_path` test was not mutated on its own.

- [x] **77.2** *(M)* Rename the data paths and the Dagster raw asset: `external` → `raw`, `features` → `model_input`.
      Files: `src/config/settings.py`; `src/extractors/{bea/bea_api,cps/cps,ipums/ipums_api}.py`; `src/jobs/{extract_bea,ipums_bronze,parse_bea_bronze}.py`; `src/pipelines/{bea_extract_pipeline,bea_parse_pipeline,ipums_extract_pipeline,ipums_parse_pipeline}.py`; `orchestration/assets/bea.py`; `orchestration/jobs.py`; `scripts/run_bea_pipeline.sh`; `tests/unit/config/test_settings.py`. Docs (orchestrator): `ARCHITECTURE.md`, `CLAUDE.md` (data-flow sentence), `docs/ipums_cps_extraction.md`, `docs/ipums_cps_parsing.md`, `docs/ipums_bronze_cli.md`.
      Rules (D-23):
      - `DataPaths.raw == root / "raw"`, `DataPaths.model_input == root / "model_input"`; `external` and `features` removed, no alias.
      - `cps_external_dir` → `cps_raw_dir(source) == raw / "cps" / source`; `cps_raw_dictionaries_dir` keeps its name and equals `cps_raw_dir(source) / "dictionaries"`.
      - Parameters and locals `external_dir` → `raw_dir` in `src/`; docstrings and log text say `data/raw/...`; tmp-dir names in tests stay.
      - Dagster: `bea_external` → `bea_raw`, `group_name="raw"`, `bea_bronze` `deps=[bea_raw]`; `bea_full_refresh` selects groups `raw`, `bronze_bea`, `silver_bea`.
      - Untouched: dbt `external_location`, "external source" in docs, `.envrc`/`DATA_ROOT`.
      Tests: `raw`, `model_input`, `cps_raw_dir("mw")`, `cps_raw_dictionaries_dir("mw")` under a monkeypatched `DATA_ROOT`; `external`, `features`, `cps_external_dir` are gone; extractor default `storage_dir`s use `raw`.
      Methodology: unchanged
      **Done (2026-12-23):** renamed as specified, no aliases; `import orchestration.definitions` succeeds. Assumptions: "external API"/"external resources"/"external JSON" wording in docstrings kept (it names the source, not the layer); test tmp dirs named `external` kept; the default `storage_dir` test monkeypatches the module-level `settings.paths`. Hand mutations: `raw` back to "external" → 2 tests failed; source segment dropped from `cps_raw_dir` → 1 test failed. Docs: CLAUDE.md data flow, ARCHITECTURE layer table, IPUMS extraction/parsing/bronze CLI docs.

- [x] **77.3** *(L by count, a pure move)* Move the BEA silver package `src/features/bea/` → `src/transforms/bea/`.
      Files: `src/features/bea/*.py` → `src/transforms/bea/` (contents unchanged); new `src/transforms/__init__.py`; `src/features/` deleted whole; `src/pipelines/bea_silver_pipeline.py` (imports, docstring); `tests/unit/features/test_*.py` → `tests/unit/transforms/bea/`; `dbt/models/marts/_marts__models.yml`; `dbt/tests/singular/bea_shares_sum_plausible.sql`. Docs (orchestrator): `ARCHITECTURE.md`, `implementation-plan.md`, `docs/bea_silver_derivations.md`, `docs/harmonization_cleaning_plan.md`, `audit-plan.md`.
      Rules:
      - Module contents byte-identical; every package keeps an `__init__.py` (D-14).
      - Afterwards `src\.features|src/features|tests/unit/features` matches nothing outside `DECISIONS.md` and closed tickets and reports.
      - Over `MAX_FILES` and `MAX_SRC_LINES` because `diff_check.py` counts renames as delete plus add; the overage is accepted by the user (D-23).
      Tests: the moved tests pass with only the import changed; `importlib.util.find_spec("src.features") is None`.
      Methodology: unchanged
      **Done (2026-12-23):** moved; module files byte-identical (checked against HEAD). Assumptions: the tests tree has no `__init__.py` files, so none were added under `tests/unit/transforms/`; new `test_package_layout.py` checks `src.features` is gone and `src.transforms.bea` imports. Hand mutation: recreated `src/features/__init__.py` → `test_src_features_package_is_gone` failed. Size: 30 files and 1276 lines under `--no-renames`, accepted (D-23).

- [x] **77.4** *(S)* Drafts name their layer.
      Files: `implementation-plan.md` (docs, orchestrator).
      Rules: each draft gets a "Layer:" line and the questions D-20…D-29 leave to it: CPS silver end to end (silver and gold staging; Q-10 first; `survey_year`/`income_year`; core columns; renaming the UPPERCASE derived columns; keeping `INCWAGE`/`AGE` beside topcoded values and a row-level topcode flag); CPS wage sample (silver flags, Q-6, flag naming); education bridge (silver, `educ4`); hours, FTFY and experience (silver flags, `pexp`, where real wages land and the deflator base year); wage marts (gold: intermediate applies flags, marts aggregate with source weights); occupation mapping (silver, `occ_quadrant`, crosswalk as a side input); model specification (the model-input snapshot and manifest, the BEA revisit).
      Tests: none (docs).
      Methodology: unchanged
      **Done (2026-12-23):** added a **Layer:** line to each of the seven drafts with the questions D-20…D-29 leave to it.

- [x] **77.5** *(S)* Topic docs and BACKLOG follow the contract.
      Files: `docs/instructions/postgres_vs_duckdb.md`; `docs/instructions/cleaning_architecture.md`; `BACKLOG.md` (docs, orchestrator).
      Rules: model input is a frozen Parquet snapshot of gold marts, never built from silver (D-22); analysis-sample "filters" are flag producers and silver drops only technical records and records outside the universe (D-20); BACKLOG items for the BEA revisit at the model specification (D-24) and the NBER CPS validation (D-25).
      Tests: none (docs).
      Methodology: unchanged
      **Done (2026-12-23):** added principle 6 (D-20, D-22) to `cleaning_architecture.md`, a D-22 note and a neutral `gold.<mart>` in `postgres_vs_duckdb.md`, two BACKLOG items (D-24, D-25).

- [x] **77.R** *(S)* Review fixes of phase EP-77 (round 1, developer default).
      **Done (2026-12-23):** must-fix: `test_append_never_rewrites_existing_entries` pins that `append_to_manifest` leaves existing entries as written (seeded under the manifest dir, so a normalizing mutation is visible; mutation → the test failed). cheap-fix: `_collection_manifest_entries` returns `(entry, data_path, ddi_path)` so the parse loop resolves once and the mypy `assert` is gone; marts description says "Python transforms"; `cleaning_architecture.md` cross-reference now "principle 7"; ARCHITECTURE diagram separator restored. Updated tests: `tests/unit/extractors/test_manifest.py`. Deferred: no test of the Dagster `bea_full_refresh` selection (orchestration venv has no test setup).
