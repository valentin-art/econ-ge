# Backlog

Ideas outside phases. They become a phase or a ticket when they are needed.

## Testing and provenance

- **Golden data fixtures.** Small frozen bronze → silver samples per source, with expected
  outputs worked out by hand from the rule (or from `aa_clean/`). Add them to `WATCHED` in
  `.claude/scripts/diff_check.py`. The strongest protection for cleaning results. Best right
  after the CPS silver end-to-end phase, when a real CPS path exists.
- **Mutation testing** (D-13). Port meal-planner's `mutate.sh`, `mutant_noise.py` and the
  mutmut setup; add the mutation step back into `/run-phase` and `test-writer`. Best after
  the golden fixtures.
- **Methodology hash in phase reports.** Record `CleaningContext.compute_hash()` before and
  after a phase in `docs/reports/EP-n.md`, so methodology drift is visible. Depends on Q-2.

## Agent workflow

- **`/run-ticket` light mode** for a one-off fix outside a phase: developer → gate → reviewer,
  on its own EP branch.
- **Economist reviewer.** An optional second reviewer (opus) for phases that change
  estimation or calibration; it checks the economics against `DECISIONS.md`, not the code.
- **Measure the setup.** Run one real ticket through `/run-phase` and compare tokens and time
  with `anthropic-skills:skill-creator` before and after a change to the agents.

- **Type errors of the repository.** Pyright found 110 in `src/` and `tests/` when it entered the gate (EP-89), which fails only on new ones. `orchestration/` is not checked.

## Code

- **BEA silver revisit (D-24).** At the model specification, decide whether the BEA panel's grain change and bronze trim move to gold, ending the BEA exception.
- **Base year of `y_real`.** The schema of the BEA panel says "ref-year prices", but `y_real` is the published chained-dollar series; `capital_deepening` divides 1990 dollars by it. Correct the description, or rescale `y_real`.
- **NBER CPS validation (D-25, D-106).** Use the NBER CPS bronze only to cross-check the IPUMS CPS silver (counts, weighted means per year); the order of checks is decided later.
- **Notebook → `src/` extraction** for logic that still lives only in `notebooks/`.
- **Module-level `assert`s** in `src/harmonization/cps_tables.py` vanish under `python -O`;
  covered by tests, low priority (the module stays, D-17).
- **Misleading IPUMS log under `force`.** `extract_incremental(force=True, samples=[])`
  submits nothing, as it should, but reports it as "already covered"; the wording misleads.
- **Silver years removed from `extract.yaml`.** A removed year stays in `silver/<name>/`, and in the KM marts for `cps`, with no warning (EP-88). Remove or report such years, so that no unneeded data is kept.
- **2014 ASEC weights in a new research.** `ASECWT` counts the 2014 population twice, and a config without `split_sample_weight` (D-71) gets doubled weights unnoticed (EP-88). Decide: add the step automatically, or warn or fail when 2014 is requested without it.
- **Comments on the scope of the BEA series.** `src/config/sources.py:87-88` and
  `src/transforms/bea/output_value.py:3-5` say that output, capital income and the stock cover the same
  sector, and `src/parsers/bea/asset_dim.py:18` leaves communication structures out of the IT group. The code
  does otherwise; `docs/methodology/bea-capital.md` describes it (EP-93).
- **Unknown relation code in the PSID.** A relation code that no list in `panel.yaml` names silently gives the role `other` (EP-99).
  D-160 suggests a warning, but that needs the list of all valid codes per wave.
- **Wild codes of PSID self-employment.** `add_self_employment` does not read `labor.wild_codes`. The one known wild code, 4 in 1997, is missing
  anyway; a wild code of 1 to 3 would stay in silver (EP-100).

## Education

- **`QEDUC` allocation flag.** An `AllocationFlag` for allocated education (D-46).

## Labour supply

- **Null-weight warning as a report branch.** `DerivedWeightsStep` warns "N rows have null `wgt_hrs`" every year: about a quarter of the rows did not work (`UHRSWORKLY` 999 → null `usual_hours`). Move the count to `branches_taken` and keep the warning for unexpected nulls only (EP-81 review).
- **Interval midpoints for pre-1976 weeks.** An option for `WKSWORK2` intervals at the midpoints 7/20/33/43.5/48.5/51, next to aa_clean's 1976–78 cell means (EP-81 planning; EP-82 builds the cell means).
- **Check the `AHRSWORKT` coding on real data.** Count `AHRSWORKT` by year; a spike of 99 and few 999 in 1964–67 would argue for aa_clean's 99 → 0 there (D-56).
- **Check null hours inputs on real data.** Count pre-1976 rows not imputed for a null `full_time_self`/`nilf`/`AHRSWORKT` (branch `missing_input`, D-56).
- **`impute_hours_cell_means` option.** Not built: equal to the regression without the NILF-men quirk except in empty cells (D-57).
- **PSID hours of the other family members.** Annual hours of adult children, parents and other relatives are in the individual file for the waves 1968–1993, by its labels (ER30013 to ER30823). To analyse in the phase "PSID weeks and weekly hours before 1994": how the literature treats these persons; in the codebook of each wave, what zero means, who was asked and how, and the accuracy codes; whether any source exists from 1994. Result: an option of `pipeline.yaml` for whom hours are counted (D-173).

## Wages

- **`INCWAGE` of 99,900 in 1962–64.** The `cps` threshold is 90,000 and only an equal value is a hit, so 99,900
  would stay as it is. Count such values in the data (EP-93).

## Occupations

Context and measurements: `plans/occupation-mapping.md`, section 8 (local, not in git).

- **Correction of occupational mobility for coding errors.** Between two March surveys 35–47% of
  workers change `occ1990dd`, also where the classification stays the same, against 6–11% within one
  interview. A probability that a move is real, in a column of its own; the harmonized occupation
  is not rewritten. Risk: a prior against mobility raises the moving costs of the model by
  construction, so results are shown with and without it. When mobility is estimated.
- **Industry as evidence of a real move.** Needs an extract with the current industry (`IND`); bronze
  has only `INDLY`. The industry codes change over time too and need their own harmonization. With
  the correction above.
- **Calibration of the correction on PSID, NLSY79 and SIPP**, where a change of employer is seen. NLSY79
  follows one generation, so its error rates may not hold for all workers. After PSID enters.
- **Correction of the 1983 break** with the double-coded sample of Census Technical Paper 59 (D-113),
  if the break disturbs calibration.
- **Floor of RTI from the 1980 Census**, as in Autor and Dorn (2013), instead of CPS 1980 (D-125). When
  the Census enters the project.
- **Allocated occupations.** `QOCC` and `QOCCLY` mark occupations filled in by the Census Bureau; the
  extract does not request them (EP-93).

## Gold

- **Interface for the CPS mart settings.** Today they are `vars` in `dbt/dbt_project.yml` (D-68), changed in the file or with `dbt build --vars`. Give the user a convenient way to choose them (a small settings file with allowed values, a CLI or a form) and keep the results of different settings apart: today a new run overwrites the same marts. After the first model runs.
- **Flags that need a mean over several years or over a chosen sample.** For example "wage above the period mean". Prepared in gold in SQL for now (D-102). Decide how to handle such cases and whether they can be simpler: two passes over silver, as with the 1976-78 donors, or a ready pattern in gold. When a model needs one.
- **Does gold stay on dbt?** Kept for EP-89 (D-103), decided later. Signs for leaving it: automatic runs from gold to the model; several variants of the same tables side by side; most tables come from YAML; the generator needs more of dbt than a SELECT, a source and simple tests; a statistic DuckDB SQL cannot express; the dbt and root environments need different DuckDB versions. What would have to be rebuilt: about 130 data tests, the stop on a failed one, column comments, lineage in Dagster. Roughly 4-6 tickets if the SQL is kept.
- **Share of a yes/no column.** `mean` of a Boolean column, for example the share of insured people, fails the build: DuckDB does not multiply a weight by a Boolean (EP-89). Decide whether the generated SQL casts it. A likely first need of a non-income research.
- **Medians and percentiles in YAML tables.** They need the individual records, so they belong to gold (D-102); the YAML has only means and totals (EP-89). When a model needs one.
- **NaN in silver.** NaN is not null, so one NaN in a value or a weight makes the mean of its cell NaN, in the SQL marts too (EP-89). Better refused by the silver schema than dropped in gold.
- **Silver read without a staging view.** A mart that calls `source()` directly leaves no silver in the model manifest, with no error; an intermediate model that is a table or ephemeral is refused by the export (D-105). None exists; fix with the first one.
- **Lineage of a new research in Dagster.** The generated source has no `dagster.asset_key`, so its silver folder is not linked to the asset that writes it (EP-89).
- **CPI deflator table.** Rebuild `cpi.yaml` for income years 1961–2024 from one CPI-U vintage (D-60) and set `uncovered_years: error`; no mart reads it yet (D-65).

## Models

- Dagster fine-tuning: automatic model runs when their marts change, instead of the manual order
  dbt build → model → read-back (D-78).
- MLflow for the history of model runs, which overwrite their folder today (D-76).
