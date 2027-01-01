"""The shipped choices as a literal, so that a user who edits pipeline.yaml breaks no rule test."""

from src.config.psid_choices import PsidChoices

DEFAULT_CHOICES = {"age": {"corrected_from": 2}, "education": {"min_answers": 3}}
CHOICES = PsidChoices.model_validate(DEFAULT_CHOICES)
