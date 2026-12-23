"""A registry of valid cleaning steps.

An explicit mapping from cleaner types (used in pipeline config, e.g.,
pipeline.yaml) into actual Steps used by the Pipeline:

STEP_BUILDERS: name -> callable(name=..., **kwargs) -> Step, used by
`Pipeline.from_config()` to build a Step list from a YAML `steps:` block.
"""

from collections.abc import Callable

from src.cleaning.base import Step
from src.cleaning.steps.allocation_flag import AllocationFlag
from src.cleaning.steps.band_filter import BandFilter
from src.cleaning.steps.band_flag import BandFlag
from src.cleaning.steps.crosswalk_map import CrosswalkMap
from src.cleaning.steps.deflator_merge import DeflatorMergeStep
from src.cleaning.steps.derived_weights import DerivedWeightsStep
from src.cleaning.steps.function_step import _build_function_step
from src.cleaning.steps.membership_filter import MembershipFilter
from src.cleaning.steps.membership_flag import MembershipFlag
from src.cleaning.steps.range_check import RangeCheck
from src.cleaning.steps.topcode_adjuster import TopcodeAdjuster
from src.cleaning.steps.topcode_cap import TopcodeCapStep

STEP_BUILDERS: dict[str, Callable[..., Step]] = {
    "BandFilter": BandFilter,
    "BandFlag": BandFlag,
    "MembershipFilter": MembershipFilter,
    "MembershipFlag": MembershipFlag,
    "TopcodeCapStep": TopcodeCapStep,
    "TopcodeAdjuster": TopcodeAdjuster,
    "AllocationFlag": AllocationFlag,
    "CrosswalkMap": CrosswalkMap,
    "RangeCheck": RangeCheck,
    "DeflatorMergeStep": DeflatorMergeStep,
    "DerivedWeightsStep": DerivedWeightsStep,
    "FunctionStep": _build_function_step,
}
