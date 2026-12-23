"""CPS_VARS carries the D-59 annual-wage components."""

from src.config.sources import CPS_VARS


def test_cps_vars_request_annual_wage_components():
    assert {"INCLONGJ", "OINCWAGE", "SRCEARN"} <= set(CPS_VARS)
    assert len(CPS_VARS) == len(set(CPS_VARS))
