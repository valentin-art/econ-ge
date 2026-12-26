import gzip
from collections.abc import Collection
from pathlib import Path

import pandas as pd
import pytest
import structlog.testing
import yaml

from src.extractors.base import build_extraction_record
from src.extractors.manifest import MANIFEST_FILENAME, append_to_manifest, read_manifest
from src.parsers.ipums.parser_ipums import (
    bronze_path,
    load_variable_dictionary,
    parse_to_bronze,
    save_variable_dictionary,
)
from src.pipelines.ipums_parse_pipeline import (
    _entry_needs_processing,
    _refusal_reason,
    check_bronze_columns,
    parse_ipums_extracts,
    repair_bronze_years,
)

_EXPECTED = frozenset({"YEAR", "AGE", "SEX"})


def test_refusal_reason_blocks_overwriting_an_existing_year() -> None:
    assert (
        _refusal_reason(
            entry_columns={"YEAR", "AGE"},
            coverage_years={2006},
            sample_years={2006},
            expected=_EXPECTED,
            summary_known=True,
            replace=False,
        )
        == "bronze_year_exists"
    )


def test_refusal_reason_allows_a_year_that_has_no_bronze_yet() -> None:
    assert (
        _refusal_reason(
            entry_columns={"YEAR", "WTFINL"},
            coverage_years=set(),
            sample_years=set(),
            expected=_EXPECTED,
            summary_known=True,
            replace=False,
        )
        is None
    )


def test_refusal_reason_blocks_a_year_is_in_coverage_but_not_in_sample_years() -> None:
    assert (
        _refusal_reason(
            entry_columns={"YEAR", "WTFINL"},
            coverage_years={2006},
            sample_years=set(),
            expected=_EXPECTED,
            summary_known=True,
            replace=False,
        )
        == "unknown_years"
    )


def test_refusal_reason_allows_a_year_if_a_year_in_sample_but_not_coverage() -> None:
    assert (
        _refusal_reason(
            entry_columns={"YEAR", "WTFINL"},
            coverage_years=set(),
            sample_years={2006},
            expected=_EXPECTED,
            summary_known=True,
            replace=False,
        )
        is None
    )


def test_refusal_reason_blocks_if_a_column_is_unknown() -> None:
    assert (
        _refusal_reason(
            entry_columns={"YEAR", "AGE"},
            coverage_years={2006},
            sample_years={2006},
            expected=_EXPECTED,
            summary_known=False,
            replace=False,
        )
        == "unknown_columns"
    )


def test_refusal_reason_blocks_if_a_column_is_unexpected() -> None:
    assert (
        _refusal_reason(
            entry_columns={"YEAR", "WTFINL"},
            coverage_years={2006},
            sample_years={2006},
            expected=_EXPECTED,
            summary_known=True,
            replace=False,
        )
        == "unexpected_columns"
    )


def test_refusal_reason_does_not_block_if_no_expected_columns() -> None:
    assert (
        _refusal_reason(
            entry_columns={"YEAR", "AGE"},
            coverage_years={2006},
            sample_years={2006},
            expected=frozenset(),
            summary_known=True,
            replace=True,
        )
        is None
    )


def test_refusal_reason_does_not_block_if_no_entry_and_expected_columns() -> None:
    # inferior case
    assert (
        _refusal_reason(
            entry_columns=set(),
            coverage_years={2006},
            sample_years={2006},
            expected=frozenset(),
            summary_known=True,
            replace=True,
        )
        is None
    )


def test_refusal_reason_allows_a_conforming_entry_under_replace() -> None:
    assert (
        _refusal_reason(
            entry_columns={"YEAR", "AGE"},
            coverage_years={2006},
            sample_years={2006},
            expected=_EXPECTED,
            summary_known=True,
            replace=True,
        )
        is None
    )


def test_needs_processing_when_year_fully_missing() -> None:
    coverage: dict[int, set[str]] = {}

    assert _entry_needs_processing(coverage, {2006}, {"AGE", "SEX"}) is True


def test_needs_processing_when_variable_missing_for_a_covered_year() -> None:
    coverage = {2006: {"AGE"}}

    assert _entry_needs_processing(coverage, {2006}, {"AGE", "SEX"}) is True


def test_no_processing_needed_when_fully_covered() -> None:
    coverage = {2006: {"AGE", "SEX", "YEAR"}}

    assert _entry_needs_processing(coverage, {2006}, {"AGE", "SEX"}) is False


def test_needs_processing_when_only_some_years_covered() -> None:
    coverage = {2006: {"AGE", "SEX"}}

    assert _entry_needs_processing(coverage, {2006, 2007}, {"AGE", "SEX"}) is True


def test_needs_processing_when_no_year_could_be_parsed() -> None:
    # Fail safe: an entry we can't determine years for is always processed
    # rather than silently skipped.
    coverage = {2006: {"AGE", "SEX"}}

    assert _entry_needs_processing(coverage, set(), {"AGE", "SEX"}) is True


def test_needs_processing_force_true_even_when_fully_covered() -> None:
    # The whole reason force exists: a fully-covered entry must still be
    # (re)processed when it was a deliberate forced refresh.
    coverage = {2006: {"AGE", "SEX", "YEAR"}}

    assert _entry_needs_processing(coverage, {2006}, {"AGE", "SEX"}, force=True) is True


# --- End-to-end: force-refreshing one variable must not clobber the rest of
# --- the year's bronze columns. This is the scenario that motivated the
# --- whole "force" plan.

_DDI_TEMPLATE = """<?xml version="1.0" encoding="UTF-8"?>
<codeBook ID="ddi2-test" version="2.5" xmlns="ddi:codebook:2_5">
  <stdyDscr>
    <citation>
      <serStmt>
        <serName abbr="cps">IPUMS CPS</serName>
        <serInfo>DOI:10.18128/D030.V13.0</serInfo>
      </serStmt>
    </citation>
    <stdyInfo/>
    <dataAccs>
      <useStmt>
        <citReq>Cite IPUMS appropriately.</citReq>
        <conditions>Use it for GOOD -- never for EVIL.</conditions>
      </useStmt>
    </dataAccs>
  </stdyDscr>
  <fileDscr ID="ExtractData">
    <fileTxt>
      <fileName>{filename}</fileName>
      <fileCont>Microdata records</fileCont>
      <fileStrc type="rectangular"/>
      <fileType charset="ISO-8859-1">ISO-8859-1 data file</fileType>
      <format>fixed length fields</format>
      <filePlac>IPUMS</filePlac>
    </fileTxt>
  </fileDscr>
  <dataDscr>
    {vars}
  </dataDscr>
</codeBook>
"""

_YEAR_VAR = """
    <var ID="YEAR" dcml="0" files="ExtractData" intrvl="contin" name="YEAR">
      <location EndPos="4" StartPos="1" width="4"/>
      <labl>Survey year</labl>
      <txt>Survey year.</txt>
      <concept vocab="IPUMS">Technical Variables</concept>
      <varFormat schema="other" type="numeric"/>
    </var>
"""
_MONTH_VAR = """
    <var ID="MONTH" dcml="0" files="ExtractData" intrvl="discrete" name="MONTH">
      <location EndPos="6" StartPos="5" width="2"/>
      <labl>Month</labl>
      <txt>Month.</txt>
      <concept vocab="IPUMS">Technical Variables</concept>
      <varFormat schema="other" type="numeric"/>
    </var>
"""
_AGE_VAR = """
    <var ID="AGE" dcml="0" files="ExtractData" intrvl="contin" name="AGE">
      <location EndPos="8" StartPos="7" width="2"/>
      <labl>Age</labl>
      <txt>Age.</txt>
      <concept vocab="IPUMS">Demographic Variables</concept>
      <varFormat schema="other" type="numeric"/>
    </var>
"""
_SEX_VAR = """
    <var ID="SEX" dcml="0" files="ExtractData" intrvl="discrete" name="SEX">
      <location EndPos="9" StartPos="9" width="1"/>
      <labl>Sex</labl>
      <txt>Sex.</txt>
      <concept vocab="IPUMS">Demographic Variables</concept>
      <varFormat schema="other" type="numeric"/>
    </var>
"""
# Same shape as _AGE_VAR but with a different label - stands in for a
# forced re-pull correcting a bad prior variable definition, not just bad
# prior bronze values.
_AGE_VAR_CORRECTED = """
    <var ID="AGE" dcml="0" files="ExtractData" intrvl="contin" name="AGE">
      <location EndPos="8" StartPos="7" width="2"/>
      <labl>Age (corrected)</labl>
      <txt>Age.</txt>
      <concept vocab="IPUMS">Demographic Variables</concept>
      <varFormat schema="other" type="numeric"/>
    </var>
"""

# YEAR(4) MONTH(2) AGE(2) SEX(1): full "new_samples" pull.
_FULL_DAT_TEXT = "200601251\n200602302\n"
# YEAR(4) MONTH(2) AGE(2): forced re-pull of AGE alone, corrected values.
_FORCED_AGE_DAT_TEXT = "20060199\n20060288\n"


def _write_extract(
    collection_dir: Path, name: str, ddi_xml: str, dat_text: str
) -> tuple[Path, Path]:
    collection_dir.mkdir(parents=True, exist_ok=True)
    ddi_path = collection_dir / f"{name}.xml"
    ddi_path.write_text(ddi_xml, encoding="utf-8")
    data_path = collection_dir / f"{name}.dat.gz"
    data_path.write_bytes(gzip.compress(dat_text.encode("iso-8859-1")))
    return data_path, ddi_path


def test_force_refresh_replaces_variable_without_clobbering_other_columns(
    tmp_path: Path,
) -> None:
    data_root = tmp_path / "data"
    external_dir = data_root / "external" / "ipums"
    bronze_dir = data_root / "bronze" / "ipums"
    reference_dir = data_root / "reference" / "ipums" / "cps"
    collection_dir = external_dir / "cps"

    full_ddi_xml = _DDI_TEMPLATE.format(
        filename="full.dat", vars=_YEAR_VAR + _MONTH_VAR + _AGE_VAR + _SEX_VAR
    )
    full_data_path, full_ddi_path = _write_extract(
        collection_dir, "full", full_ddi_xml, _FULL_DAT_TEXT
    )
    full_record = build_extraction_record(
        source="ipums_api",
        extraction_id="cps_00001",
        file_path=full_data_path,
        metadata={
            "collection": "cps",
            "samples": ("cps2006_09s",),
            "variables": ("AGE", "SEX"),
            "ddi_path": str(full_ddi_path),
            "extract_id": 1,
            "request_kind": "new_samples",
            "force": False,
        },
    )
    append_to_manifest(collection_dir, full_record)
    # Seed the state a prior, already-completed pipeline run would have left:
    # the bronze parquet for 2006 (AGE, SEX) plus its variable dictionary.
    # The "full" manifest entry above is thus already covered and will be
    # skipped by _entry_needs_processing - it's the forced entry that must
    # still be processed despite that.
    parse_to_bronze(full_data_path, full_ddi_path, "cps", bronze_dir)
    save_variable_dictionary(
        {"AGE": {"Description": "Age (bad pull)"}, "SEX": {}}, reference_dir, 2006
    )

    forced_ddi_xml = _DDI_TEMPLATE.format(
        filename="forced.dat", vars=_YEAR_VAR + _MONTH_VAR + _AGE_VAR_CORRECTED
    )
    forced_data_path, forced_ddi_path = _write_extract(
        collection_dir, "forced", forced_ddi_xml, _FORCED_AGE_DAT_TEXT
    )
    forced_record = build_extraction_record(
        source="ipums_api",
        extraction_id="cps_00002",
        file_path=forced_data_path,
        metadata={
            "collection": "cps",
            "samples": ("cps2006_09s",),
            "variables": ("AGE",),
            "ddi_path": str(forced_ddi_path),
            "extract_id": 2,
            "request_kind": "variable_delta",
            "force": True,
        },
    )
    append_to_manifest(collection_dir, forced_record)

    parse_ipums_extracts(
        external_dir,
        bronze_dir,
        collection="cps",
        dictionaries_dir=reference_dir,
    )

    result = pd.read_parquet(bronze_path(bronze_dir, "cps", 2006)).sort_values("MONTH")
    assert set(result.columns) == {"YEAR", "MONTH", "AGE", "SEX"}
    assert result["SEX"].tolist() == [1, 2]  # untouched
    assert result["AGE"].tolist() == [99, 88]  # replaced by the forced extract

    dictionary = load_variable_dictionary(reference_dir, 2006)
    # force also overrides a drifted variable *definition*, not just bronze
    # values - otherwise the dictionary would keep describing AGE using the
    # bad prior pull's (possibly wrong) definition forever.
    assert dictionary["AGE"]["Description"] == "Age (corrected)"


@pytest.mark.parametrize(
    ("bad_entry", "reason"),
    [
        pytest.param(
            {"extraction_id": "cps_00002", "metadata": None},
            "missing_required_metadata_keys",
            id="metadata_scalar",
        ),
        pytest.param(
            {"extraction_id": "cps_00002", "metadata": {"collection": "cps"}},
            "missing_required_metadata_keys",
            id="metadata_missing_required_keys",
        ),
        pytest.param(
            {
                "extraction_id": "cps_00002",
                "metadata": {
                    "samples": ["cps2006_09s"],
                    "variables": ["AGE"],
                    "ddi_path": "/nonexistent/delta.xml",
                    "extract_id": 2,
                },
            },
            "no_file_path",
            id="entry_missing_file_path",
        ),
    ],
)
def test_malformed_manifest_entry_is_skipped_not_raised(
    tmp_path: Path, bad_entry: dict, reason: str
) -> None:
    # A hand-edited/truncated manifest can carry an entry with `metadata:`
    # missing or scalar - src.extractors.ipums.ipums_ddi.collection_flag_registry and
    # src.extractors.ipums.ipums_coverage.build_coverage already warn-and-skip this
    # rather than raise; _collection_manifest_entries must do the same
    # instead of aborting the whole pipeline run over one bad entry.
    data_root = tmp_path / "data"
    external_dir = data_root / "external" / "ipums"
    bronze_dir = data_root / "bronze" / "ipums"
    reference_dir = data_root / "reference" / "ipums" / "cps"
    collection_dir = external_dir / "cps"

    full_ddi_xml = _DDI_TEMPLATE.format(
        filename="full.dat", vars=_YEAR_VAR + _MONTH_VAR + _AGE_VAR + _SEX_VAR
    )
    full_data_path, full_ddi_path = _write_extract(
        collection_dir, "full", full_ddi_xml, _FULL_DAT_TEXT
    )
    full_record = build_extraction_record(
        source="ipums_api",
        extraction_id="cps_00001",
        file_path=full_data_path,
        metadata={
            "collection": "cps",
            "samples": ("cps2006_09s",),
            "variables": ("AGE", "SEX"),
            "ddi_path": str(full_ddi_path),
            "extract_id": 1,
            "request_kind": "new_samples",
            "force": False,
        },
    )
    append_to_manifest(collection_dir, full_record)

    # Simulate a hand-truncated manifest: append a malformed entry directly,
    # bypassing append_to_manifest (which always writes well-formed records).
    manifest_path = collection_dir / MANIFEST_FILENAME
    entries = read_manifest(collection_dir)
    entries.append(bad_entry)
    manifest_path.write_text(yaml.safe_dump(entries, sort_keys=False))

    with structlog.testing.capture_logs() as logs:
        bronze_paths = parse_ipums_extracts(
            external_dir,
            bronze_dir,
            collection="cps",
            dictionaries_dir=reference_dir,
        )

    assert bronze_paths == [bronze_path(bronze_dir, "cps", 2006)]
    result = pd.read_parquet(bronze_path(bronze_dir, "cps", 2006))
    assert set(result.columns) == {"YEAR", "MONTH", "AGE", "SEX"}
    # Skipped *loudly* - a silent skip makes a corrupted manifest look like a
    # short one, so the entry is never parsed and nothing says why.
    assert [
        entry["reason"]
        for entry in logs
        if entry["event"] == "ipums_manifest_entry_skipped"
    ] == [reason]


def _seed_full_extract(collection_dir: Path) -> None:
    ddi_xml = _DDI_TEMPLATE.format(
        filename="full.dat", vars=_YEAR_VAR + _MONTH_VAR + _AGE_VAR + _SEX_VAR
    )
    data_path, ddi_path = _write_extract(
        collection_dir, "full", ddi_xml, _FULL_DAT_TEXT
    )
    record = build_extraction_record(
        source="ipums_api",
        extraction_id="cps_00001",
        file_path=data_path,
        metadata={
            "collection": "cps",
            "samples": ("cps2006_09s",),
            "variables": ("AGE", "SEX"),
            "ddi_path": str(ddi_path),
            "extract_id": 1,
            "request_kind": "new_samples",
            "force": False,
        },
    )
    append_to_manifest(collection_dir, record)


def test_parse_follows_a_moved_external_directory(tmp_path: Path) -> None:
    """D-29: parsing works after data/external is renamed to data/raw."""
    data_root = tmp_path / "data"
    _seed_full_extract(data_root / "external" / "ipums" / "cps")
    (data_root / "external").rename(data_root / "raw")
    bronze_dir = data_root / "bronze" / "ipums"

    bronze_paths = parse_ipums_extracts(
        data_root / "raw" / "ipums",
        bronze_dir,
        collection="cps",
        dictionaries_dir=data_root / "reference" / "ipums" / "cps",
    )

    assert bronze_paths == [bronze_path(bronze_dir, "cps", 2006)]


def test_parse_follows_a_moved_directory_with_old_absolute_paths(
    tmp_path: Path,
) -> None:
    data_root = tmp_path / "data"
    collection_dir = data_root / "external" / "ipums" / "cps"
    _seed_full_extract(collection_dir)
    manifest_path = collection_dir / MANIFEST_FILENAME
    entries = read_manifest(collection_dir)
    entries[0]["file_path"] = str(collection_dir / entries[0]["file_path"])
    entries[0]["metadata"]["ddi_path"] = str(
        collection_dir / entries[0]["metadata"]["ddi_path"]
    )
    manifest_path.write_text(yaml.safe_dump(entries, sort_keys=False))
    (data_root / "external").rename(data_root / "raw")
    bronze_dir = data_root / "bronze" / "ipums"

    bronze_paths = parse_ipums_extracts(
        data_root / "raw" / "ipums",
        bronze_dir,
        collection="cps",
        dictionaries_dir=data_root / "reference" / "ipums" / "cps",
    )

    assert bronze_paths == [bronze_path(bronze_dir, "cps", 2006)]


def test_an_empty_file_path_entry_is_not_taken_as_the_directory(
    tmp_path: Path,
) -> None:
    external_dir = tmp_path / "data" / "external" / "ipums"
    collection_dir = external_dir / "cps"
    _seed_full_extract(collection_dir)
    manifest_path = collection_dir / MANIFEST_FILENAME
    entries = read_manifest(collection_dir)
    entries[0]["file_path"] = ""
    manifest_path.write_text(yaml.safe_dump(entries, sort_keys=False))

    with pytest.raises(RuntimeError, match="No downloaded IPUMS extract found"):
        parse_ipums_extracts(
            external_dir,
            tmp_path / "data" / "bronze" / "ipums",
            collection="cps",
            dictionaries_dir=tmp_path / "reference",
        )


def test_raises_when_no_manifest_entry_is_backed_by_files(tmp_path: Path) -> None:
    # An empty/absent manifest must raise rather than return [] - a silent
    # empty result reads as "already up to date" and hides a failed extract.
    data_root = tmp_path / "data"
    external_dir = data_root / "external" / "ipums"

    with pytest.raises(RuntimeError, match="No downloaded IPUMS extract found"):
        parse_ipums_extracts(
            external_dir,
            data_root / "bronze" / "ipums",
            collection="cps",
            dictionaries_dir=data_root / "reference" / "ipums" / "cps",
        )


def test_dictionaries_dir_routes_reads_and_writes_away_from_the_default(
    tmp_path: Path,
) -> None:
    # The injected directory must carry both halves: the dictionary is written
    # there, and bronze_coverage reads it back from there on the next run.
    data_root = tmp_path / "data"
    external_dir = data_root / "external" / "ipums"
    bronze_dir = data_root / "bronze" / "ipums"
    elsewhere = tmp_path / "elsewhere" / "dictionaries"
    collection_dir = external_dir / "cps"

    full_ddi_xml = _DDI_TEMPLATE.format(
        filename="full.dat", vars=_YEAR_VAR + _MONTH_VAR + _AGE_VAR + _SEX_VAR
    )
    data_path, ddi_path = _write_extract(
        collection_dir, "full", full_ddi_xml, _FULL_DAT_TEXT
    )
    append_to_manifest(
        collection_dir,
        build_extraction_record(
            source="ipums_api",
            extraction_id="cps_00001",
            file_path=data_path,
            metadata={
                "collection": "cps",
                "samples": ("cps2006_09s",),
                "variables": ("AGE", "SEX"),
                "ddi_path": str(ddi_path),
                "extract_id": 1,
                "request_kind": "new_samples",
                "force": False,
            },
        ),
    )

    parse_ipums_extracts(
        external_dir, bronze_dir, collection="cps", dictionaries_dir=elsewhere
    )

    # Written to the injected directory, not the settings-derived default.
    assert load_variable_dictionary(elsewhere, 2006)["AGE"]

    # Second run: coverage read back from `elsewhere` marks 2006 done, so
    # nothing is reparsed. This is the half that fails if only the write is
    # routed and bronze_coverage still reads the default.
    assert (
        parse_ipums_extracts(
            external_dir, bronze_dir, collection="cps", dictionaries_dir=elsewhere
        )
        == []
    )


def test_parse_ipums_extracts_calls_parse_to_bronze_with_expected_args(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Regression guard for a positional-arg mismatch that silently slipped
    # an unwanted 5th argument (extract_id) into a parse_to_bronze call -
    # asserting the exact arg list (not just that it was called) is what
    # would have caught it.
    data_root = tmp_path / "data"
    external_dir = data_root / "external" / "ipums"
    bronze_dir = data_root / "bronze" / "ipums"
    reference_dir = data_root / "reference" / "ipums" / "cps"
    collection_dir = external_dir / "cps"

    full_ddi_xml = _DDI_TEMPLATE.format(
        filename="full.dat", vars=_YEAR_VAR + _MONTH_VAR + _AGE_VAR + _SEX_VAR
    )
    data_path, ddi_path = _write_extract(
        collection_dir, "full", full_ddi_xml, _FULL_DAT_TEXT
    )
    record = build_extraction_record(
        source="ipums_api",
        extraction_id="cps_00001",
        file_path=data_path,
        metadata={
            "collection": "cps",
            "samples": ("cps2006_09s",),
            "variables": ("AGE", "SEX"),
            "ddi_path": str(ddi_path),
            "extract_id": 1,
            "request_kind": "new_samples",
            "force": False,
        },
    )
    append_to_manifest(collection_dir, record)

    calls: list[tuple] = []

    def fake_parse_to_bronze(
        data_path: Path,
        ddi_path: Path,
        collection: str,
        bronze_dir: Path,
        *,
        replace: bool = False,
        years=None,
    ):
        calls.append((data_path, ddi_path, collection, bronze_dir, replace, years))
        return [bronze_path(bronze_dir, collection, 2006)]

    monkeypatch.setattr(
        "src.pipelines.ipums_parse_pipeline.parse_to_bronze", fake_parse_to_bronze
    )

    parse_ipums_extracts(
        external_dir,
        bronze_dir,
        collection="cps",
        dictionaries_dir=reference_dir,
    )

    # The write-guarding kwargs are part of the call contract: defaulting
    # either of them at the call site is how a year gets overwritten.
    assert calls == [(data_path, ddi_path, "cps", bronze_dir, False, None)]


# --- Data quality flags reaching bronze -------------------------------------
#
# IPUMS attaches a flag column to every requested variable that has one. A
# "new_samples" pull carries them into bronze automatically (parse_to_bronze
# writes the whole file), but a "variable_delta" merge keeps only the columns
# it is told about - so the flags have to be named explicitly or they are
# dropped while sitting in the .dat.gz.

_DELTA_MERGE_KEYS: list[tuple[str, str, int]] = [
    ("YEAR", "Survey year", 4),
    ("MONTH", "Month", 2),
    ("SERIAL", "Household serial number", 3),
    ("PERNUM", "Person number in sample unit", 2),
]


def _seed_bronze_and_delta(
    tmp_path: Path,
    make_ddi_xml,
    make_fixed_width_dat,
    delta_vars: list[tuple[str, str, int]],
    requested: tuple[str, ...],
) -> tuple[Path, Path, Path]:
    """A bronze year written by a full pull, plus a pending delta entry."""
    data_root = tmp_path / "data"
    external_dir = data_root / "external" / "ipums"
    bronze_dir = data_root / "bronze" / "ipums"
    reference_dir = data_root / "reference" / "ipums" / "cps"
    collection_dir = external_dir / "cps"
    collection_dir.mkdir(parents=True, exist_ok=True)

    full_vars = [*_DELTA_MERGE_KEYS, ("AGE", "Age", 2), ("SEX", "Sex", 1)]
    full_rows = [[2006, 1, 1, 1, 25, 1], [2006, 2, 3, 1, 30, 2]]
    (collection_dir / "full.xml").write_text(make_ddi_xml(full_vars), encoding="utf-8")
    (collection_dir / "full.dat.gz").write_bytes(
        make_fixed_width_dat(full_rows, full_vars)
    )
    append_to_manifest(
        collection_dir,
        build_extraction_record(
            source="ipums_api",
            extraction_id="cps_00001",
            file_path=collection_dir / "full.dat.gz",
            metadata={
                "collection": "cps",
                "samples": ("cps2006_09s",),
                "variables": ("AGE", "SEX"),
                "ddi_path": str(collection_dir / "full.xml"),
                "extract_id": 1,
                "request_kind": "new_samples",
                "force": False,
            },
        ),
    )

    delta_rows = [
        [2006, 1, 1, 1, *[7] * (len(delta_vars) - 4)],
        [2006, 2, 3, 1, *[8] * (len(delta_vars) - 4)],
    ]
    (collection_dir / "delta.xml").write_text(
        make_ddi_xml(delta_vars), encoding="utf-8"
    )
    (collection_dir / "delta.dat.gz").write_bytes(
        make_fixed_width_dat(delta_rows, delta_vars)
    )
    append_to_manifest(
        collection_dir,
        build_extraction_record(
            source="ipums_api",
            extraction_id="cps_00002",
            file_path=collection_dir / "delta.dat.gz",
            metadata={
                "collection": "cps",
                "samples": ("cps2006_09s",),
                "variables": requested,
                "ddi_path": str(collection_dir / "delta.xml"),
                "extract_id": 2,
                "request_kind": "variable_delta",
                "force": False,
            },
        ),
    )
    return external_dir, bronze_dir, reference_dir


def _run_parse(external_dir: Path, bronze_dir: Path, reference_dir: Path) -> None:
    parse_ipums_extracts(
        external_dir,
        bronze_dir,
        collection="cps",
        dictionaries_dir=reference_dir,
    )


def test_variable_delta_merge_includes_quality_flag_columns(
    tmp_path: Path, make_ddi_xml, make_fixed_width_dat
) -> None:
    delta_vars = [
        *_DELTA_MERGE_KEYS,
        ("INCWAGE", "Wage income", 6),
        ("QINCWAGE", "Data quality flag for INCWAGE", 1),
    ]
    external_dir, bronze_dir, reference_dir = _seed_bronze_and_delta(
        tmp_path,
        make_ddi_xml,
        make_fixed_width_dat,
        delta_vars,
        requested=("INCWAGE",),
    )

    _run_parse(external_dir, bronze_dir, reference_dir)

    columns = set(pd.read_parquet(bronze_path(bronze_dir, "cps", 2006)).columns)
    assert "INCWAGE" in columns
    # The flag was never in the request's `variables` - it has to come from
    # the codebook or it is silently lost.
    assert "QINCWAGE" in columns


def test_variable_delta_merge_includes_topcode_flag_column(
    tmp_path: Path, make_ddi_xml, make_fixed_width_dat
) -> None:
    delta_vars = [
        *_DELTA_MERGE_KEYS,
        ("INCFARM", "Farm income", 6),
        ("TINCFARM", "Topcode Flag for INCFARM", 1),
    ]
    external_dir, bronze_dir, reference_dir = _seed_bronze_and_delta(
        tmp_path,
        make_ddi_xml,
        make_fixed_width_dat,
        delta_vars,
        requested=("INCFARM",),
    )

    _run_parse(external_dir, bronze_dir, reference_dir)

    columns = set(pd.read_parquet(bronze_path(bronze_dir, "cps", 2006)).columns)
    assert "TINCFARM" in columns


def test_variable_delta_merge_still_drops_untouched_technical_columns(
    tmp_path: Path, make_ddi_xml, make_fixed_width_dat
) -> None:
    # ASECWT rides along in the delta extract but was not requested and is not
    # a flag; merging it would collide with what bronze already holds.
    delta_vars = [
        *_DELTA_MERGE_KEYS,
        ("ASECWT", "ASEC weight", 5),
        ("INCWAGE", "Wage income", 6),
        ("QINCWAGE", "Data quality flag for INCWAGE", 1),
    ]
    external_dir, bronze_dir, reference_dir = _seed_bronze_and_delta(
        tmp_path,
        make_ddi_xml,
        make_fixed_width_dat,
        delta_vars,
        requested=("INCWAGE",),
    )

    _run_parse(external_dir, bronze_dir, reference_dir)

    columns = set(pd.read_parquet(bronze_path(bronze_dir, "cps", 2006)).columns)
    assert "QINCWAGE" in columns
    assert "ASECWT" not in columns


def test_variable_delta_outside_the_contract_is_merged(
    tmp_path: Path, make_ddi_xml, make_fixed_width_dat
) -> None:
    # D-96: a research may add a variable the bronze contract does not name.
    external_dir, bronze_dir, reference_dir = _seed_bronze_and_delta(
        tmp_path,
        make_ddi_xml,
        make_fixed_width_dat,
        [*_DELTA_MERGE_KEYS, ("NEWVAR", "Outside the contract", 1)],
        requested=("NEWVAR",),
    )

    parse_ipums_extracts(
        external_dir,
        bronze_dir,
        collection="cps",
        dictionaries_dir=reference_dir,
        expected_columns=["YEAR", "MONTH", "SERIAL", "PERNUM", "AGE", "SEX"],
    )

    bronze = pd.read_parquet(bronze_path(bronze_dir, "cps", 2006))
    assert bronze["NEWVAR"].tolist() == [7, 8]
    assert bronze.drop(columns="NEWVAR").to_dict("list") == {
        "YEAR": [2006, 2006],
        "MONTH": [1, 2],
        "SERIAL": [1, 3],
        "PERNUM": [1, 1],
        "AGE": [25, 30],
        "SEX": [1, 2],
    }


def test_variable_delta_dictionary_records_only_merged_columns(
    tmp_path: Path, make_ddi_xml, make_fixed_width_dat
) -> None:
    # The reference dictionary is read back as the record of what bronze holds
    # (bronze_coverage). If it claims columns the merge dropped, the entry is
    # reported as covered and can never be reprocessed to add them.
    delta_vars = [
        *_DELTA_MERGE_KEYS,
        ("ASECWT", "ASEC weight", 5),
        ("INCWAGE", "Wage income", 6),
        ("QINCWAGE", "Data quality flag for INCWAGE", 1),
    ]
    external_dir, bronze_dir, reference_dir = _seed_bronze_and_delta(
        tmp_path,
        make_ddi_xml,
        make_fixed_width_dat,
        delta_vars,
        requested=("INCWAGE",),
    )

    _run_parse(external_dir, bronze_dir, reference_dir)

    dictionary = load_variable_dictionary(reference_dir, 2006)
    parquet_columns = set(pd.read_parquet(bronze_path(bronze_dir, "cps", 2006)).columns)
    assert "QINCWAGE" in dictionary
    assert "ASECWT" not in dictionary
    assert set(dictionary) <= parquet_columns


def test_variable_delta_is_reprocessed_when_only_its_flag_is_missing(
    tmp_path: Path, make_ddi_xml, make_fixed_width_dat
) -> None:
    # The regression that made the flag gap unbackfillable: with the entry's
    # column set taken from `variables` alone, a bronze file already holding
    # INCWAGE but not QINCWAGE looked fully covered and was skipped forever.
    delta_vars = [
        *_DELTA_MERGE_KEYS,
        ("INCWAGE", "Wage income", 6),
        ("QINCWAGE", "Data quality flag for INCWAGE", 1),
    ]
    external_dir, bronze_dir, reference_dir = _seed_bronze_and_delta(
        tmp_path,
        make_ddi_xml,
        make_fixed_width_dat,
        delta_vars,
        requested=("INCWAGE",),
    )
    # Pretend a previous (pre-fix) run merged INCWAGE but not its flag.
    save_variable_dictionary(
        {"YEAR": {}, "MONTH": {}, "AGE": {}, "SEX": {}, "INCWAGE": {}},
        reference_dir,
        2006,
    )

    _run_parse(external_dir, bronze_dir, reference_dir)

    columns = set(pd.read_parquet(bronze_path(bronze_dir, "cps", 2006)).columns)
    assert "QINCWAGE" in columns


def test_unparseable_delta_ddi_surfaces_rather_than_half_merging(
    tmp_path: Path, make_ddi_xml, make_fixed_width_dat
) -> None:
    delta_vars = [
        *_DELTA_MERGE_KEYS,
        ("INCWAGE", "Wage income", 6),
        ("QINCWAGE", "Data quality flag for INCWAGE", 1),
    ]
    external_dir, bronze_dir, reference_dir = _seed_bronze_and_delta(
        tmp_path,
        make_ddi_xml,
        make_fixed_width_dat,
        delta_vars,
        requested=("INCWAGE",),
    )
    (external_dir / "cps" / "delta.xml").write_text("<codeBook/>")

    # Column selection falls back to the requested list (merge_column_names
    # with no summary), but merge_variables_into_bronze needs the same
    # codebook to read the fixed-width data at all - so an unreadable DDI
    # fails loudly instead of quietly writing a year with missing columns.
    with pytest.raises(Exception):
        _run_parse(external_dir, bronze_dir, reference_dir)


# --- Guarding an existing bronze year ---------------------------------------
#
# Bronze is keyed by YEAR, but IPUMS samples are the real grain: cps2006_03s
# (March ASEC) and cps2006_09s (September Basic Monthly) both land on 2006.
# A "new_samples" entry is written whole, so the second one to arrive used to
# replace everything the first had written.


def _seed_year_and_pending_entry(
    tmp_path: Path,
    make_ddi_xml,
    make_fixed_width_dat,
    pending_vars: list[tuple[str, str, int]],
    pending_requested: tuple[str, ...],
    bronze_vars: list[tuple[str, str, int]] | None = None,
) -> tuple[Path, Path, Path]:
    """A bronze 2006 already written, plus a pending new_samples entry for it."""
    data_root = tmp_path / "data"
    external_dir = data_root / "external" / "ipums"
    bronze_dir = data_root / "bronze" / "ipums"
    reference_dir = data_root / "reference" / "ipums" / "cps"
    collection_dir = external_dir / "cps"
    collection_dir.mkdir(parents=True, exist_ok=True)

    if bronze_vars is None:
        bronze_vars = [("YEAR", "Survey year", 4), ("AGE", "Age", 2), ("SEX", "Sex", 1)]
    (collection_dir / "wide.xml").write_text(
        make_ddi_xml(bronze_vars), encoding="utf-8"
    )
    (collection_dir / "wide.dat.gz").write_bytes(
        make_fixed_width_dat([[2006, *[1] * (len(bronze_vars) - 1)]], bronze_vars)
    )
    parse_to_bronze(
        collection_dir / "wide.dat.gz", collection_dir / "wide.xml", "cps", bronze_dir
    )

    (collection_dir / "narrow.xml").write_text(
        make_ddi_xml(pending_vars), encoding="utf-8"
    )
    (collection_dir / "narrow.dat.gz").write_bytes(
        make_fixed_width_dat([[2006, *[9] * (len(pending_vars) - 1)]], pending_vars)
    )
    append_to_manifest(
        collection_dir,
        build_extraction_record(
            source="ipums_api",
            extraction_id="cps_00099",
            file_path=collection_dir / "narrow.dat.gz",
            metadata={
                "collection": "cps",
                "samples": ("cps2006_09s",),
                "variables": pending_requested,
                "ddi_path": str(collection_dir / "narrow.xml"),
                "extract_id": 99,
                "request_kind": "new_samples",
                "force": False,
            },
        ),
    )
    return external_dir, bronze_dir, reference_dir


def test_new_samples_entry_refused_when_year_exists_and_replace_is_false(
    tmp_path: Path, make_ddi_xml, make_fixed_width_dat
) -> None:
    # The entry brings SEX, which bronze 2006 lacks, so it is genuinely
    # pending - and writing it would still replace the whole year.
    external_dir, bronze_dir, reference_dir = _seed_year_and_pending_entry(
        tmp_path,
        make_ddi_xml,
        make_fixed_width_dat,
        [("YEAR", "Survey year", 4), ("AGE", "Age", 2), ("SEX", "Sex", 1)],
        ("AGE", "SEX"),
        bronze_vars=[("YEAR", "Survey year", 4), ("AGE", "Age", 2)],
    )
    before = bronze_path(bronze_dir, "cps", 2006).read_bytes()

    with structlog.testing.capture_logs() as logs:
        parse_ipums_extracts(
            external_dir,
            bronze_dir,
            collection="cps",
            dictionaries_dir=reference_dir,
            expected_columns={"YEAR", "AGE", "SEX"},
        )

    refusals = [log for log in logs if log["event"] == "ipums_parse_entry_refused"]
    assert [log["reason"] for log in refusals] == ["bronze_year_exists"]
    assert bronze_path(bronze_dir, "cps", 2006).read_bytes() == before


def test_new_samples_entry_with_foreign_columns_refused_under_replace(
    tmp_path: Path, make_ddi_xml, make_fixed_width_dat
) -> None:
    # The cps2006_09s regression: a Basic Monthly pull carries WTFINL, which
    # no ASEC year has, and must be refused even when overwriting is allowed.
    external_dir, bronze_dir, reference_dir = _seed_year_and_pending_entry(
        tmp_path,
        make_ddi_xml,
        make_fixed_width_dat,
        [("YEAR", "Survey year", 4), ("AGE", "Age", 2), ("WTFINL", "Weight", 2)],
        ("AGE",),
    )
    before = bronze_path(bronze_dir, "cps", 2006).read_bytes()

    with structlog.testing.capture_logs() as logs:
        parse_ipums_extracts(
            external_dir,
            bronze_dir,
            collection="cps",
            dictionaries_dir=reference_dir,
            replace=True,
        )

    refusals = [log for log in logs if log["event"] == "ipums_parse_entry_refused"]
    assert [log["reason"] for log in refusals] == ["unexpected_columns"]
    assert refusals[0]["unexpected"] == ["WTFINL"]
    assert bronze_path(bronze_dir, "cps", 2006).read_bytes() == before


def test_coverage_comes_from_bronze_parquet_not_the_dictionary(
    tmp_path: Path, make_ddi_xml, make_fixed_width_dat
) -> None:
    # A dictionary accumulates and never shrinks, so a year whose parquet was
    # overwritten by a narrow extract still has a wide dictionary. Reading
    # coverage from it made the damaged year look covered and skipped it
    # forever - which is why the 2006 damage could not be repaired in place.
    external_dir, bronze_dir, reference_dir = _seed_year_and_pending_entry(
        tmp_path,
        make_ddi_xml,
        make_fixed_width_dat,
        [("YEAR", "Survey year", 4), ("AGE", "Age", 2), ("SEX", "Sex", 1)],
        ("AGE", "SEX"),
    )
    # Bronze 2006 really holds YEAR/AGE/SEX; make the dictionary claim more.
    save_variable_dictionary(
        {name: {"Description": name} for name in ("YEAR", "AGE", "SEX", "EDUC")},
        reference_dir,
        2006,
    )
    narrow = bronze_path(bronze_dir, "cps", 2006)
    pd.DataFrame({"YEAR": [2006], "AGE": [9]}).to_parquet(narrow, index=False)

    with structlog.testing.capture_logs() as logs:
        parse_ipums_extracts(
            external_dir,
            bronze_dir,
            collection="cps",
            dictionaries_dir=reference_dir,
            replace=True,
            expected_columns={"YEAR", "AGE", "SEX"},
        )

    # The entry was processed rather than dismissed as already covered.
    assert not [
        log for log in logs if log["event"] == "ipums_parse_entry_already_covered"
    ]
    assert set(pd.read_parquet(narrow).columns) == {"YEAR", "AGE", "SEX"}


def test_years_filter_skips_entries_that_do_not_intersect_it(
    tmp_path: Path, make_ddi_xml, make_fixed_width_dat
) -> None:
    external_dir, bronze_dir, reference_dir = _seed_year_and_pending_entry(
        tmp_path,
        make_ddi_xml,
        make_fixed_width_dat,
        [("YEAR", "Survey year", 4), ("AGE", "Age", 2)],
        ("AGE",),
    )

    with structlog.testing.capture_logs() as logs:
        parse_ipums_extracts(
            external_dir,
            bronze_dir,
            collection="cps",
            dictionaries_dir=reference_dir,
            years=[1999],
        )

    skipped = [log for log in logs if log["event"] == "ipums_parse_entry_skipped"]
    assert [log["reason"] for log in skipped] == ["outside_years_filter"]


def test_deviating_year_is_reported_after_the_run(
    tmp_path: Path, make_ddi_xml, make_fixed_width_dat
) -> None:
    external_dir, bronze_dir, reference_dir = _seed_year_and_pending_entry(
        tmp_path,
        make_ddi_xml,
        make_fixed_width_dat,
        [("YEAR", "Survey year", 4), ("AGE", "Age", 2)],
        ("AGE",),
    )

    with structlog.testing.capture_logs() as logs:
        parse_ipums_extracts(
            external_dir,
            bronze_dir,
            collection="cps",
            dictionaries_dir=reference_dir,
            expected_columns={"YEAR", "AGE", "SEX", "EDUC"},
        )

    deviations = [
        log for log in logs if log["event"] == "ipums_bronze_column_deviation"
    ]
    assert [log["year"] for log in deviations] == [2006]
    assert deviations[0]["missing"] == ["EDUC"]


# --- Repairing a damaged year ------------------------------------------------


def test_repair_bronze_years_rebuilds_the_damaged_year_and_prunes_its_dictionary(
    tmp_path: Path, make_ddi_xml, make_fixed_width_dat
) -> None:
    # A miniature of the real 2006 case: a wide pull built the years, a
    # wrong-grain entry replaced one of them, and the repair has to replay
    # the wide pull for that year alone while still refusing the entry that
    # caused the damage.
    data_root = tmp_path / "data"
    external_dir = data_root / "external" / "ipums"
    bronze_dir = data_root / "bronze" / "ipums"
    reference_dir = data_root / "reference" / "ipums" / "cps"
    collection_dir = external_dir / "cps"
    collection_dir.mkdir(parents=True, exist_ok=True)

    wide_vars = [("YEAR", "Survey year", 4), ("AGE", "Age", 2), ("SEX", "Sex", 1)]
    (collection_dir / "wide.xml").write_text(make_ddi_xml(wide_vars), encoding="utf-8")
    (collection_dir / "wide.dat.gz").write_bytes(
        make_fixed_width_dat([[2005, 25, 1], [2006, 30, 2], [2007, 41, 1]], wide_vars)
    )
    append_to_manifest(
        collection_dir,
        build_extraction_record(
            source="ipums_api",
            extraction_id="cps_00001",
            file_path=collection_dir / "wide.dat.gz",
            metadata={
                "collection": "cps",
                "samples": ("cps2005_03s", "cps2006_03s", "cps2007_03s"),
                "variables": ("AGE", "SEX"),
                "ddi_path": str(collection_dir / "wide.xml"),
                "extract_id": 1,
                "request_kind": "new_samples",
                "force": False,
            },
        ),
    )

    # A wrong-grain entry for 2006 only, carrying a column no year has.
    foreign_vars = [("YEAR", "Survey year", 4), ("WTFINL", "Weight", 2)]
    (collection_dir / "foreign.xml").write_text(
        make_ddi_xml(foreign_vars), encoding="utf-8"
    )
    (collection_dir / "foreign.dat.gz").write_bytes(
        make_fixed_width_dat([[2006, 77]], foreign_vars)
    )
    append_to_manifest(
        collection_dir,
        build_extraction_record(
            source="ipums_api",
            extraction_id="cps_00002",
            file_path=collection_dir / "foreign.dat.gz",
            metadata={
                "collection": "cps",
                "samples": ("cps2006_09s",),
                "variables": ("WTFINL",),
                "ddi_path": str(collection_dir / "foreign.xml"),
                "extract_id": 2,
                "request_kind": "new_samples",
                "force": False,
            },
        ),
    )

    parse_ipums_extracts(
        external_dir, bronze_dir, collection="cps", dictionaries_dir=reference_dir
    )
    # Simulate the damage the guard now prevents: 2006 replaced wholesale by
    # the wrong-grain extract, with its dictionary left claiming the old set.
    pd.DataFrame({"YEAR": [2006], "WTFINL": [77]}).to_parquet(
        bronze_path(bronze_dir, "cps", 2006), index=False
    )
    save_variable_dictionary({"WTFINL": {"Description": "Weight"}}, reference_dir, 2006)
    untouched_2005 = bronze_path(bronze_dir, "cps", 2005).read_bytes()
    assert check_bronze_columns(bronze_dir, "cps") != {}

    repair_bronze_years(
        external_dir, bronze_dir, collection="cps", dictionaries_dir=reference_dir
    )

    assert check_bronze_columns(bronze_dir, "cps") == {}
    repaired = pd.read_parquet(bronze_path(bronze_dir, "cps", 2006))
    assert set(repaired.columns) == {"YEAR", "AGE", "SEX"}
    assert repaired["AGE"].tolist() == [30]
    # The other years were never rewritten.
    assert bronze_path(bronze_dir, "cps", 2005).read_bytes() == untouched_2005
    # And the dictionary no longer claims a column the year does not have.
    assert "WTFINL" not in load_variable_dictionary(reference_dir, 2006)


def test_repair_bronze_years_is_a_noop_when_every_year_conforms(
    tmp_path: Path, make_ddi_xml, make_fixed_width_dat
) -> None:
    # Two years share a shape, so the modal set is a real vote rather than one
    # year agreeing with itself. 2006 is wider: a superset is not a deviation.
    data_root = tmp_path / "data"
    external_dir = data_root / "external" / "ipums"
    bronze_dir = data_root / "bronze" / "ipums"
    reference_dir = data_root / "reference" / "ipums" / "cps"
    collection_dir = external_dir / "cps"
    collection_dir.mkdir(parents=True, exist_ok=True)

    # Adding fake data two more years
    modal_vars = [("YEAR", "Survey year", 4), ("AGE", "Age", 2), ("SEX", "Sex", 1)]
    (collection_dir / "modal.xml").write_text(
        make_ddi_xml(modal_vars), encoding="utf-8"
    )
    (collection_dir / "modal.dat.gz").write_bytes(
        make_fixed_width_dat([[2005, 25, 1], [2007, 41, 1]], modal_vars)
    )

    # appending fake manifest for two more years
    append_to_manifest(
        collection_dir,
        build_extraction_record(
            source="ipums_api",
            extraction_id="cps_00001",
            file_path=collection_dir / "modal.dat.gz",
            metadata={
                "collection": "cps",
                "samples": ("cps2005_03s", "cps2007_03s"),
                "variables": ("AGE", "SEX"),
                "ddi_path": str(collection_dir / "modal.xml"),
                "extract_id": 1,
                "request_kind": "new_samples",
                "force": False,
            },
        ),
    )

    # Widening 2006 data with EDUC
    wider_vars = [*modal_vars, ("EDUC", "Education", 2)]
    (collection_dir / "wider.xml").write_text(
        make_ddi_xml(wider_vars), encoding="utf-8"
    )
    (collection_dir / "wider.dat.gz").write_bytes(
        make_fixed_width_dat([[2006, 30, 2, 11]], wider_vars)
    )
    append_to_manifest(
        collection_dir,
        build_extraction_record(
            source="ipums_api",
            extraction_id="cps_00002",
            file_path=collection_dir / "wider.dat.gz",
            metadata={
                "collection": "cps",
                "samples": ("cps2006_03s",),
                "variables": ("AGE", "SEX", "EDUC"),
                "ddi_path": str(collection_dir / "wider.xml"),
                "extract_id": 2,
                "request_kind": "new_samples",
                "force": False,
            },
        ),
    )

    # run parsing
    parse_ipums_extracts(
        external_dir, bronze_dir, collection="cps", dictionaries_dir=reference_dir
    )
    years = (2005, 2006, 2007)
    before_bronze = {
        year: bronze_path(bronze_dir, "cps", year).read_bytes() for year in years
    }
    before_dicts = {
        year: (reference_dir / f"{year}.json").read_bytes() for year in years
    }

    with structlog.testing.capture_logs() as logs:
        assert (
            repair_bronze_years(
                external_dir,
                bronze_dir,
                collection="cps",
                dictionaries_dir=reference_dir,
            )
            == []
        )

    assert [log["event"] for log in logs] == ["ipums_bronze_repair_skipped"]
    assert {
        year: bronze_path(bronze_dir, "cps", year).read_bytes() for year in years
    } == before_bronze
    assert {
        year: (reference_dir / f"{year}.json").read_bytes() for year in years
    } == before_dicts


def test_repair_bronze_years_raises_when_a_targeted_year_still_deviates(
    tmp_path: Path, make_ddi_xml, make_fixed_width_dat, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A repair that silently half-worked is worse than one that fails loudly.
    external_dir, bronze_dir, reference_dir = _seed_year_and_pending_entry(
        tmp_path,
        make_ddi_xml,
        make_fixed_width_dat,
        [("YEAR", "Survey year", 4), ("AGE", "Age", 2)],
        ("AGE",),
    )
    monkeypatch.setattr(
        "src.pipelines.ipums_parse_pipeline.parse_ipums_extracts",
        lambda *args, **kwargs: [],
    )

    with pytest.raises(RuntimeError, match="deviating from the expected columns"):
        repair_bronze_years(
            external_dir,
            bronze_dir,
            collection="cps",
            years=[2006],
            expected_columns={"YEAR", "AGE", "SEX", "EDUC"},
            dictionaries_dir=reference_dir,
        )


@pytest.mark.parametrize(
    "empty",
    [
        pytest.param(set(), id="set"),
        pytest.param([], id="list"),
        pytest.param((), id="tuple"),
        pytest.param("", id="str"),
    ],
)
def test_repair_bronze_years_refuses_an_empty_expected_columns(
    tmp_path: Path, make_ddi_xml, make_fixed_width_dat, empty: Collection[str]
) -> None:
    # Cannot repair anything from empty expected columns
    external_dir, bronze_dir, reference_dir = _seed_year_and_pending_entry(
        tmp_path,
        make_ddi_xml,
        make_fixed_width_dat,
        [("YEAR", "Survey year", 4), ("WTFINL", "Weight", 2)],
        ("WTFINL",),
        bronze_vars=[("YEAR", "Survey year", 4), ("AGE", "Age", 2)],
    )
    before = bronze_path(bronze_dir, "cps", 2006).read_bytes()

    with pytest.raises(ValueError, match="expected_columns is empty"):
        repair_bronze_years(
            external_dir,
            bronze_dir,
            collection="cps",
            years=[2006],
            expected_columns=empty,
            dictionaries_dir=reference_dir,
        )

    # Refused before anything was parsed, not after.
    assert bronze_path(bronze_dir, "cps", 2006).read_bytes() == before


def test_repair_raises_when_a_targeted_year_has_no_bronze_file(
    tmp_path: Path, make_ddi_xml, make_fixed_width_dat
) -> None:
    external_dir, bronze_dir, reference_dir = _seed_year_and_pending_entry(
        tmp_path,
        make_ddi_xml,
        make_fixed_width_dat,
        [("YEAR", "Survey year", 4), ("WTFINL", "Weight", 2)],
        ("WTFINL",),
        bronze_vars=[("YEAR", "Survey year", 4), ("AGE", "Age", 2)],
    )

    with pytest.raises(RuntimeError, match="2099: no bronze file"):
        repair_bronze_years(
            external_dir,
            bronze_dir,
            collection="cps",
            years=[2099],
            expected_columns={"YEAR", "AGE", "SEX"},
            dictionaries_dir=reference_dir,
        )


def test_repair_skips_an_empty_years_argument_without_touching_bronze(
    tmp_path: Path, make_ddi_xml, make_fixed_width_dat
) -> None:
    # `years=[]` means "no year", never "every year"
    external_dir, bronze_dir, reference_dir = _seed_year_and_pending_entry(
        tmp_path,
        make_ddi_xml,
        make_fixed_width_dat,
        [("YEAR", "Survey year", 4), ("WTFINL", "Weight", 2)],
        ("WTFINL",),
        bronze_vars=[("YEAR", "Survey year", 4), ("AGE", "Age", 2)],
    )
    before = bronze_path(bronze_dir, "cps", 2006).read_bytes()

    with structlog.testing.capture_logs() as logs:
        assert (
            repair_bronze_years(
                external_dir,
                bronze_dir,
                collection="cps",
                expected_columns={"YEAR", "AGE", "SEX"},
                dictionaries_dir=reference_dir,
                years=[],
            )
            == []
        )
    assert [log["reason"] for log in logs] == ["empty_years_argument"]
    assert bronze_path(bronze_dir, "cps", 2006).read_bytes() == before


def test_check_bronze_columns_refuses_an_empty_expected_columns(
    tmp_path: Path, make_ddi_xml, make_fixed_width_dat
) -> None:
    # Read-only, so it cannot damage anything - but it would report a healthy
    # collection without having checked a single column.
    _, bronze_dir, _ = _seed_year_and_pending_entry(
        tmp_path,
        make_ddi_xml,
        make_fixed_width_dat,
        [("YEAR", "Survey year", 4), ("AGE", "Age", 2)],
        ("AGE",),
    )

    with pytest.raises(ValueError, match="expected_columns is empty"):
        check_bronze_columns(bronze_dir, "cps", expected_columns=set())
