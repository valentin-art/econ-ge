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

## Phase EP-82 — CPS pre-1976 bridges

Commit prefix: `EP-82`. Decisions: D-53 (amends D-6, D-16), D-56, D-57; also D-18, D-20,
D-31, D-34, D-38, D-44, D-48, D-49.

- [x] **82.1** *(S)* `CleaningContext.donors`.
      Files: `src/cleaning/context.py`, `tests/unit/cleaning/test_context.py`.
      Rules:
      - Field `donors_` (alias `donors`, default `{}`): key → frozen `DonorFrame(frame: pl.DataFrame, sha256: dict[int, str])`; read-only property `donors`; `from_config(..., donors=None)`. `cleaning/` never sees a path.
      - `compute_hash()` adds `"donors": {key: sha256 sorted by year}`, never the rows; a context without donors hashes exactly as today.
      - `model_dump(mode="json")` serializes donors as sha256 + height.
      Tests: hash with/without donors; one sha256 changed → new hash; no-donor hash unchanged; dump.
      Methodology: unchanged.
      **Done (2026-12-23):** `DonorFrame` and `donors_`; the `donors` hash key is added only when donors exist (no-donor hash pinned); `DonorFrame` dumps as `{sha256, height}` and does not round-trip through `model_validate`. Mutations: donors dropped from hash, unsorted years, dump height 0 — each failed a test.

- [x] **82.2** *(S)* `FunctionStep` functions can report branches and fits.
      Files: `src/cleaning/steps/function_step.py`, `src/cleaning/base.py`, `tests/unit/cleaning/steps/test_function_step.py`.
      Rules:
      - A function may return `FunctionResult(df, warnings=(), branches={}, fits={})` besides `df` and `(df, warnings)`.
      - `branches` → `StepReport.branches_taken`; `fits` → new `StepReport.fits: dict` (default `{}`, JSON-serializable). Fingerprint unchanged (D-18). No new `Step` class (D-31).
      Tests: all three return shapes; a non-DataFrame still raises `TypeError`.
      Methodology: unchanged.
      **Done (2026-12-23):** `FunctionResult` is a frozen dataclass in `function_step.py`; `StepReport.fits` is its last field and survives the runner's `asdict` + `json.dumps`. Mutations: branches or fits hard-wired to `{}` — each failed a test.

- [x] **82.3** *(M)* Runner: 1976+ first, donors, missing/stale error, `--with-donors`, `_PRE1976_FITS.json`.
      Files: `src/pipelines/cps_silver_pipeline.py`, `src/jobs/clean_cps_silver.py`, `orchestration/assets/cps.py` (metadata only), `tests/unit/pipelines/test_cps_silver_pipeline.py`.
      Rules:
      - Years ≥ 1976 are applied first with the donor-free context; years < 1976 after, with `donors["cps_1976_78"]` read from `out_dir/{1976,1977,1978}.parquet` (columns `DONOR_COLUMNS` that exist) and each file's sha256. The donor context is built only when a pre-1976 year is requested.
      - Before any pre-1976 apply, each of 1976–78 is checked (D-56): "missing" (no silver file or no report entry) or "stale" (`pipeline_hash`, donor-free `context_hash` or `bronze_sha256` differs). Failure raises `ValueError` listing each year, its reason and `uv run python -m src.jobs.clean_cps_silver --year <N> --with-donors`. Donors built earlier in the same run pass.
      - `--with-donors` (`with_donors: bool = False`) adds 1976–78 to the years built.
      - Pre-1976 report entries carry the donor context's `context_hash` (D-38); `CpsSilverResult.pre1976_context_hash`. Step `fits` move out of `_RUN_REPORT.json` into `out_dir/_PRE1976_FITS.json`: `{years: {"1970": {context_hash, pipeline_hash, donors_sha256, steps: {name: fits}}}}`, written after that year's Parquet.
      Tests: build order and donors in context; missing; stale per hash; `with_donors=True`; fits file; existing fixture runs unchanged.
      Methodology: unchanged.
      **Done (2026-12-23):** both contexts built through `from_config`; donors built earlier in the run pass via the in-memory report; stale reasons name the differing hashes (a missing donor bronze counts as `bronze_sha256`); `fits` stripped from every year's run-report steps, `_PRE1976_FITS.json` keeps only steps with fits; Dagster asset unchanged. Mutations: no bronze_sha256 check, donor-free context for pre-1976, ascending year order — each failed a test.

- [x] **82.4** *(S)* `nilf` flag.
      Files: `config/cleaning/cps/pipeline.yaml`, `src/schemas/silver/cps_silver.py`, `tests/unit/pipelines/test_cps_silver_pipeline.py`.
      Rules: `MembershipFlag` on `EMPSTAT` → `nilf`: True 30–36, False 1, 10, 12, 20, 21, 22, null 0, other codes False with a warning (D-53, D-56, D-44); after `full_year`; `EMPSTAT` in `known_input_columns`; schema field `nilf: bool | None` (dropping NILF rows is a gold decision).
      Tests: EMPSTAT 10, 36, 0, 22 by hand.
      Methodology: updated: `config/cleaning/cps/pipeline.yaml`, `src/schemas/silver/cps_silver.py` (D-53, D-56).
      **Done (2026-12-23):** `MembershipFlag` already sends unlisted codes to False with a warning; `absent_column` stays `error` (EMPSTAT is in every bronze year). Fixtures running the production YAML gained `EMPSTAT` 10. Mutation: 36 dropped from `true_values` — the nilf test failed.

- [x] **82.5** *(M)* `bridge_weeks_aa_cell_means` replaces `bridge_weeks_pre_1976`.
      Files: `src/cleaning/pre1976.py` (new), `src/cleaning/custom_functions.py` (re-export), `config/cleaning/cps/pipeline.yaml`, `src/schemas/silver/cps_silver.py`, tests (`test_pre1976.py`, `test_custom_functions.py`, `test_cps_silver_pipeline.py`).
      Rules:
      - `bridge_weeks_aa_cell_means(df, context, *, donor_key, first_observed_year)`. Donors: `weeks_worked` 1–52, non-null `sex`, `race3`, `WKSWORK2` 1–6.
      - Fit: unweighted mean `weeks_worked` by `sex` × `race3` × `WKSWORK2` code; branch `donor_bracket_mismatch` counts donors outside 1–13/14–26/27–39/40–47/48–49/50–52 for their code (D-56).
      - Apply for `survey_year` < `first_observed_year`: `WKSWORK2` 1–6 → cell mean, `_prov_weeks_bridge_imputed` True; 0 → 0; 9/null → null; no cell or null keys → null, branch `no_cell`, warning. Other rows unchanged, flag False; column written in every year.
      - Pre-1976 rows without `context.donors[donor_key]` raise `ValueError`. Fits `{cells: [{sex, race3, WKSWORK2, mean, n}]}` via `FunctionResult`.
      - YAML step `weeks_bridge` after `weeks_worked`; schema description of `weeks_worked` updated.
      Tests: hand-worked cell means; 0/9/no-cell; 1976+ passthrough; no donors raises; runner end to end on a synthetic 1970 row.
      Methodology: updated: `config/cleaning/cps/pipeline.yaml`, `src/schemas/silver/cps_silver.py` (D-53, D-56).
      **Done (2026-12-23):** `_prov_weeks_bridge_imputed` is not a schema field (patito rejects a leading underscore); it passes as a `_prov_*` column like the others. The flag is True only where a mean was assigned; a frame with no pre-1976 rows returns early and needs no donors. No step moved. Fingerprint resolves to `pre1976.py`. Mutations: donor filter, 0 → 0, flag without a mean, mean → median (fixture changed to 14, 14, 20 to catch it), broken passthrough — each failed a test.

- [x] **82.6** *(L)* `impute_hours_aa_regression`.
      Files: `src/cleaning/pre1976.py`, `src/cleaning/custom_functions.py`, `config/cleaning/cps/pipeline.yaml`, `src/schemas/silver/cps_silver.py`, tests (`test_pre1976.py`, `test_cps_silver_pipeline.py`).
      Rules:
      - Internal brackets from `AHRSWORKT` (D-56: 999 → 0, 99 in 60+, other > 99 → null with warning), then `nilf` True → 0 hours (`clean7678km.do:54`). Dummies `hours0` (0), `hours29` (15–29), `hours34`, `hours39`, `hours40` (40), `hours48` (41–48), `hours59` (49–59), `hours60` (≥ 60); base 1–14; `fulltime` = `full_time_self`; interactions `hoursNN_fulltime`, `NILF`, `NILF_fulltime`.
      - Weighted OLS of `usual_hours` by `weight` per `sex` × `race3` (`clean7678km.do:190-234`), donors as 82.5 plus non-null `usual_hours`, weight > 0, no null inputs. Regressor order hours0..hours60, hours0_fulltime..hours60_fulltime, fulltime, NILF, NILF_fulltime; constant kept; a term that does not raise the rank gets 0 and a warning naming cell and term, never raises.
      - No NILF-men double constant (D-57): the same formula for both sexes.
      - Apply to `survey_year` < 1976 with `WKSWORK2` 1–6: prediction, clipped to [1, 98] (D-56, branch `clipped`), `_prov_hours_bridge_imputed` True. Null input → null, branch `missing_input`; no donor cell → null + warning. Other rows unchanged, flag False in every year. Missing donors with pre-1976 rows raise.
      - Fits `{cells: [{sex, race3, n, coefficients, omitted}]}`. numpy for OLS.
      - YAML: `full_time_self` before the bridge; `hours_bridge` after `hours_topcode`, before `full_time`; `AHRSWORKT` in `known_input_columns`. Schema `usual_hours` description updated.
      Tests: one donor per design cell → predictions equal weighted cell means for both sexes; zero-variance and collinear terms; clipping; `WKSWORK2` 0 not imputed; runner end to end with bridged weeks and hours.
      Methodology: updated: `config/cleaning/cps/pipeline.yaml`, `src/schemas/silver/cps_silver.py` (D-53, D-56, D-57).
      **Done (2026-12-23):** `nilf` and `full_time_self` moved before `hours_topcode`/`hours_bridge`. `nilf` True gives 0 hours even with a null or invalid `AHRSWORKT`; a null `nilf` is a missing input. Omission: sequential `matrix_rank` test per term, coefficient 0 and one warning per term. A cell with no complete donor is `no_cell`. Mutations: 999 not hours0, nilf not forcing 0, no clip, rank check always keeping, unweighted OLS — each failed a test.

- [x] **82.7** *(S)* `full_time` option through `BandFlag.null_where`.
      Files: `src/cleaning/steps/band_flag.py`, `config/cleaning/cps/pipeline.yaml`, `src/schemas/silver/cps_silver.py`, `tests/unit/cleaning/steps/test_band_flag.py`, `tests/unit/pipelines/test_cps_silver_pipeline.py`.
      Rules: optional `null_where: str | None` joins `required_columns`; flag null where that column is True (null there does not null the flag); branch `nulled`. YAML `full_time` gets `null_where: _prov_hours_bridge_imputed` (option `aa`, default, D-53); omitting it is `imputed_threshold`, named in a YAML comment. Schema `full_time` description updated.
      Tests: `nulled` count by hand; a 1970 imputed row has null `full_time`, `full_time_self` kept.
      Methodology: updated: `config/cleaning/cps/pipeline.yaml`, `src/schemas/silver/cps_silver.py` (D-53, D-49).
      **Done (2026-12-23):** the `nulled` branch appears only when `null_where` is set and counts rows with a non-null source; the fingerprint covers it through `vars(self)`. Mutations: `| nulled` dropped from the null condition, `null_where` removed from YAML — each failed a test.

- [x] **82.8** *(S)* dbt staging columns.
      Files: `dbt/models/staging/stg_cps_asec.sql`, `dbt/models/staging/_stg__models.yml`.
      Rules: select `nilf`, `_prov_weeks_bridge_imputed`, `_prov_hours_bridge_imputed`, `empstat`, `ahrsworkt`, `fullpart`, lowercase, unquoted (D-37); documented in the yml.
      Tests: `dbt parse` via gate.
      Methodology: unchanged.
      **Done (2026-12-23):** source codes selected under their bronze names (no collision, D-36), unchecked on real data; the bridge flags are documented as False outside imputation, never null. `dbt parse` passes; no hand mutation (no rule in code).

- [x] **82.R** *(M)* Review fixes of phase EP-82.
      Files: `config/cleaning/cps/pipeline.yaml`, `src/cleaning/pre1976.py`, `src/cleaning/steps/function_step.py`, `src/pipelines/cps_silver_pipeline.py`, tests.
      Rules: round 1 (Sonnet): NILF rows imputed whatever `AHRSWORKT` (D-58, pinned); hour-bin edges pinned; `donor_bracket_mismatch` boundary donors; `full_time_self` `absent_column: error` (D-58) and comment; three return shapes documented; donors read with all `DONOR_COLUMNS`; dead checks removed; one rebuild command for the list.
      Tests updated: `test_pre1976.py` (`test_hour_bins_edges`, `test_nilf_with_null_ahrsworkt_is_imputed_with_zero_hours`, weeks donors with boundary rows, omitted-term set), `test_pipeline_integration.py`, `test_cps_silver_pipeline.py`, `test_clean_cps_silver.py` (FULLPART in fixtures; the 1975 labour-supply row now has imputed hours 40).
      Methodology: updated: `config/cleaning/cps/pipeline.yaml` (D-58).
      **Done (2026-12-23):** mutations: hours29 edge (15→14), bracket 4 (47→48), nilf branch requiring a non-null `AHRSWORKT` — each failed a test.
      Round 2 (Opus): D-58 donor side pinned (`n` [9, 8]); `test_production_pipeline_without_fullpart_raises`; hours0/base edge (targets 0, 1); stale comment, unused donor FULLPART, FunctionStep docstring; the rebuild command names the requested pre-1976 years. Mutations: donor filter requiring `AHRSWORKT`, `hours0` (0, 1), `absent_column: "null"`, fixed `--year 1976` — each failed a test.
      Round 3 (Sonnet, cheap-fix only): the NILF null-`AHRSWORKT` donor moves the cell mean (16.0); a NILF row with `AHRSWORKT` 150 is imputed and kept out of the above-99 warning. Mutation: dropping the `~nilf` exclusion in `_invalid_codes` — the test failed.
