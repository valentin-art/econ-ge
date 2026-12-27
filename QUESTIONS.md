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

## Occupational tasks (phase draft)

### Q-19. Which O*NET features enter the occupational distance, and which version?

D-114 takes the distance from detailed O*NET features but does not name them. Two routes. (a) The
version in the Acemoglu–Autor archive, all Abilities and Work Activities: its weights to `occ1990dd`
are at hand and its composites cover 326 of 330 codes, but the scores are old. (b) The current version
(31.1, December 2026), the same features: newer, but it needs one more crosswalk from SOC 2018 and
a weighting choice. Alternatives on features: add Skills and Work Context; only the 16 items behind the
composites of Acemoglu and Autor. The recommendation is made when the phase starts.

### Q-21. How are zeros and missing scores treated?

RTI takes logarithms and the DOT indices have zeros. Recommendation: the floor of Autor and Dorn
(2013), after reading it in the paper. Codes without O*NET scores: leave null and list them, or
impute from neighbours. Recommendation: leave null.

### Q-22. How are the task vectors standardized, and is a 5×5 distance matrix needed?

Recommendation: standardize unweighted over occupations with complete scores; leave the matrix out
until the model asks for it, since its employment weights depend on the model.
