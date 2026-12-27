# Open questions

Questions only the user decides, grouped by phase (`## Phase EP-n`, questions `Q-n`). An
answer becomes a `DECISIONS.md` entry, its rule goes to `ARCHITECTURE.md`, and the question
is removed from here. Numbers are never reused.

## Unassigned

Seeded on 2026-12-23 from `docs/cleaning_known_issues.md` and
`docs/harmonization_cleaning_plan.md`. A phase that touches one of these moves it under
its own heading.

### Q-9. Should `RACE` 999 ("Blank") be missing or "other"?

D-55 makes it missing for now (null `race3`, hence null `educ_years` and `pexp`). aa_clean's
`_race` puts every non-white, non-black code into 3, which would keep these rows. Needs a
real-data count of 999 by year before deciding.
