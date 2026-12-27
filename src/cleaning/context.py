"""Define context CleaningContext: the versioned methodology
configuration for one cleaning-pipeline run.

Classes:
    SourceProfile:
        Identifies which source is used to load a context.
    RunMetadata:
        Saves general info about given run (for future logs).
    YearBandThreshold:
        One year-banded topcode threshold entry.
    TopcodeConfig:
        Multiplier + year-banded thresholds for one income column's topcode
        adjustment (see TopcodeAdjuster).
    AllocationBand, AllocationConfig:
        Codes marking an allocated / not allocated value, by survey-year band.
    DeflatorTableConfig:
        A year-keyed deflator table (see DeflatorMergeStep).
    CleaningContext:
        Builds a full context from a pipeline config file (source_profile.yaml)
        and subcontext files (*.yaml).

Functions:
    _deep_merge(...):
        Used for force update of existing context.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Collection, Mapping
from itertools import pairwise
from pathlib import Path
from types import MappingProxyType
from typing import Annotated, Literal

import polars as pl
import structlog
import yaml
from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    ValidationError,
    ValidationInfo,
    field_serializer,
    model_serializer,
    model_validator,
)

log = structlog.get_logger(__name__)

SourceKind = Literal["ipums_cps_asec", "nber_mw", "raw_asec_march", "psid"]

UncoveredYearsPolicy = Literal["error", "warning"]
"""What a sub-context with year keys does when it meets a year it does not cover.

Values:
    "error": The step raises error.
    "warning": The step records a StepReport warning and passes the rows
        through unchanged.

A Pipeline with `fail_on_warning=True` escalates that warning back into
a failure, so run-level strictness stays a separate, composable decision from
this per-table methodology one.

Anything else falls back to "error" (fail closed) and is reported in logs.
Missing field raises an error `Field required`.
"""

_UNCOVERED_YEARS_POLICIES: frozenset[str] = frozenset({"error", "warning"})
_UNCOVERED_YEARS_FALLBACK: UncoveredYearsPolicy = "error"

# Added for consistensy with prev versions: `skip` was renamed to `warning`
_UNCOVERED_YEARS_RENAMED: dict[str, UncoveredYearsPolicy] = {"skip": "warning"}


def _coerce_uncovered_years(value: object, info: ValidationInfo) -> object:
    """Fail closed on an unreadable `uncovered_years`, and say so in the log."""

    if isinstance(value, str):
        if value in _UNCOVERED_YEARS_POLICIES:
            return value
        if value in _UNCOVERED_YEARS_RENAMED:
            raise ValueError(
                f"uncovered_years={value!r} was renamed to "
                f"{_UNCOVERED_YEARS_RENAMED[value]!r}; update the config. This is "
                "rejected rather than defaulted to 'error' deliberately - "
                "defaulting would silently make a tolerant config strict."
            )
    log.warning(
        "uncovered_years_coerced",
        source=(info.context or {}).get("source", "<constructed in memory>"),
        given=repr(value),
        given_type=type(value).__name__,
        using=_UNCOVERED_YEARS_FALLBACK,
        allowed=sorted(_UNCOVERED_YEARS_POLICIES),
    )
    return _UNCOVERED_YEARS_FALLBACK


UncoveredYears = Annotated[
    UncoveredYearsPolicy, BeforeValidator(_coerce_uncovered_years)
]


class SourceProfile(BaseModel):
    """Identifies which source a CleaningContext was built for, and what it
    can provide. Steps use instances of that class to branch on source-specific
    behavior.

    Attributes:
        model_config (ConfigDict):
            Class (pydantic model) configuration.
        kind (SourceKind):
            Identifies data source ("psid", "raw_asec_march", etc.).
        notes (str):
            Any other notes for logs.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")
    kind: SourceKind
    available_flags: frozenset[str] = frozenset()
    notes: str = ""


class RunMetadata(BaseModel):
    """Per-run bookkeeping for logs."""

    # Configure as immutable
    model_config = ConfigDict(frozen=True, extra="forbid")

    run_id: str = Field(default_factory=lambda: uuid.uuid4().hex)


class YearBandThreshold(BaseModel):
    """One year-banded topcode threshold: applies to `[start_year, end_year]`
    inclusive, matched by exact equality (aa_clean's pre-1988 style), `>=`
    (aa_clean's 1988+ style, `match_mode="gte"`) or `>` (`"gt"`, D-109).
    """

    model_config = ConfigDict(frozen=True, extra="forbid")
    start_year: int
    end_year: int
    threshold: float
    match_mode: Literal["exact", "gte", "gt"]
    multiplier: float | None = None  # None: the config's default multiplier


class TopcodeConfig(BaseModel):
    """Multiplier + year-banded thresholds for one income column's topcode
    adjustment (see `TopcodeAdjuster`).

    Raw subcontext YAML file should have one of two block/field types:
     - Bands: {start_year, end_year, threshold}-blocks (match_mode="exact")
     - Per-year records:{year: value} mapping (match_mode="gte"); a value is a
       threshold or `{threshold, multiplier}`.
    A band's own `multiplier` overrides the top-level default (D-59).
    """

    model_config = ConfigDict(frozen=True, extra="forbid")
    multiplier: float = 1.0
    thresholds: tuple[YearBandThreshold, ...] = Field(default_factory=tuple)
    uncovered_years: UncoveredYears

    @model_validator(mode="before")
    @classmethod
    def _fold_threshold_blocks(cls, data: object) -> object:
        if not isinstance(data, dict):
            return data
        data = dict(data)
        bands = data.pop("bands", None)
        per_year = data.pop("per_year", None)
        if bands is None and per_year is None:
            return data

        thresholds = list(data.get("thresholds", []))
        for band in bands or []:
            if "match_mode" in band:
                raise ValueError(
                    f"TopcodeConfig: bands entries always fold as match_mode='exact'; "
                    f"got an explicit match_mode={band['match_mode']!r} in {band!r} - "
                    "remove it or use the top-level `thresholds:` list directly"
                )
            thresholds.append({**band, "match_mode": "exact"})
        for year, value in (per_year or {}).items():
            entry = value if isinstance(value, dict) else {"threshold": value}
            if set(entry) - {"threshold", "multiplier"}:
                raise ValueError(
                    f"TopcodeConfig: per_year {year} takes a threshold or "
                    f"{{threshold, multiplier}}; got {value!r}"
                )
            thresholds.append(
                {
                    "start_year": year,
                    "end_year": year,
                    "match_mode": "gte",
                    **entry,
                }
            )
        data["thresholds"] = thresholds
        return data

    @model_validator(mode="after")
    def _check_bands(self) -> TopcodeConfig:
        if not self.thresholds:
            raise ValueError(
                "TopcodeConfig: `thresholds` is empty - the adjuster would silently "
                "no-op on every row. Provide `bands:` and/or `per_year:`."
            )
        spans = sorted((t.start_year, t.end_year) for t in self.thresholds)
        for start, end in spans:
            if start > end:
                raise ValueError(
                    f"TopcodeConfig: band {start}-{end} has start_year > end_year; "
                    "is_between() would match nothing and the band would silently "
                    "no-op"
                )
        for (s1, e1), (s2, e2) in pairwise(spans):
            if s2 <= e1:
                raise ValueError(
                    f"TopcodeConfig: overlapping bands {s1}-{e1} and {s2}-{e2}; "
                    "band precedence would be silently order-dependent"
                )
        return self


class AllocationBand(BaseModel):
    """Codes that mark an allocated value for survey `YEAR` in
    `[start_year, end_year]` inclusive.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")
    start_year: int
    end_year: int
    allocated_codes: tuple[int, ...]


class AllocationConfig(BaseModel):
    """Which codes of one allocation-flag column mean allocated / not allocated
    (see `AllocationFlag`). Any other code gives a null flag.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")
    not_allocated_codes: tuple[int, ...]
    bands: tuple[AllocationBand, ...]
    uncovered_years: UncoveredYears

    @model_validator(mode="after")
    def _check_bands(self) -> AllocationConfig:
        if not self.bands:
            raise ValueError("AllocationConfig: `bands` is empty")
        for band in self.bands:
            span = f"{band.start_year}-{band.end_year}"
            if band.start_year > band.end_year:
                raise ValueError(
                    f"AllocationConfig: band {span} has start_year > end_year"
                )
            if not band.allocated_codes:
                raise ValueError(
                    f"AllocationConfig: band {span} has no allocated_codes"
                )
            if set(band.allocated_codes) & set(self.not_allocated_codes):
                raise ValueError(
                    f"AllocationConfig: band {span} allocated_codes intersect "
                    "not_allocated_codes"
                )
        spans = sorted((b.start_year, b.end_year) for b in self.bands)
        for (s1, e1), (s2, e2) in pairwise(spans):
            if s2 <= e1:
                raise ValueError(
                    f"AllocationConfig: overlapping bands {s1}-{e1} and {s2}-{e2}"
                )
        return self


class DeflatorTableConfig(BaseModel):
    """One year-keyed deflator table."""

    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True)
    values_: dict[int, float] = Field(alias="values")
    base_year: int
    uncovered_years: UncoveredYears

    @model_validator(mode="after")
    def _check_values(self) -> DeflatorTableConfig:
        if not self.values_:
            raise ValueError(
                "DeflatorTableConfig: `values` is empty - every income year "
                "would be uncovered."
            )
        if self.values_.get(self.base_year) != 1.0:
            raise ValueError(
                f"DeflatorTableConfig: values[{self.base_year}] must be 1.0 "
                f"(the base year), got {self.values_.get(self.base_year)}."
            )
        return self

    @property
    def values(self) -> Mapping[int, float]:
        """Read-only view; the model itself stays pydantic-serializable."""
        return MappingProxyType(self.values_)


class DonorFrame(BaseModel):
    """A side-input frame (D-53) and the sha256 of each source year's bronze/silver file.

    The hash and the dump carry the sha256 and height, never the rows.
    """

    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    frame: pl.DataFrame
    sha256: dict[int, str]

    @model_serializer
    def _dump(self) -> dict[str, object]:
        return {"sha256": self.sha256, "height": self.frame.height}


class CleaningContext(BaseModel):
    """Versioned methodology configuration for one cleaning run.

    Immutable by convention (D-16): frozen model, read-only accessors
    (`topcode`, `deflators`, `allocation`, `crosswalks`,
    `DeflatorTableConfig.values`), but nested dicts, thresholds and DataFrames
    are not deep-frozen (that broke `pickle` and `model_dump(mode="json")`).
    Never mutate after `from_config`;
    `compute_hash()` describes the context as it is when called.

    Attributes:
        model_config (ConfigDict):
            Class (pydantic model) configuration. Frozen (shallow).
        source_profile (SourceProfile):
            Contains general info about data source.
        run_metadata (RunMetadata):
            To collect info for logs.
        topcode (dict[str, TopcodeConfig]):
            Named topcode sub-contexts (one per income column), loaded from
            `config_dir/topcode/*.yaml`, keyed by filename stem. Empty when
            no `topcode/` directory exists for this source.
        deflators (dict[str, DeflatorTableConfig]):
            Named deflator tables, loaded from `config_dir/deflators/*.yaml`,
            keyed by filename stem. Empty when no `deflators/` directory
            exists for this source.
        allocation (dict[str, AllocationConfig]):
            Named allocation-flag rules, loaded from `config_dir/allocation/*.yaml`,
            keyed by filename stem. Empty when no `allocation/` directory exists.
        crosswalks (dict[str, pl.DataFrame]):
            Named crosswalk tables, loaded from `crosswalks_dir/*.csv`
            (only `crosswalk_names` if given), keyed by filename stem. Empty
            when `crosswalks_dir` is not given or doesn't exist.
        donors (dict[str, DonorFrame]):
            Side-input frames the pipeline passes in (D-53), e.g. `cps_1976_78`.
            Empty by default; only their sha256 enters `compute_hash()`.

    Methods:
        from_config(...):
            Builds a context from yaml-config file.
        compute_hash(...):
            Needs to identify a version of the context used.
    """

    # Configure as immutable. populate_by_name lets a dump made with
    # by_alias=True be fed straight back into model_validate - without it the
    # round-trip breaks, since the dump carries `topcode`/`deflators`/
    # `crosswalks` but the fields are named with a trailing underscore.
    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        arbitrary_types_allowed=True,
        populate_by_name=True,
    )

    source_profile: SourceProfile
    run_metadata: RunMetadata = Field(default_factory=RunMetadata)
    topcode_: dict[str, TopcodeConfig] = Field(default_factory=dict, alias="topcode")
    deflators_: dict[str, DeflatorTableConfig] = Field(
        default_factory=dict, alias="deflators"
    )
    allocation_: dict[str, AllocationConfig] = Field(
        default_factory=dict, alias="allocation"
    )
    crosswalks_: dict[str, pl.DataFrame] = Field(
        default_factory=dict, alias="crosswalks"
    )
    donors_: dict[str, DonorFrame] = Field(default_factory=dict, alias="donors")

    @classmethod
    def from_config(
        cls,
        config_dir: Path,
        source: SourceKind,
        crosswalks_dir: Path | None = None,
        overrides: dict[str, object] | None = None,
        donors: dict[str, DonorFrame] | None = None,
        crosswalk_names: Collection[str] | None = None,
    ) -> CleaningContext:
        """Build a CleaningContext for given data source from YAML config.

        Args:
            config_dir (Path):
                A path to yaml-configuration.
            source (SourceKind):
                A data source that is used.
            crosswalks_dir (Path | None):
                A path to a directory of crosswalk `*.csv` files, each
                loaded into `context.crosswalks[<file stem>]`. Optional -
                skipped entirely (crosswalks stays `{}`) when not given or
                when the directory doesn't exist.
            overrides (dict[str, object] | None):
                Deep-merged onto `source_profile.yaml` before validation -
                reaches only `source_profile`, not `topcode` or `crosswalks`.
            donors (dict[str, DonorFrame] | None):
                Side-input frames, already read by the caller (no paths here).
            crosswalk_names (Collection[str] | None):
                Load, and so hash, only these crosswalks (D-97); all if None.

        Raises:
            ValueError if `config_dir/source_profile.yaml` is missing or
                doesn't parse into a valid SourceProfile matching `source`,
                or if any `config_dir/{topcode,deflators,allocation}/*.yaml` fails to
                validate as its model, or a name in `crosswalk_names` has no
                CSV in `crosswalks_dir`.
        """
        source_profile = _load_source_profile(config_dir, source, overrides)
        topcode = _load_yaml_models(config_dir / "topcode", TopcodeConfig)
        deflators = _load_yaml_models(config_dir / "deflators", DeflatorTableConfig)
        allocation = _load_yaml_models(config_dir / "allocation", AllocationConfig)

        # Load optional crosswalk tables
        crosswalks: dict[str, pl.DataFrame] = {}
        if crosswalks_dir is not None and crosswalks_dir.exists():
            paths = {p.stem: p for p in sorted(crosswalks_dir.glob("*.csv"))}
            names = paths if crosswalk_names is None else sorted(set(crosswalk_names))
            if unknown := [name for name in names if name not in paths]:
                raise ValueError(
                    f"no crosswalk named {unknown} in {crosswalks_dir} "
                    f"(available: {sorted(paths)})"
                )
            # All rows set the dtype: a column may start with many empty cells.
            crosswalks = {
                name: pl.read_csv(paths[name], infer_schema_length=None)
                for name in names
            }

        return cls(
            source_profile=source_profile,
            topcode=topcode,
            deflators=deflators,
            allocation=allocation,
            crosswalks=crosswalks,
            donors=donors or {},
        )

    def compute_hash(self) -> str:
        """A stable hash of this context's methodology.

        The hash:
            - Excludes `run_id` (a run identifier, not a methodology).
            - Crosswalks are dumped via each table's own row contents rather
                than the automatic JSON dump.
            - Available_flags is a frozenset: its `model_dump(mode="json")`
                ordering follows `PYTHONHASHSEED` and is re-sorted here so the
                hash identifies the methodology, not the interpreter instance.
        """
        run_metadata = self.run_metadata.model_dump(mode="json")
        run_metadata.pop("run_id", None)
        source_profile = self.source_profile.model_dump(mode="json")
        # frozenset -> list ordering follows PYTHONHASHSEED; canonicalise so the
        # hash identifies the methodology, not the interpreter instance.
        source_profile["available_flags"] = sorted(source_profile["available_flags"])
        payload = {
            "source_profile": source_profile,
            "run_metadata": run_metadata,
            "topcode": {
                name: cfg.model_dump(mode="json")
                for name, cfg in sorted(self.topcode.items())
            },
            "deflators": {
                name: cfg.model_dump(mode="json", by_alias=True)
                for name, cfg in sorted(self.deflators.items())
            },
            "allocation": {
                name: cfg.model_dump(mode="json")
                for name, cfg in sorted(self.allocation.items())
            },
            "crosswalks": {
                name: self.crosswalks[name].to_dicts()
                for name in sorted(self.crosswalks)
            },
        }
        if self.donors:
            payload["donors"] = {
                key: sorted(donor.sha256.items())
                for key, donor in sorted(self.donors.items())
            }
        digest = hashlib.sha256(
            json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
        )
        return digest.hexdigest()

    @property
    def topcode(self) -> Mapping[str, TopcodeConfig]:
        """Read-only view; the model itself stays fully pydantic-serializable."""
        return MappingProxyType(self.topcode_)

    @property
    def deflators(self) -> Mapping[str, DeflatorTableConfig]:
        """Read-only view; the model itself stays fully pydantic-serializable."""
        return MappingProxyType(self.deflators_)

    @property
    def allocation(self) -> Mapping[str, AllocationConfig]:
        """Read-only view; the model itself stays pydantic-serializable."""
        return MappingProxyType(self.allocation_)

    @property
    def donors(self) -> Mapping[str, DonorFrame]:
        return MappingProxyType(self.donors_)

    @field_serializer("crosswalks_")
    def _serialize_crosswalks(
        self, crosswalks: dict[str, pl.DataFrame]
    ) -> dict[str, list[dict]]:
        """`pl.DataFrame` is an arbitrary type, so pydantic cannot serialize it
        on its own and `model_dump(mode="json")` raises the moment any crosswalk
        is loaded.

        Emit row dicts instead, so a context built by `from_config` stays dumpable
        (Dagster metadata, run manifests, debugging).
        """
        return {name: table.to_dicts() for name, table in crosswalks.items()}

    @property
    def crosswalks(self) -> Mapping[str, pl.DataFrame]:
        return MappingProxyType(self.crosswalks_)


def _deep_merge(base: dict, overrides: dict) -> dict:
    """Recursively merge `overrides` onto a copy of `base`."""
    merged = dict(base)
    for key, value in overrides.items():
        if key in merged and isinstance(merged[key], dict) and isinstance(value, dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _load_source_profile(
    config_dir: Path, source: SourceKind, overrides: dict[str, object] | None
) -> SourceProfile:
    """Read, override and validate `source_profile.yaml`; kind must be `source`."""
    path = config_dir / "source_profile.yaml"
    if not path.exists():
        raise ValueError(
            f"CleaningContext.from_config: missing {path} - "
            "every source needs a source_profile.yaml before a context "
            "can be built for it"
        )
    raw = yaml.safe_load(path.read_text()) or {}
    if overrides:
        raw = _deep_merge(raw, overrides)
    raw.setdefault("kind", source)
    if raw["kind"] != source:
        raise ValueError(
            f"CleaningContext.from_config: {path} declares "
            f"kind={raw['kind']!r} but source={source!r} was requested"
        )
    try:
        return SourceProfile.model_validate(raw)
    except ValidationError as exc:
        raise ValueError(
            f"CleaningContext.from_config: {path} failed to "
            f"validate as SourceProfile: {exc}"
        ) from exc


def _load_yaml_models[M: BaseModel](directory: Path, model: type[M]) -> dict[str, M]:
    """Validate every `*.yaml` in `directory` as `model`, keyed by file stem."""
    loaded: dict[str, M] = {}
    if directory.exists():
        for path in sorted(directory.glob("*.yaml")):
            raw = yaml.safe_load(path.read_text()) or {}
            try:
                loaded[path.stem] = model.model_validate(
                    raw, context={"source": str(path)}
                )
            except ValidationError as exc:
                raise ValueError(
                    f"CleaningContext.from_config: {path} failed to "
                    f"validate as {model.__name__}: {exc}"
                ) from exc
    return loaded
