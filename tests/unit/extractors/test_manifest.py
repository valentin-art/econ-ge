from pathlib import Path

import pytest
import structlog.testing
import yaml

from src.extractors.base import build_extraction_record
from src.extractors.manifest import (
    append_to_manifest,
    as_name_list,
    iter_valid_entries,
    read_manifest,
    resolve_manifest_path,
)


def _record(tmp_path: Path, name: str):
    file_path = tmp_path / name
    file_path.write_bytes(b"raw data")
    return build_extraction_record(
        source="bea_api",
        extraction_id=name,
        file_path=file_path,
        metadata={"table": name},
    )


def test_read_manifest_returns_empty_list_when_missing(tmp_path: Path) -> None:
    assert read_manifest(tmp_path) == []


def test_append_to_manifest_creates_and_appends(tmp_path: Path) -> None:
    record1 = _record(tmp_path, "FAAt201.parquet")
    append_to_manifest(tmp_path, record1)

    entries = read_manifest(tmp_path)
    assert len(entries) == 1
    assert entries[0]["extraction_id"] == "FAAt201.parquet"
    assert entries[0]["sha256"] == record1.sha256

    record2 = _record(tmp_path, "T11400.parquet")
    append_to_manifest(tmp_path, record2)

    entries = read_manifest(tmp_path)
    assert len(entries) == 2
    assert [e["extraction_id"] for e in entries] == [
        "FAAt201.parquet",
        "T11400.parquet",
    ]


def test_append_to_manifest_creates_missing_parent_dir(tmp_path: Path) -> None:
    nested_dir = tmp_path / "bea" / "FixedAssets"
    record = _record(tmp_path, "FAAt201.parquet")

    manifest_path = append_to_manifest(nested_dir, record)

    assert manifest_path.exists()
    assert read_manifest(nested_dir) != []


# --- resolve_manifest_path / relative paths (D-29) --------------------------


def test_resolve_manifest_path_joins_a_relative_value_to_the_directory(
    tmp_path: Path,
) -> None:
    d = tmp_path / "cps"

    assert resolve_manifest_path(d, "cps_00030.dat.gz") == d / "cps_00030.dat.gz"


def test_resolve_manifest_path_keeps_an_existing_absolute_path(tmp_path: Path) -> None:
    other = tmp_path / "other" / "x.dat.gz"
    other.parent.mkdir()
    other.write_bytes(b"x")

    assert resolve_manifest_path(tmp_path / "cps", str(other)) == other


def test_resolve_manifest_path_finds_a_moved_file_by_name(tmp_path: Path) -> None:
    d = tmp_path / "cps"
    d.mkdir()
    (d / "cps_00030.dat.gz").write_bytes(b"x")
    old = "/old/data/external/ipums/cps/cps_00030.dat.gz"

    assert resolve_manifest_path(d, old) == d / "cps_00030.dat.gz"


def test_resolve_manifest_path_keeps_a_missing_absolute_path(tmp_path: Path) -> None:
    d = tmp_path / "cps"
    d.mkdir()
    old = "/old/data/external/ipums/cps/cps_00030.dat.gz"

    assert resolve_manifest_path(d, old) == Path(old)


@pytest.mark.parametrize("value", ["", None, 5])
def test_resolve_manifest_path_rejects_an_unusable_value(
    tmp_path: Path, value: object
) -> None:
    assert resolve_manifest_path(tmp_path, value) is None


def _written_entry(source_dir: Path, file_path: Path, metadata: dict) -> dict:
    file_path.parent.mkdir(parents=True, exist_ok=True)
    file_path.write_bytes(b"raw data")
    record = build_extraction_record(
        source="x", extraction_id="e1", file_path=file_path, metadata=metadata
    )
    append_to_manifest(source_dir, record)
    return read_manifest(source_dir)[0]


def test_append_writes_ipums_paths_relative_to_the_directory(tmp_path: Path) -> None:
    d = tmp_path / "cps"

    entry = _written_entry(
        d, d / "cps_00030.dat.gz", {"ddi_path": str(d / "cps_00030.xml")}
    )

    assert entry["file_path"] == "cps_00030.dat.gz"
    assert entry["metadata"]["ddi_path"] == "cps_00030.xml"


def test_append_writes_a_nested_bea_path_relative(tmp_path: Path) -> None:
    entry = _written_entry(
        tmp_path, tmp_path / "FixedAssets" / "FAAt201.json", {"table": "FAAt201"}
    )

    assert entry["file_path"] == "FixedAssets/FAAt201.json"


def test_append_writes_the_cps_dictionary_path_relative(tmp_path: Path) -> None:
    entry = _written_entry(
        tmp_path,
        tmp_path / "cpsmw64.dat",
        {"sps_path": str(tmp_path / "dictionaries" / "cpsmw64_88.sps")},
    )

    assert entry["metadata"]["sps_path"] == "dictionaries/cpsmw64_88.sps"


def test_append_keeps_a_path_outside_the_directory_absolute(tmp_path: Path) -> None:
    d = tmp_path / "cps"
    outside = tmp_path / "elsewhere" / "x.dat.gz"

    entry = _written_entry(d, outside, {})

    assert entry["file_path"] == str(outside)


def test_append_never_rewrites_existing_entries(tmp_path: Path) -> None:
    d = tmp_path / "cps"
    d.mkdir()
    old = {
        "extraction_id": "old",
        "file_path": str(d / "x.dat.gz"),
        "metadata": {"ddi_path": str(d / "x.xml")},
    }
    (d / "_MANIFEST.yaml").write_text(yaml.safe_dump([old], sort_keys=False))
    new = d / "y.dat.gz"
    new.write_bytes(b"raw data")

    append_to_manifest(
        d,
        build_extraction_record(
            source="x", extraction_id="e2", file_path=new, metadata={}
        ),
    )

    entries = read_manifest(d)
    assert entries[0] == old
    assert entries[1]["file_path"] == "y.dat.gz"


def test_append_leaves_the_record_unchanged(tmp_path: Path) -> None:
    d = tmp_path / "cps"
    d.mkdir()
    file_path = d / "cps_00030.dat.gz"
    file_path.write_bytes(b"x")
    ddi = str(d / "cps_00030.xml")
    record = build_extraction_record(
        source="x",
        extraction_id="e1",
        file_path=file_path,
        metadata={"ddi_path": ddi},
    )

    append_to_manifest(d, record)

    assert record.file_path == file_path
    assert record.metadata["ddi_path"] == ddi


# --- as_name_list -----------------------------------------------------------


def test_as_name_list_accepts_a_list_or_a_tuple() -> None:
    assert as_name_list(["AGE", "SEX"]) == ["AGE", "SEX"]
    # extract() holds tuples in memory; only a YAML round trip makes them lists.
    assert as_name_list(("AGE", "SEX")) == ["AGE", "SEX"]
    # Empty is a valid list of names, and must stay distinguishable from None.
    assert as_name_list([]) == []


def test_as_name_list_rejects_a_bare_string() -> None:
    # The shape a hand-edited manifest produces: list("AGE") would silently
    # become ["A", "G", "E"] rather than being rejected.
    assert as_name_list("AGE") is None


def test_as_name_list_rejects_anything_that_is_not_all_names() -> None:
    assert as_name_list(["AGE", 2006]) is None
    assert as_name_list(2006) is None
    assert as_name_list(None) is None


# --- iter_valid_entries -----------------------------------------------------

_SOUND_ENTRY = {
    "file_path": "/data/cps_00001.dat.gz",
    "extraction_id": "cps_00001",
    "metadata": {"samples": ["cps2006_09s"], "variables": ["AGE"]},
}


@pytest.mark.parametrize(
    ("bad_entry", "reason"),
    [
        pytest.param(
            {"extraction_id": "cps_00002", "metadata": None},
            "metadata_not_a_mapping",
            id="metadata_not_a_mapping",
        ),
        pytest.param(
            "just-a-string",
            "metadata_not_a_mapping",
            id="entry_not_a_mapping",
        ),
        pytest.param(
            # Also missing file_path: metadata is checked first, so this pins
            # which of the two reasons is reported.
            {"extraction_id": "cps_00002", "metadata": {"samples": ["cps2007_09s"]}},
            "missing_metadata_keys",
            id="missing_metadata_keys",
        ),
        pytest.param(
            {"metadata": {"samples": ["cps2007_09s"], "variables": ["AGE"]}},
            "missing_entry_keys",
            id="missing_entry_keys",
        ),
    ],
)
def test_iter_valid_entries_skips_a_malformed_entry_with_its_reason(
    tmp_path: Path, bad_entry, reason: str
) -> None:
    """One warning per skipped entry, and the sound entry beside it still comes
    through - a caller must not lose a whole manifest to one bad row.
    """
    with structlog.testing.capture_logs() as logs:
        yielded = list(
            iter_valid_entries(
                tmp_path,
                required_entry_keys=("file_path", "extraction_id"),
                required_metadata_keys=("samples", "variables"),
                entries=[bad_entry, _SOUND_ENTRY],
            )
        )

    assert [entry for entry, _ in yielded] == [_SOUND_ENTRY]
    skipped = [entry for entry in logs if entry["event"] == "manifest_entry_skipped"]
    assert [entry["reason"] for entry in skipped] == [reason]


def test_iter_valid_entries_yields_metadata_alongside_the_entry(
    tmp_path: Path,
) -> None:
    entry, metadata = next(iter(iter_valid_entries(tmp_path, entries=[_SOUND_ENTRY])))

    assert entry is _SOUND_ENTRY
    assert metadata is _SOUND_ENTRY["metadata"]


def test_iter_valid_entries_reads_the_manifest_when_entries_is_none(
    tmp_path: Path,
) -> None:
    append_to_manifest(tmp_path, _record(tmp_path, "FAAt201.parquet"))

    yielded = list(iter_valid_entries(tmp_path, required_entry_keys=("extraction_id",)))

    assert [entry["extraction_id"] for entry, _ in yielded] == ["FAAt201.parquet"]


def test_iter_valid_entries_prefers_supplied_entries_over_the_file(
    tmp_path: Path,
) -> None:
    """`entries=` is how a caller that already read _MANIFEST.yaml avoids a
    second read; the file must not be consulted at all.
    """
    append_to_manifest(tmp_path, _record(tmp_path, "FAAt201.parquet"))

    yielded = list(iter_valid_entries(tmp_path, entries=[_SOUND_ENTRY]))

    assert [entry for entry, _ in yielded] == [_SOUND_ENTRY]


def test_iter_valid_entries_treats_an_empty_entries_list_as_empty(
    tmp_path: Path,
) -> None:
    """An empty supplied list means "nothing to iterate", not "fall back to the
    file" - the difference between `entries is not None` and `if entries`.
    """
    append_to_manifest(tmp_path, _record(tmp_path, "FAAt201.parquet"))

    assert list(iter_valid_entries(tmp_path, entries=[])) == []
