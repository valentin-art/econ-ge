# Open questions

Questions only the user decides, grouped by phase (`## Phase EP-n`, questions `Q-n`). An
answer becomes a `DECISIONS.md` entry, its rule goes to `ARCHITECTURE.md`, and the question
is removed from here. Numbers are never reused.

## Phase EP-89

### Q-11. What happens to a row with a null in a cell column of a gold table?

Options: drop it, as the Katz-Murphy ten-year marts do for a null `pexp_bin`; keep it as a cell of
its own; fail the build. Settled with the tickets, after checking what the Katz-Murphy copies need.

### Q-12. How does `config/gold/<name>.yaml` become dbt tables?

dbt cannot build a model from a YAML file alone. Options: a command that writes committed SQL
(recommended by the architect); a macro with the YAML text inside a `.sql` file; generated SQL
outside git. Settled with the tickets.

### Q-13. How does the model-input manifest learn which silver its marts read?

Today it lists every silver folder. Options: follow `ref()` in the `.sql` files (recommended by the
architect, amends D-75); a `silver` key in the model YAML; dbt's `manifest.json`, rejected in D-75.
Settled with the tickets.

## Unassigned

Seeded on 2026-12-23 from `docs/cleaning_known_issues.md` and
`docs/harmonization_cleaning_plan.md`. A phase that touches one of these moves it under
its own heading.

### Q-5. Where does the OCC → task-quadrant crosswalk come from?

Occupation mapping is blocked: the legacy `occ1990dd-recode.csv` (AA2011) is not in the
repo and the `adjust_occ19{60,70,80,90}_occ1990dd.do` bridge files are empty. Options: the
Dorn `occ1990dd` crosswalk, a DOT/O*NET task-index table, or another source the user names.
No recommendation without the user's research choice.

### Q-9. Should `RACE` 999 ("Blank") be missing or "other"?

D-55 makes it missing for now (null `race3`, hence null `educ_years` and `pexp`). aa_clean's
`_race` puts every non-white, non-black code into 3, which would keep these rows. Needs a
real-data count of 999 by year before deciding.
