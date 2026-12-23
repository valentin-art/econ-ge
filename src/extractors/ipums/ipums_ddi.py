"""DDI codebook summaries: what an IPUMS extract actually delivered, and which
of those columns are flags attached to a requested variable.

IPUMS adds a data quality flag column for every requested variable that has
one whenever an extract is submitted with data_quality_flags=True, and adds
topcode flag columns regardless of that setting. Neither kind can be requested
by name - they are a property of a requested variable.

The DDI labels them unambiguously - "Data quality flag for INCWAGE", "Topcode
Flag for INCFARM". That label is the only signal used here.

Classes:
    DDISummary:
        Collects a content of a codebook: variables and quality/topcode flags.
    FlagRegistry:
        Every flag column known for a collection, mapped back to its source
        variable(s).

Functions:
    parse_flag_label(..):
        Takes a variable label string and returns its flag kind.
    summarize_ddi(..):
        Returns information about variables and quality/topcode flags.
    try_summarize_ddi(..):
        A version of summarize_ddi() that logs a warning instead of raising
        in case of a corrupted raw XML-codebook. Memoized per codebook.
    clear_ddi_summary_cache():
        Empties that memo - for tests, and for a codebook rewritten in place.
    summary_from_metadata(..):
        Rebuild a DDISummary from what a manifest entry recorded, if the entry
        was written by the current FLAG_PARSER_VERSION.
    flag_columns_for(..):
        Returns all flag columns belonging to variables.
    merge_column_names(..):
        Joins all variables together: source variables and quality/topcode
        flags.
    registry_from_summaries(..):
        Unions several DDI summaries into one FlagRegistry, inverting each
        summary's source-variable -> flag-names maps.
    collection_flag_registry(..):
        Every flag known for a collection, resolved from the manifest's
        recorded maps, then each entry's codebook, then any loose *.xml.
"""

import re
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType
from typing import Any, Literal

import structlog
from ipumspy import Codebook, readers

from src.extractors.manifest import (
    as_name_list,
    iter_valid_entries,
    resolve_manifest_path,
)

log = structlog.get_logger(__name__)

FlagKind = Literal["quality", "topcode"]

# A flag that tracks parsers version. Increment on a change to parse_flag_label's
# regexes - not on a change to how variable names are extracted from the codebook
# (a separate, simpler loop that this version does not gate).
#
# NOTE: nothing rewrites an existing entry's stamp. extract() appends only on a
# real download (see ipums_api.extract), so a stale-stamped entry re-parses its
# codebook on every call - cheap next to one API round trip.
#
# Example 1:
#  - Manifest entry was written stamped 1, flag is at 1.
#  - Outcome:
#       quality_flags/topcode_flags are read from the entry, no codebook read.
#
# Example 2:
#  - Manifest entry was written stamped 1, code is now at 2.
#  - Outcome:
#       quality_flags/topcode_flags are ignored; the codebook is re-read to
#       re-derive them.
FLAG_PARSER_VERSION = 1

# Recognize a flag label and capture its source variable(s)
_FLAG_LABEL_RES: dict[FlagKind, re.Pattern[str]] = {
    "quality": re.compile(
        r"^\s*data\s+quality\s+flags?\s+for\s+(?P<sources>.+)$", re.I
    ),
    "topcode": re.compile(r"^\s*topcode\s+flags?\s+for\s+(?P<sources>.+)$", re.I),
}

# Strip a trailing qualifier, e.g. "SRCEARN [detailed version]" -> "SRCEARN"
_QUALIFIER_RE = re.compile(r"\s*\[[^\]]*\]\s*$")

# Regex expression that strips trailing sentence punctuation left over once
# qualifiers are removed (e.g. "INCFARM." -> "INCFARM")
_TRAILING_PUNCT_RE = re.compile(r"[.,;:]+\s*$")

# Regex expression that aims to find candidates of a source variable
# for the flag (QINCWAGE -> INCWAGE)
_SOURCE_SPLIT_RE = re.compile(r"\s*,\s*and\s+|\s+and\s+|\s*,\s*", re.I)

# Regex expression that aims to determine if selected candidate is
# a valid variable
_VALID_NAME_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")


def parse_flag_label(label: str) -> tuple[FlagKind, tuple[str, ...]] | None:
    """Takes a variable label and determines flag kind and source variable(s)

    Args:
        label (str): A string label (e.g., from a codebook).

    Returns:
        tuple[FlagKind, tuple[str, ...]]. See examples below.

    Examples:
        >>> parse_flag_label("Data quality flag for WKSWORK1 and WKSWORK2")
        ('quality', ('WKSWORK1', 'WKSWORK2'))
        >>> parse_flag_label("Data quality flag for SRCEARN [detailed version]")
        ('quality', ('SRCEARN',))
        >>> parse_flag_label("Topcode Flag for INCFARM")
        ('topcode', ('INCFARM',))
        >>> parse_flag_label("Topcode Flag for INCFARM.")
        ('topcode', ('INCFARM',))
        >>> parse_flag_label("Flag for ASEC") is None
        True
    """
    for kind, pattern in _FLAG_LABEL_RES.items():
        match = pattern.match(label)
        if match is None:
            continue
        tail = _QUALIFIER_RE.sub("", match.group("sources")).strip()
        tail = _TRAILING_PUNCT_RE.sub("", tail).strip()
        candidates = (token.strip() for token in _SOURCE_SPLIT_RE.split(tail))
        sources = tuple(
            candidate for candidate in candidates if _VALID_NAME_RE.match(candidate)
        )
        if sources:
            return kind, sources
    return None


@dataclass(frozen=True)
class DDISummary:
    """What one extract's codebook says the extract's data file contains.

    Attributes:
        ddi_path (Path):
            Path that contains dictionaries.
        variables (tuple[...]):
            Every column in the data file, in codebook order - requested
            variables, their flag columns, and technical IPUMS columns.
        quality_flags (Mapping[...]):
            Quality flags and corresponding source variables. A read-only
            view (types.MappingProxyType): frozen=True only stops the field
            itself from being reassigned, not its contents from being
            mutated in place - and every cache hit in _SUMMARY_CACHE hands
            out the same shared instance, so an in-place mutation here would
            corrupt what every other caller sees for this codebook.
        topcode_flags (Mapping[...]):
            Topcode flags and corresponding source variables. Same
            read-only-view reasoning as quality_flags.

    Not hashable - see __hash__ below.

    Methods:
        flag_names:
            Property. Every flag column named here, of either kind.
        kind_of(name: str):
            Returns a kind of a flag for a given flag name, or nothing.
    """

    ddi_path: Path
    variables: tuple[str, ...]
    quality_flags: Mapping[str, tuple[str, ...]] = field(
        default_factory=lambda: MappingProxyType({})
    )
    topcode_flags: Mapping[str, tuple[str, ...]] = field(
        default_factory=lambda: MappingProxyType({})
    )

    # quality_flags/topcode_flags hold unhashable MappingProxyType views, so
    # the frozen=True default __hash__ would only fail by accident. Disabled
    # explicitly rather than hashing a partial subset of fields nothing needs.
    __hash__ = None  # type: ignore[assignment]

    @property
    def flag_names(self) -> frozenset[str]:
        """Every flag column, of either kind."""
        return frozenset(
            name
            for mapping in (self.quality_flags, self.topcode_flags)
            for names in mapping.values()
            for name in names
        )

    def kind_of(self, name: str) -> FlagKind | None:
        """Which kind of flag `name` is, or None if it is not a flag."""
        if any(name in names for names in self.quality_flags.values()):
            return "quality"
        if any(name in names for names in self.topcode_flags.values()):
            return "topcode"
        return None


def _summarize_codebook(ddi_path: Path, codebook: Codebook) -> DDISummary:
    """Helper that takes a ddi's path and a codebook and generates a summary.

    The function uses a native Codebook instance from ipumspy (parsed by
    ipums native reader) rather than a local codebook file itself. That
    instance already contains a label string that is used to identify flag
    kind.

    Args:
        ddi_path (Path):
            Path to local codebooks. Not used - passed through.
        codebook (Codebook):
            A Codebook instance with valid variable labels.

    Returns:
        DDISummary.
    """
    variables: list[str] = []
    quality_flags: dict[str, list[str]] = {}
    topcode_flags: dict[str, list[str]] = {}

    for description in codebook.data_description:
        variables.append(description.name)
        parsed = parse_flag_label(description.label or "")
        if parsed is None:
            continue
        kind, sources = parsed
        mapping = quality_flags if kind == "quality" else topcode_flags
        for source in sources:
            names = mapping.setdefault(source, [])
            if description.name not in names:
                names.append(description.name)

    return DDISummary(
        ddi_path=ddi_path,
        variables=tuple(variables),
        quality_flags=MappingProxyType({k: tuple(v) for k, v in quality_flags.items()}),
        topcode_flags=MappingProxyType({k: tuple(v) for k, v in topcode_flags.items()}),
    )


# Trying to avoid reading the same raw dictionary (i.e., XML-file from raw
# extract) and re-evaluating DDISummary many times repeatedly: by extract(),
# build_coverage(), etc.
#
# Keyed on (resolved path, mtime_ns, size) rather than the path alone. It
# guards from file change if XML-file is re-downloaded to the same filename:
# Only the change in last-modified-time (mtime_ns) and file-size (size)
# triggers updating DDISummary.
_SUMMARY_CACHE: dict[tuple[str, int, int], DDISummary | None] = {}


def clear_ddi_summary_cache() -> None:
    """Drop every cached summary. For tests that rewrite a codebook in place."""
    _SUMMARY_CACHE.clear()


def _cache_key(ddi_path: Path) -> tuple[str, int, int]:
    stat = ddi_path.stat()
    return (str(ddi_path.resolve()), stat.st_mtime_ns, stat.st_size)


def _summarize_and_cache(key: tuple[str, int, int], ddi_path: Path) -> DDISummary:
    """Parse and memoize under an already-computed key."""
    cached = _SUMMARY_CACHE.get(key)
    if cached is not None:
        return cached
    summary = _summarize_codebook(ddi_path, readers.read_ipums_ddi(ddi_path))
    _SUMMARY_CACHE[key] = summary
    return summary


def summarize_ddi(ddi_path: Path) -> DDISummary:
    """Summarize one DDI codebook.

    Args:
        ddi_path (Path):
            Path to a codebook

    Returns:
        DDISummary
    """
    return _summarize_and_cache(_cache_key(ddi_path), ddi_path)


def try_summarize_ddi(ddi_path: Path) -> DDISummary | None:
    """A version of summarize_ddi, but returns a None (with a warning)
    instead of an exception when the codebook is unreachable.

    Used as a soft alternative to avoid early stop when it may corrupt metadata.
    Examples:
    - build_coverage() goes through all codebooks and extract variables.
        If a corrupted codebook raises error, coverage will not be constructed
        even over perfectly fine extracts.
    - extract() fails without any record in MANIFEST.yaml although the data file
        is already downloaded. Instead of hard stop, that function prints
        warning that helps to identify what went wrong. Further, XML-codebooks
        can be extracted manually (can be used for parsing job).

    Args:
        ddi_path (Path):
            Path to a codebook

    Returns:
        DDISummary, or None if the codebook cannot be read or parsed - which
        is the whole point of this wrapper over summarize_ddi().
    """
    try:
        key = _cache_key(ddi_path)
    except OSError as exc:
        log.warning("ipums_ddi_unreadable", ddi_path=str(ddi_path), error=str(exc))
        return None
    if key in _SUMMARY_CACHE:
        return _SUMMARY_CACHE[key]
    try:
        summary = _summarize_and_cache(key, ddi_path)
    except Exception as exc:
        log.warning(
            "ipums_ddi_unreadable",
            ddi_path=str(ddi_path),
            error=str(exc),
            exc_info=True,
        )
        # A parse failure is a property of the file and mtime/size are in the key;
        # a resource failure is not, so it must not become a permanent "None".
        if not isinstance(exc, (MemoryError, OSError)):
            _SUMMARY_CACHE[key] = None
        return None
    _SUMMARY_CACHE[key] = summary
    return summary


def _as_flag_map(value: object, kind: str) -> dict[str, tuple[str, ...]]:
    """source-variable -> flag-names map recorded in a manifest entry.

    Drops any pair whose value is not a list of names: tuple() on a scalar
    would coerce "QINCWAGE" into ('Q', 'I', ...) rather than rejecting it.
    """
    if not isinstance(value, dict):
        return {}
    flag_map = {
        source: tuple(names)
        for source, raw in value.items()
        if isinstance(source, str) and (names := as_name_list(raw)) is not None
    }
    if len(flag_map) != len(value):
        log.warning(
            "ipums_flag_map_entries_dropped",
            kind=kind,
            reason="value_not_a_list_of_names",
            kept=sorted(flag_map),
        )
    return flag_map


def summary_from_metadata(
    metadata: Mapping[str, Any], require_current_flag_parser: bool = True
) -> DDISummary | None:
    """Rebuild a DDISummary from what a manifest entry recorded, without
    touching the codebook. None if the entry predates those keys, or if the
    flag maps were written by a different parser version.

    Lets a reader keep working when the .xml itself has become unreadable but
    the manifest entry written at download time is intact.

    Args:
        metadata (Mapping[str, Any]):
            One manifest entry's `metadata` block. Not mutated.
        require_current_flag_parser (bool):
            If True - reject a map whose stamp is not exactly FLAG_PARSER_VERSION.
            If False - accepts a map. For a caller that has no codebook left
            to re-derive from.

    Returns:
        DDISummary, or None if the entry carries nothing usable.

    Note:
        An entry with no recorded `ddi_path` yields `ddi_path=Path(".")` - a
        marker, not a location, and one that passes `.exists()`. Do not treat
        `summary.ddi_path` from this function as a codebook without checking
        `.suffix == ".xml"`.
    """
    raw_delivered = metadata.get("delivered_variables")
    delivered = as_name_list(raw_delivered)

    if delivered is None and raw_delivered is not None:
        log.warning(
            "ipums_delivered_variables_not_a_name_list",
            ddi_path=str(metadata.get("ddi_path")),
        )

    if not delivered:
        return None

    # A map produced by an older parse_flag_label is not trusted: the codebook
    # next to it on disk is the ground truth, so let the caller re-derive.
    # `!=` rather than `<` is deliberate - it also rejects a map written by a
    # newer checkout, and it is right when YAML hands the stamp back as "1".
    if require_current_flag_parser and (
        metadata.get("flag_parser_version") != FLAG_PARSER_VERSION
    ):
        return None

    return DDISummary(
        ddi_path=Path(str(metadata["ddi_path"]))
        if metadata.get("ddi_path")
        else Path(),
        variables=tuple(delivered),
        quality_flags=MappingProxyType(
            _as_flag_map(metadata.get("quality_flags"), "quality")
        ),
        topcode_flags=MappingProxyType(
            _as_flag_map(metadata.get("topcode_flags"), "topcode")
        ),
    )


def flag_columns_for(
    summary: DDISummary,
    variables: Iterable[str],
    include_topcode: bool = True,
) -> tuple[str, ...]:
    """Determine flag columns belonging to any of `variables`.

    A flag shared by several source variables (QWKSWORK covers WKSWORK1 and
    WKSWORK2) is included when any one of them is requested.
    """
    requested = set(variables)
    mappings = [summary.quality_flags]
    if include_topcode:
        mappings.append(summary.topcode_flags)
    wanted = {
        name
        for mapping in mappings
        for source, names in mapping.items()
        if source in requested
        for name in names
    }
    return tuple(name for name in summary.variables if name in wanted)


def merge_column_names(
    summary: DDISummary | None,
    requested: Sequence[str],
    include_topcode: bool = True,
) -> list[str]:
    """Joins all variables together: source variables and quality/topcode flags.

    With summary=None, falls back to `requested` - exactly the behaviour before
    flag columns were tracked.
    """
    if summary is None:
        return list(requested)
    flags = flag_columns_for(summary, requested, include_topcode=include_topcode)
    requested_set = set(requested)
    return [*requested, *(name for name in flags if name not in requested_set)]


@dataclass(frozen=True)
class FlagRegistry:
    """Flag column names known for a collection, mapped back to the variables
    that they flag.

    Built from codebooks already on disk, so a flag becomes known
    once any extract has delivered it.

    Attributes:
        quality (Mapping[str, tuple[str, ...]]):
            Read-only view mapping each quality flag column to the source
            variable(s) it flags. NOTE: this is the inverse of
            DDISummary.quality_flags, which maps source variable -> flag names.
        topcode (Mapping[str, tuple[str, ...]]):
            Same, for topcode flag columns.

    Not hashable - see __hash__ below.

    Methods:
        kind_of(name):
            "quality" / "topcode" for a known flag column, else None.
        sources_of(name):
            The source variable(s) `name` flags, or () if it is not a flag.
        __bool__():
            True if any quality/topcode flags exist.
    """

    quality: Mapping[str, tuple[str, ...]] = field(
        default_factory=lambda: MappingProxyType({})
    )
    topcode: Mapping[str, tuple[str, ...]] = field(
        default_factory=lambda: MappingProxyType({})
    )

    # quality/topcode hold unhashable MappingProxyType views, so the
    # frozen=True default __hash__ would only fail by accident. Disabled
    # explicitly rather than hashing a partial subset of fields nothing needs.
    __hash__ = None  # type: ignore[assignment]

    def kind_of(self, name: str) -> FlagKind | None:
        """Which kind of flag `name` is, or None if it is not a flag."""
        if name in self.quality:
            return "quality"
        if name in self.topcode:
            return "topcode"
        return None

    def sources_of(self, name: str) -> tuple[str, ...]:
        """Source variable(s) `name` flags, or () if `name` is not a flag."""
        if name in self.quality:
            return self.quality[name]
        return self.topcode.get(name, ())

    def __bool__(self) -> bool:
        return bool(self.quality or self.topcode)


def registry_from_summaries(summaries: Iterable[DDISummary]) -> FlagRegistry:
    """Takes several DDI summaries and unions flags into one registry."""
    quality: dict[str, list[str]] = {}
    topcode: dict[str, list[str]] = {}
    for summary in summaries:
        for mapping, out in (
            (summary.quality_flags, quality),
            (summary.topcode_flags, topcode),
        ):
            for source, names in mapping.items():
                for name in names:
                    sources = out.setdefault(name, [])
                    if source not in sources:
                        sources.append(source)
    return FlagRegistry(
        quality=MappingProxyType({k: tuple(v) for k, v in quality.items()}),
        topcode=MappingProxyType({k: tuple(v) for k, v in topcode.items()}),
    )


def collection_flag_registry(
    collection_dir: Path,
    manifest_entries: Collection[dict] | None = None,
) -> FlagRegistry:
    """Tries to collect all flags known for `collection_dir`.

    Resolution order, cheapest first:
      1. Flag maps recorded in the manifest at download time - no file I/O;
      2. The codebook itself, for entries written before those keys existed;
         or whose recorded map failed the parser-version check;
      3. A stale-parser version map recorded in the manifest, if the codebook
         is missing or unreadable;
      4. Every *.xml in the directory, if there is no manifest at all.

    `manifest_entries` lets a caller that has already read _MANIFEST.yaml pass
    it in rather than re-reading it.
    """

    summaries: list[DDISummary] = []

    valid_entries = iter_valid_entries(
        source_dir=collection_dir,
        entries=manifest_entries,
    )

    for entry, metadata in valid_entries:
        # Try to read summaries from metadata
        recorded = summary_from_metadata(metadata)
        if recorded is not None:
            summaries.append(recorded)
            continue

        # Try to read from raw XML-codebooks
        ddi_path = resolve_manifest_path(collection_dir, metadata.get("ddi_path"))
        if ddi_path is not None and ddi_path.exists():
            summary = try_summarize_ddi(ddi_path)
            if summary is not None:
                summaries.append(summary)
                continue

        # Codebook gone or unreadable: a stale recorded map still beats
        # "not a flag", which costs a rejected API round trip.
        stale = summary_from_metadata(metadata, require_current_flag_parser=False)
        if stale is not None:
            log.info(
                "ipums_flag_map_stale_but_used",
                collection_dir=str(collection_dir),
                ddi_path=str(ddi_path),
                recorded_version=metadata.get("flag_parser_version"),
            )
            summaries.append(stale)

    # If nothing usable came out of the manifest (no entries, or every recorded
    # codebook is unreadable), sweep the directory itself.
    if not summaries:
        summaries = [
            s
            for p in sorted(collection_dir.glob("*.xml"))
            if (s := try_summarize_ddi(p)) is not None
        ]

    return registry_from_summaries(summaries)
