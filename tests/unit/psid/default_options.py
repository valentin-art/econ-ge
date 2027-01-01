"""The shipped options as a literal, so that a user who edits pipeline.yaml breaks no rule test."""

from src.config.psid_options import PsidOptions

DEFAULT_OPTIONS = {
    "age": {"corrected_from": 2},
    "education": {
        "min_answers": 3,
        "grow_before_age": 25,
        "fill_from_age": 25,
        "zero_years": "own_answer",
    },
}
OPTIONS = PsidOptions.model_validate(DEFAULT_OPTIONS)
