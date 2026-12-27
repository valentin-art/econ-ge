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

## Occupation mapping (phase draft)

### Q-19. Which O*NET features enter the occupational distance, and which version?

D-114 takes the distance from detailed O*NET features but does not name them. Recommendation: all
Abilities and Work Activities, with no hand selection, from the current version (31.1, December 2026),
frozen. Alternatives: add Skills and Work Context; the 16 items behind the composites of Acemoglu
and Autor.

### Q-20. What is the column of the five categories called?

The core contract in `ARCHITECTURE.md` reserves `occ_quadrant`, but D-113 has five categories, not
four, and `OCC` and `OCCLY` need one column each. Recommendation: `occ_group` and `occ_group_ly`.
