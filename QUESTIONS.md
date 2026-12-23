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

### Q-7. Does the topcode multiplier apply to IPUMS `INCWAGE`?

`docs/harmonization_cleaning_plan.md` gap #1 keeps the multiplier off by default, for fear of
treating IPUMS-adjusted top codes twice, while `config/cleaning/cps/topcode/wage.yaml` applies
1.5 (aa_clean bands). Which one holds for the IPUMS extract?

- A: off for IPUMS `INCWAGE`, as gap #1 says.
- B: 1.5 on, as aa_clean does for the original CPS files.

No recommendation before IPUMS's `INCWAGE` top-code documentation is checked year by year.

### Q-8. Which method bridges pre-1976 interval weeks worked?

The doc's rule assigns interval midpoints (7/20/33/43.5/48.5/51); the code
(`custom_functions.py:bridge_weeks_pre_1976`) fits cell means from 1976–78 (aa_clean
`clean7678km.do`, `clean6275km.do`). Which method is the project's?

- A: interval midpoints, the doc's rule.
- B: cell means fit from 1976–78, as aa_clean and the code do.

Recommendation: B (ported from aa_clean and tested; a fit from the data is allowed for a
structural fact about the source).
