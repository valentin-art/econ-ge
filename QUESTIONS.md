# Open questions

Questions only the user decides, grouped by phase (`## Phase EP-n`, questions `Q-n`). An
answer becomes a `DECISIONS.md` entry, its rule goes to `ARCHITECTURE.md`, and the question
is removed from here. Numbers are never reused.

## Unassigned

Seeded on 2026-12-23 from `docs/cleaning_known_issues.md` and
`docs/harmonization_cleaning_plan.md`. A phase that touches one of these moves it under
its own heading.

### Q-5. Where does the OCC → task-quadrant crosswalk come from?

Occupation mapping is blocked: the legacy `occ1990dd-recode.csv` (AA2011) is not in the
repo and the `adjust_occ19{60,70,80,90}_occ1990dd.do` bridge files are empty. Options: the
Dorn `occ1990dd` crosswalk, a DOT/O*NET task-index table, or another source the user names.
No recommendation without the user's research choice.

### Q-10. How should silver column descriptions follow the method that produced them?

`cps_silver.py`, dbt yml and `pipeline.yaml` comments fix one method per column (e.g. the
`pexp` formula), and the schema requires every column, so another option or a skipped step
gives a wrong description or a failed validation. Phase draft «Configurable silver contract».

### Q-9. Should `RACE` 999 ("Blank") be missing or "other"?

D-55 makes it missing for now (null `race3`, hence null `educ_years` and `pexp`). aa_clean's
`_race` puts every non-white, non-black code into 3, which would keep these rows. Needs a
real-data count of 999 by year before deciding.

### Q-7. Does the topcode multiplier apply to IPUMS `INCWAGE`?

`docs/harmonization_cleaning_plan.md` gap #1 keeps the multiplier off by default, for fear of
treating IPUMS-adjusted top codes twice, while `config/cleaning/cps/topcode/wage.yaml` applies
1.5 (aa_clean bands). Which one holds for the IPUMS extract?

- A: off for IPUMS `INCWAGE`, as gap #1 says.
- B: 1.5 on, as aa_clean does for the original CPS files.

No recommendation before IPUMS's `INCWAGE` top-code documentation is checked year by year.
