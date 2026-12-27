from collections.abc import Mapping
from pathlib import Path

from occupation_stub import CROSSWALKS

from src.cleaning.base import Pipeline
from src.cleaning.context import CleaningContext
from src.cleaning.steps.registry import STEP_BUILDERS

ROOT = Path(__file__).parents[3] / "config" / "cleaning"

# Where inequality departs from cps (D-107), as "step/<name>", "deflators/<key>"
# or "allocation/<key>". A ticket that changes one adds its name here.
ALLOWED_DIFFERENCES: frozenset[str] = frozenset(
    {
        "step/wage_topcode_mark",
        "step/longest_job_topcode_mark",
        "step/other_wage_topcode_mark",
        "step/census_swap",
        "step/pareto_tail",
        "step/wage_rate_topcode",
        "step/hourly_cap",
    }
)


def _build(research: str) -> tuple[CleaningContext, Pipeline]:
    context = CleaningContext.from_config(
        config_dir=ROOT / research,
        source="ipums_cps_asec",
        crosswalks_dir=CROSSWALKS,
    )
    return context, Pipeline.from_config(
        ROOT / research / "pipeline.yaml", STEP_BUILDERS
    )


def _parts(research: str) -> Mapping[str, object]:
    context, pipeline = _build(research)
    return (
        {f"step/{step.name}": step.fingerprint() for step in pipeline.steps}
        | {f"deflators/{k}": v.model_dump() for k, v in context.deflators.items()}
        | {f"allocation/{k}": v.model_dump() for k, v in context.allocation.items()}
    )


def test_inequality_pipeline_and_context_build_and_validate() -> None:
    context, pipeline = _build("inequality")

    assert pipeline.name == "inequality"
    assert pipeline.validate_compatibility() == []
    assert pipeline.validate_against_context(context) == []


def test_inequality_differs_from_cps_only_where_allowed() -> None:
    cps, inequality = _parts("cps"), _parts("inequality")

    differing = {
        name
        for name in cps.keys() | inequality.keys()
        if cps.get(name) != inequality.get(name)
    }

    assert differing == ALLOWED_DIFFERENCES


def test_inequality_keeps_the_step_order_of_cps() -> None:
    orders = [
        [
            step.name
            for step in _build(research)[1].steps
            if f"step/{step.name}" not in ALLOWED_DIFFERENCES
        ]
        for research in ("cps", "inequality")
    ]

    assert orders[0] == orders[1]
