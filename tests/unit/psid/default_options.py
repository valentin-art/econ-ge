"""The shipped options as a literal, so that a user who edits pipeline.yaml breaks no rule test."""

from src.config.psid_options import PsidOptions

DEFAULT_OPTIONS = {
    "age": {"birth_year": "most_frequent", "corrected_from": 2},
    "race": {"own_answer": "most_frequent", "latino_answer": "only_without_another"},
    "education": {
        "min_answers": 3,
        "grow_before_age": 25,
        "fill_from_age": 25,
        "zero_years": "own_answer",
    },
    "family": {"first_year_partner": "spouse", "children_under_age": 18},
    "labor": {
        "max_annual_hours": 8760,
        "full_time_hours": 1820,
        "hours_match_share": 0.95,
    },
}
OPTIONS = PsidOptions.model_validate(DEFAULT_OPTIONS)
