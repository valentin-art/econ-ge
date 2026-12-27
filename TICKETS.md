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

## Phase EP-90 — Topcodes and labour-supply methodology

Commit prefix: `EP-90`. Decisions: D-107 to D-110 (top values, Pareto tail, thresholds, settings);
D-92, D-96, D-97 (one config per research, shared bronze), D-100, D-105 (gold from YAML, manifest).
`cps` keeps its numbers and its context and pipeline hashes. Order: 90.1, then the user downloads
`HSEQ`; meanwhile 90.2–90.6 and 90.8; then 90.7 and 90.9.
90.10 can be done at any point.

- [x] **90.0** Phase plan, decisions and tickets.
- [x] **90.1** *(M)* The `inequality` config: a copy of `cps` with four more variables.
      Files: config/cleaning/inequality/{extract,pipeline,source_profile}.yaml,
      config/cleaning/inequality/{topcode,deflators,allocation}/*.yaml,
      tests/unit/extractors/test_ipums_request.py, tests/unit/cleaning/test_inequality_config.py
      Rules:
      - extract.yaml: samples and variables of cps plus HSEQ, LINENO, OCC90LY, OCC10LY (41 in all);
        cps/extract.yaml unchanged.
      - pipeline.yaml: `name: inequality`, otherwise the steps of cps.
      - The parity test compares step fingerprints, deflators and allocation with cps; its list of
        allowed differences is empty here, and later tickets add names to it.
      Tests: the request; parity; the pipeline and context build and validate.
      Methodology: updated: config/cleaning/inequality/** (new; D-92, D-96)
      **Done (2026-12-27):** 795 lines, over the limit, approved as a plain copy. The parity test
      names a difference `step/<name>`, `deflators/<key>` or `allocation/<key>` and compares the set
      exactly, so a stale entry fails too; a third test pins the step order. It does not cover
      topcode/*.yaml and source_profile.yaml. The extract plan is 64 samples, each only adding the
      four variables, so `ipums_bronze parse` takes it before 90.7 widens the column contract.
      Mutations: HSEQ removed from extract.yaml failed the request test; a changed `min_value` in
      pipeline.yaml failed the parity test.
- [x] **90.2** *(M)* Census swap values from the zip to bronze.
      Files: src/parsers/cps/swap_values.py, src/pipelines/cps_swap_pipeline.py,
      src/jobs/parse_cps_swap.py, tests/unit/parsers/, tests/unit/pipelines/
      Rules:
      - `exswap{year}.sas7bdat`, 1994-2010, of
        `asec-incometopcodes-swappingmethod-corrected-110514.zip` in `cps_raw_dir("supplementals")`
        -> `cps_bronze_dir("swap")/{year}.parquet`: survey_year, h_seq, pppos (Int64), source
        (`incsrc`, stripped, lowercase), value (Float64). All rows and sources kept, also below T.
      - In the files h_seq is a float, pppos and asecyr are strings; a value that is not a whole
        number in one of the three raises ValueError.
      - ValueError if `asecyr` differs from the file name, a key is null, or
        (h_seq, pppos, source) repeats.
      - A missing zip fails with its expected path; no network.
      Tests: the tidy function on synthetic frames; the SAS reader replaced by a stub.
      Methodology: unchanged
      **Done (2026-12-27):** 149 src lines. A year without exactly one member in the zip raises
      ValueError; a blank `incsrc` is a null key; a null value is kept. Years are written one at a
      time, so a bad later year leaves the earlier files. Checked on the real archive with the
      output outside `data/`: 17 years, no null values, `ern_val` 1184 (1994), 1361 (1995), 460
      (1996). Mutations, each failing a test: the whole-number, asecyr, null-key and repeated-key
      checks disabled; the years widened to 1988.
- [x] **90.3** *(M)* Thresholds, hit flag and method for every survey year in `inequality`.
      Files: src/cleaning/context.py, src/cleaning/steps/topcode_adjuster.py,
      src/cleaning/functions/top_values.py, config/cleaning/inequality/pipeline.yaml,
      config/cleaning/inequality/topcode/{wage,wage_longest_job,wage_other}.yaml, tests
      Rules:
      - `match_mode: gt` (value > T). With multiplier 1.0 the value is kept (D-64). Counted with
        `gte_match`.
      - multiplier 1.0, `uncovered_years: error`, `thresholds:` bands in survey years (D-109):
        wage (gte): 1962-67 99999, 1968-81 50000 (1968-75 departs from IPUMS, noted in the YAML),
        1982-84 75000, 1985-87 99999;
        wage_longest_job: gte 1988-95 99999; gt 1996-2002 150000, 2003-10 200000; gte 2011-14
        250000, 2015 280000, 2016-18 300000, 2019 310000, 2020 360000, 2021 350000,
        2022-23 400000, 2024 415000, 2025 458000;
        wage_other: gte 1988-95 99999; gt 1996-2002 25000, 2003-10 35000; gte 2011 47000,
        2012-13 50000, 2014 46000, 2015 56000, 2016-17 55000, 2018 56000, 2019 60000, 2020 70000,
        2021 65000, 2022 75000, 2023 83991, 2024 85000, 2025 90000.
      - Steps `{step}_mark` (function `mark_topcode`, params topcode_key, topcode_step) follow the
        adjusters wage_topcode, longest_job_topcode and other_wage_topcode, and write
        `_prov_{step}_threshold` (Float64, null where the hit flag is null) and
        `_prov_{step}_method` (String, 'delivered' for a hit, else null).
      - The step `wage_rate_topcode` is removed: with multiplier 1.0 it would cap at T / 1400.
      Tests: a value equal to T in 1995, 1996, 2010, 2011; 99900 in 1965 is no hit; every year
      1962-2025 is covered; null and missing codes; the cps context and pipeline hashes are the
      same as before the ticket (compared by hand, reported).
      Methodology: updated: config/cleaning/inequality/pipeline.yaml,
      config/cleaning/inequality/topcode/* (D-109)
      **Done (2026-12-27):** 272 src lines. The cps hashes are the same before and after: context
      5a0fd7c3df0f..., pipeline db83a9e3e474.... From 1988 the combined flag
      `_prov_wage_topcode_hit` has no threshold or method of its own; the component columns carry
      them. The silver of `inequality` has no `_prov_wage_rate_topcode_wk` / `_hr`, which 90.8 and
      90.9 must allow for. Mutations, each failing a test: `gt` matched as `>=`; the multiplier
      left out for `gt`; the threshold kept where the flag is null; the method set for rows without
      a hit; 1968-81 set to 99999.
- [x] **90.4** *(S)* The hourly cap of `inequality` as a setting, off by default.
      Files: src/cleaning/functions/top_values.py, config/cleaning/inequality/pipeline.yaml, tests
      Rules:
      - Step `hourly_cap` after `wage_rates` (function `hourly_wage_cap`): `cap: none | topcode`,
        `multiplier: 1.5`, `last_year: 2009`,
        `topcode_key_groups: [[wage], [wage_longest_job, wage_other]]`, `deflator_column`.
        Another value of `cap` raises ValueError.
      - `none` (default): the wages are unchanged.
      - `topcode`: to survey year `last_year`, wage_nom_hr above T x multiplier / 1400 becomes that
        limit and wage_real_hr is recomputed (D-62); T is the sum over the key group covering the
        year, from this research's thresholds. The weekly wage is never capped.
      - `_prov_hourly_cap` (Boolean): True where capped, null where the hourly wage is null.
      Tests: both values; an unknown one; 2009 and 2010; the sum of two thresholds from 1988; with
      equal thresholds the result equals `wage_rate_topcode` with multiplier 1.5.
      Methodology: updated: config/cleaning/inequality/pipeline.yaml (D-110)
      **Done (2026-12-27):** 66 src lines; the cps hashes are unchanged. The limit comes from
      `wages._year_limit`, so a change there does not move the fingerprint of `hourly_cap`, and its
      errors name `wage_rate_topcode`. A year to be capped without a threshold raises; an unknown
      `cap` raises when the step runs. Mutations, each failing a test: an unknown value accepted;
      the cap applied under `none`; 2009 left out; the multiplier dropped; `>` as `>=`; the flag
      not null without a wage; the real wage not recomputed.
- [x] **90.5** *(M)* The Pareto tail, on `INCWAGE` to survey year 1987.
      Files: src/cleaning/functions/top_values.py, src/pipelines/cps_silver_pipeline.py,
      config/cleaning/inequality/pipeline.yaml, tests
      Rules:
      - Step `pareto_tail` (function `pareto_top_values`), before `wage_annual_from_components`:
        `value: draw | mean | mean_log` (default draw), `quantile: 0.90`, `seed`, `tails: [...]`.
        First tail: topcode_step wage_topcode, column wage_annual_nom, fit_flag wage_worker,
        1962-1987.
      - alpha = sum(w, uncensored) / [sum(w ln(x/lo), uncensored) + ln(T/lo) sum(w, censored)] over
        rows of the fit population with x >= lo; hits are the censored rows and count as T; w is
        `weight`; lo is the smallest positive value at which the cumulative weight share reaches
        `quantile`. Allocated rows are included.
      - Every hit whose method is 'delivered' and whose year is in the tail gets, by `value`,
        T U^(-1/alpha), T alpha/(alpha-1) or T e^(1/alpha), and the method 'pareto'. U is in (0, 1),
        from hashlib.blake2b over seed, survey year, SERIAL, PERNUM and topcode_step. Source columns
        and rows without a hit are unchanged.
      - No row to replace: no fit and no error (1962-67). Otherwise ValueError, naming year and
        tail, if lo >= T or alpha <= 1.
      - alpha, lo, T, n and the number replaced go to `fits`: from 1976 into the year's record in
        `_RUN_REPORT.json`, before 1976 into `_PRE1976_FITS.json` as now. cps reports are unchanged.
      Tests: alpha recovered on synthetic censored Pareto data; the three values; row order and
      extra rows do not change a draw; a year without hits; both errors.
      Methodology: updated: config/cleaning/inequality/pipeline.yaml (D-108)
      **Done (2026-12-27):** 202 src lines; the cps hashes are unchanged. Every delivered hit of the
      tail's years is replaced, also of people who are not wage workers; `fit_flag` only selects the
      rows of the fit. A null weight leaves a row out of the fit. A run report record keeps
      `fits` from 1976, which changed one assertion of test_pre1976_fits_go_to_their_own_file (its donor years 1976-78 now have them). Checked on
      real data, 1962-87, output outside `data/`: no hit to 1967; alpha 3.28-3.95; 1981 mean/T 1.36
      (Census 1.33); every draw above T; the row counts of cps. Mutations, each failing a test: the
      censored term dropped; lo without weights; PERNUM out of the key; the method not required;
      `fits` not kept from 1976.
- [x] **90.6** *(S)* Pareto tails of the 1988-93 components, self-employed on their own.
      Files: src/cleaning/functions/top_values.py, config/cleaning/inequality/pipeline.yaml, tests
      Rules:
      - Two tails of longest_job_topcode, column earn_longest_job_nom, 1988-1993, split by
        `wage_srcearn_codes: [1]`: `srcearn: wage` (fit_flag wage_worker) and `srcearn: not_wage`
        (any other or null SRCEARN; fit on its positive values, so losses and zeros stay out). Each
        has its own alpha per year.
      - The tail of other_wage_topcode, column wage_other_nom, 1988-1993, has no fit: `alpha_from`
        names the `srcearn: wage` tail of the same year, which is then fitted even if it has no
        row to replace.
      - The settings `value`, `quantile` and `seed` are those of the step.
      - A null SRCEARN counts as not a wage code, as in `wage_annual_from_components`.
      Tests: two groups with different alphas; negative earnings; a year with a hit only in
      OINCWAGE; 1988, 1993 and 1994; an `alpha_from` that names no tail.
      Methodology: updated: config/cleaning/inequality/pipeline.yaml (D-108)
      **Done (2026-12-27):** each tail has a unique `name`, which its `fits` record carries; a borrowed
      alpha has null `lo` and `n`. All tails are fitted before any value is replaced. Beyond the
      rules, a delivered hit in a tail's years that no tail of its step took raises, so a split with
      one group missing fails. On the data of 1988-1993 the wage earners' alpha is 3.02-3.42 (mean/T
      1.41-1.50; Census 1.48-1.51) and the others' 1.97-2.21; OINCWAGE has 2, 0, 5, 0, 4 and 2 hits.
      The files of 1962-1987 equal those of 90.5, and 1994 keeps its delivered values. Hand
      mutations, each caught: a null SRCEARN dropped; `alpha_from` ignored; fit_flag not applied; the
      year range not applied; the check for left-over hits removed.
- [x] **90.7** *(M)* Census swap values for 1994-2010, with Pareto for the rows without one.
      Checked on the download of 2026-12-27 (cps_00039): (HSEQ, PERNUM) is unique in 1994-2010 and
      HSEQ = h_seq with PERNUM + 40 = pppos puts every `ern_val` and `ws_val` row on a person;
      LINENO + 40 does not. Every hit of 1996-2010, 2001 included, gets a value at or above T.
      Without one: 1994 19 of 1207 hits (4 INCLONGJ with no value, 15 OINCWAGE below T), 1995 27 of
      1402 (12 and 15), so 1.6% and 1.9%. `max_unmatched_share: 0.03` (the user, 2026-12-27).
      Files: src/cleaning/functions/top_values.py, src/cleaning/steps/function_step.py,
      src/pipelines/cps_silver_pipeline.py, src/jobs/clean_cps_silver.py, orchestration/assets/cps.py
      (only if the runner's signature requires it), config/cleaning/inequality/pipeline.yaml,
      config/parsing/ipums/cps.yaml, notebooks/pipeline_get_ipums.ipynb (it recomputes the hashes),
      tests
      Rules:
      - A step with `swap_key: census_swap` makes the pipeline load the swap bronze into
        `context.donors`, with its file hashes; the pre-1976 donors are merged with it, not put in
        its place. Without such a step nothing is loaded or hashed (cps). Missing swap bronze fails
        with the command that builds it.
      - Step `census_swap` (function `swap_top_values`), before `pareto_tail`, 1994-2010: a hit takes
        `value` of `ern_val` (earn_longest_job_nom, any SRCEARN) or `ws_val` (wage_other_nom), joined
        on HSEQ = h_seq and PERNUM + 40 = pppos; method 'swap'. A row without a hit is never
        changed. A swap value equal to T is used; one below T counts as absent.
      - The component tails of `pareto_tail` run to 2010, so an unmatched hit gets the same-year
        tail; no hit to 2010 stays 'delivered'. The hits at or above T remain the censored rows of
        the fit also where swap replaced them.
      - hits, swapped, equal to T, below T and unmatched go to `branches_taken`, per variable.
        ValueError if the year's unmatched share, both variables together, exceeds
        `max_unmatched_share`, which has no default in the code.
      - HSEQ, LINENO, OCC90LY and OCC10LY join the bronze column contract. TOINCWAGE, planned too,
        stays out: the 1989 file lacks it, so `ipums_bronze check` and the notebook would fail.
      Tests: 1993, 1994, 2010, 2011; unmatched, equal to T, below T; the limit; the context hash
      changes with a swap file; cps loads none; a pre-1976 context holds both inputs.
      Methodology: updated: config/cleaning/inequality/pipeline.yaml, config/parsing/ipums/cps.yaml
      (D-107)
      **Done (2026-12-27):** the swap bronze of 1994-2010 is loaded for every year of the research, so
      the 1976-78 donors do not look stale. The counts are per source (`ern_val_*`, `ws_val_*`);
      `unmatched` includes the values below T and a null HSEQ. A repeated swap key, or a repeated
      (HSEQ, PERNUM) among the hits of a year, raises. The Dagster asset is unchanged, since it runs
      cps only. Open: the bronze contract is shared, so a new download of `cps` alone lacks the four
      columns and `ipums_bronze check` reports it. On the data of 1993-2011 every hit of 1996-2010
      takes a swap value at or above T (longest job: mean/T 2.0-2.2); 19 hits of 1994 and 27 of 1995
      take the Pareto tail; 2011 stays delivered; row counts equal cps. Hand mutations, each caught:
      >= T made > T; the share limit doubled; the tails ended at 1993; the donors replaced instead of
      merged; a non-delivered row taken as a hit; the year range ignored; either duplicate check
      removed; a swapped hit fitted at its swap value; missing swap bronze ignored.
- [x] **90.8** *(M)* The wage sample as a macro; `cps` unchanged.
      Files: dbt/macros/cps_wage_sample.sql, dbt/macros/silver_columns_every_year.sql,
      dbt/models/intermediate/int_cps_wage_sample.sql,
      dbt/tests/singular/cps_silver_columns_every_year.sql, dbt/.sqlfluff,
      tests/unit/dbt/{conftest,test_stg_cps_asec}.py
      Rules:
      - `cps_wage_sample(relation, low_wk, low_hr)` holds the present SQL; the cps model calls it
        with ref('stg_cps_asec'), wage_low_wk_km and wage_low_hr_km. `ref()` stays in the model
        file (D-105).
      - The yearly column check becomes a macro with the silver folder as its parameter.
      - render_model expands these two macros without a new dependency.
      Tests: the existing dbt tests pass with unchanged expectations.
      Methodology: unchanged
      **Done (2026-12-27):** two commits, because moved SQL counts twice against the size limit. All
      169 files that `dbt compile` writes equal those from before the ticket, comments and whitespace
      aside. sqlfluff no longer lints the moved SQL, since its hook covers dbt/models/ only. The
      column check lists wage_low_wk_km and wage_low_hr_km; 90.9 adds the $40 columns for
      `inequality`. Hand mutations, each caught: the low-wage column, the relation or the silver
      folder fixed in a macro; race3 taken off the list.
- [x] **90.9** *(M)* Gold tables, Katz-Murphy runs and notebook of `inequality`.
      Files: dbt/models/staging/stg_inequality.sql,
      dbt/models/intermediate/int_inequality_wage_sample.sql, dbt/models/sources.yml,
      dbt/models/{staging/_stg__models,intermediate/_int__models}.yml,
      dbt/tests/singular/inequality_{silver_columns_every_year,tables_cover_silver_years}.sql,
      config/gold/inequality.yaml, dbt/models/generated/*,
      config/models/{katz_murphy_aa,katz_murphy_akk,college_gap}_inequality.yaml,
      notebooks/katz_murphy_inequality.ipynb (gitignored), tests; dbt/dbt_project.yml (protected: the orchestrator adds the variable before the start)
      Rules:
      - int_inequality_wage_sample is the macro over stg_inequality; the cps_* settings apply to it.
      - `inequality_low_wage`: usd_67 (default; wage_low_wk_km, wage_low_hr_km) | usd_40
        (wage_low_wk, wage_low_hr); another value fails the build (D-68).
      - inequality_wage_cells and inequality_labor_supply have the cells and blocks of
        cps_wage_cells_yaml and cps_labor_supply_yaml.
      - Three runs instead of one (the user, 2026-12-27): katz_murphy_aa_inequality,
        katz_murphy_akk_inequality and college_gap_inequality equal the runs of cps except for
        `inputs`.
      - The notebook (the user, 2026-12-27) copies katz_murphy_model.ipynb for these runs and adds a
        section with the coefficients, sigma and the college gap of both researches side by side; it
        only reads the outputs of cps.
      - The column check of `inequality` also covers wage_low_wk and wage_low_hr.
      Tests: on the same rows both sample models give the same flags; both values of the setting and
      a wrong one; the generated files are up to date; the manifest reaches only silver/inequality.
      Methodology: updated: config/gold/inequality.yaml, config/models/*_inequality.yaml
      (D-68, D-100, D-110)
      **Done (2026-12-27):** two commits, 460 src lines in all. A plain `dbt build` leaves
      `inequality` out, since its silver folder may be absent; build it with
      `--select +inequality_wage_cells +inequality_labor_supply`. Dagster runs cps only
      (dbt/dagster_defs.py, orchestration/assets/models.py, dbt/selectors.yml). Hand mutations, each
      caught: usd_67 reading wage_low_wk; the enum cast of the setting removed; the $40 columns taken
      off the column check; max_experience changed in a run; the sample model reading stg_cps_asec.
      Checked on real data, in a copy outside data/: a plain build passes without
      silver/inequality; both notebooks run to the end; the two samples have equal counts and hours;
      cps_wage_cells and cps_labor_supply equal the saved ones, and the model results of cps differ
      by at most 5e-15. The supply coefficients of `inequality` are 0.006-0.021 larger in absolute
      value than those of cps.
- [x] **90.10** *(S)* IPUMS quality flags requested once for the whole extract.
      Added on the user's request (2026-12-27): IPUMS refused an extract, because since 8c0f197 the
      flag is requested per variable, and HSEQ, LINENO, OCC90LY and OCC10LY have none.
      Files: src/extractors/ipums/ipums_api.py, tests/unit/extractors/test_ipums_api.py
      Rules:
      - With `data_quality_flags=True` the request has the extract-level `dataQualityFlags: true`
        and no per-variable flag request; with False it has neither.
      - Flags requested and none delivered: a warning in the log with the requested variables. Not
        an error, since a delta may hold only variables without flags.
      - The comment that IPUMS ignores the request for a variable without a flag is corrected.
      Tests: the exact field name in the built request (ipumspy sends a misspelled one unchecked);
      both values; the warning, and none when a flag arrives or none was requested.
      Methodology: unchanged
      **Done (2026-12-27):** 17 src lines. With False the request carries `dataQualityFlags: false`.
      The warning `ipums_no_quality_flags_delivered` needs a fresh download with a readable
      codebook. Not checked against IPUMS: the next download with flags will show it. Mutations,
      each failing a test: the keyword misspelled; the per-variable request added back; the warning
      without the check of the setting, and without the check of the cache.
- [x] **90.11** *(S)* The encrypted keys leave the repository.
      Added on the user's request (2026-12-27); outside the topic of the phase.
      Files: secrets.enc.env (out of git), .env.example, .gitignore, .secrets.baseline, README.md,
      CLAUDE.md, DECISIONS.md
      Rules: D-111. The agent guard and `diff_check.py` still protect the local file by its name.
      Tests: none, no code changed.
      Methodology: unchanged
      **Done (2026-12-27):** the local file and `.envrc` are unchanged. `main` still tracks the file,
      so a checkout and pull of `main` after the merge delete the local copy; restore it from a
      backup outside the repository.
- [x] **90.R** *(S)* Review fixes of phase EP-90.
      Files: src/cleaning/functions/top_values.py, tests/unit/cleaning/test_top_values.py,
      .env.example, README.md, ARCHITECTURE.md, implementation-plan.md
      Rules:
      - A test pins the years of the four shipped tails, `value: draw` and the 90th percentile.
      - The unreachable check of null keys and bad values in `_tail_hits`, its test and a redundant
        condition in `swap_top_values` are gone.
      - `.env.example` no longer sets an empty `DATA_ROOT`, which made the current folder the data
        folder.
      Tests: test_the_configured_tails_cover_1962_to_2010_with_draws (new);
      test_a_year_after_the_tails_stays (renamed);
      test_a_hit_with_a_null_key_or_a_bad_value_raises (removed).
      Methodology: unchanged
      **Done (2026-12-27):** a null SERIAL or PERNUM on a hit now stops a draw with a TypeError.
      Survey years 1980-82, 1988-90 and 1994-96, rebuilt from real data, equal the earlier build.
      Mutations in pipeline.yaml, each caught: `end_year: 1986`, `value: mean`, `start_year: 1989`.
