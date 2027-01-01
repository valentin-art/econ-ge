"""The bronze pipeline on synthetic archives (D-134, D-136, D-137)."""

import hashlib
import re
from pathlib import Path
from zipfile import ZipFile

import polars as pl
import pytest
import yaml

from src.config.psid_parsing import FileVariables, load_psid_variables
from src.config.settings import PsidRootError
from src.parsers.psid.setup_file import parse_setup
from src.pipelines.psid_bronze_pipeline import PARSER_VERSION, build_psid_bronze
from tests.unit.psid.conftest import with_advice

ROOT = Path(__file__).resolve().parents[3]
CONFIG = ROOT / "config" / "parsing" / "psid" / "variables.yaml"
SETUP_DIR = ROOT / "docs" / "psid" / "setup"

TWO_FILES = {
    "FAM1968": FileVariables(variables=("V1", "V2", "V9")),
    "FAM1969": FileVariables(variables=("V2",)),
}


def run(psid_root, variables=TWO_FILES, force=False):
    raw, bronze = psid_root / "raw", psid_root / "bronze"
    return list(build_psid_bronze(raw, bronze, variables, force))


def manifest_of(psid_root):
    path = psid_root / "bronze" / "_MANIFEST.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def state_of(psid_root):
    """Bytes and mtime of every file under bronze/."""
    return {
        path.name: (path.read_bytes(), path.stat().st_mtime_ns)
        for path in (psid_root / "bronze").iterdir()
    }


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_two_archives_make_two_parquet_files_and_entries(psid_root, make_archive):
    archive = make_archive("FAM1968")
    make_archive("FAM1969")

    assert run(psid_root) == [("FAM1968 pass", True), ("FAM1969 pass", True)]

    bronze = psid_root / "bronze"
    assert sorted(path.name for path in bronze.iterdir()) == [
        "FAM1968.parquet",
        "FAM1969.parquet",
        "_MANIFEST.yaml",
    ]
    frame = pl.read_parquet(bronze / "FAM1968.parquet")
    assert frame.to_dict(as_series=False) == {
        "V1": [1, 1, 1],
        "V2": [11111, 22222, 33333],
        "V9": ["ab", "ab", "ab"],
    }
    manifest = manifest_of(psid_root)
    assert list(manifest) == ["FAM1968", "FAM1969"]
    entry = manifest["FAM1968"]
    assert entry["archive"] == "fam1968.zip"
    assert entry["archive_sha256"] == sha256(archive)
    assert entry["ascii_file_date"] == "December 5, 2013"
    assert entry["parser_version"] == PARSER_VERSION
    assert entry["rows"] == 3
    assert entry["parquet_sha256"] == sha256(bronze / "FAM1968.parquet")
    assert len(entry["settings_hash"]) == 64
    assert list(entry["columns"]) == ["V1", "V2", "V9"]
    assert entry["columns"]["V2"] == {
        "type": "Int64",
        "start": 2,
        "end": 6,
        "label": "LABEL OF V2",
    }
    assert entry["columns"]["V9"]["type"] == "String"


def test_second_run_writes_nothing(psid_root, make_archive):
    make_archive("FAM1968")
    make_archive("FAM1969")
    run(psid_root)
    before = state_of(psid_root)

    lines = [line for line, _ in run(psid_root)]

    assert lines == ["FAM1968 unchanged", "FAM1969 unchanged"]
    assert state_of(psid_root) == before


def test_force_rebuilds_unchanged_files(psid_root, make_archive):
    make_archive()
    one = {"FAM1968": TWO_FILES["FAM1968"]}
    run(psid_root, one)

    assert run(psid_root, one, force=True) == [("FAM1968 pass", True)]


def test_changed_list_rebuilds_only_its_file(psid_root, make_archive):
    make_archive("FAM1968")
    make_archive("FAM1969")
    run(psid_root)
    changed = TWO_FILES | {"FAM1969": FileVariables(variables=("V2", "V1"))}

    lines = [line for line, _ in run(psid_root, changed)]

    assert lines == ["FAM1968 unchanged", "FAM1969 pass"]


@pytest.mark.parametrize("what", ["archive", "parser_version", "parquet", "missing"])
def test_each_change_rebuilds_the_file(psid_root, make_archive, monkeypatch, what):
    make_archive()
    one = {"FAM1968": TWO_FILES["FAM1968"]}
    run(psid_root, one)
    target = psid_root / "bronze" / "FAM1968.parquet"
    if what == "archive":
        make_archive(v2=("1", "2", "3"))
    elif what == "parser_version":
        monkeypatch.setattr(
            "src.pipelines.psid_bronze_pipeline.PARSER_VERSION", PARSER_VERSION + 1
        )
    elif what == "parquet":
        pl.DataFrame({"V1": [0]}).write_parquet(target)
    else:
        target.unlink()

    assert run(psid_root, one) == [("FAM1968 pass", True)]
    assert pl.read_parquet(target).height == 3


def test_one_file_run_keeps_the_other_entries(psid_root, make_archive):
    make_archive("FAM1968")
    make_archive("FAM1969")
    run(psid_root)
    before = manifest_of(psid_root)

    run(psid_root, {"FAM1969": TWO_FILES["FAM1969"]}, force=True)

    assert manifest_of(psid_root) == before


def test_failed_file_keeps_its_old_output_and_others_continue(psid_root, make_archive):
    make_archive("FAM1968")
    run(psid_root, {"FAM1968": TWO_FILES["FAM1968"]})
    target = psid_root / "bronze" / "FAM1968.parquet"
    old_bytes, old_entry = target.read_bytes(), manifest_of(psid_root)["FAM1968"]
    make_archive("FAM1968", v2=("1", "x", "3"))
    make_archive("FAM1969")

    assert run(psid_root) == [
        (with_advice("FAM1968 numeric V2 fail", "numeric"), False),
        ("FAM1969 pass", True),
    ]
    assert target.read_bytes() == old_bytes
    assert manifest_of(psid_root)["FAM1968"] == old_entry


def test_missing_archive_is_archive_present(psid_root):
    (psid_root / "raw").mkdir()

    assert run(psid_root, {"FAM1968": TWO_FILES["FAM1968"]}) == [
        (with_advice("FAM1968 archive_present fail", "archive_present"), False)
    ]
    assert not (psid_root / "bronze").exists()


@pytest.mark.parametrize(
    "names",
    [
        ["FAM1968.txt"],
        ["FAM1968.do"],
        ["FAM1968.do", "FAM1968.txt", "old/fam1968.TXT"],
        ["FAM1968.do", "FAM1968.txt", "old/FAM1968.do"],
        ["FAM1969.do", "FAM1968.txt"],
    ],
)
def test_archive_members(psid_root, make_archive, names):
    make_archive(members=dict.fromkeys(names, b""))

    assert run(psid_root, {"FAM1968": TWO_FILES["FAM1968"]}) == [
        (with_advice("FAM1968 archive_members fail", "archive_members"), False)
    ]
    assert not (psid_root / "bronze").exists()


def test_archive_is_read_without_extraction(psid_root, make_archive, monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("extracted")

    make_archive()
    monkeypatch.setattr(ZipFile, "extract", refuse)
    monkeypatch.setattr(ZipFile, "extractall", refuse)

    assert run(psid_root, {"FAM1968": TWO_FILES["FAM1968"]})[0][1]


def shorter(frame):
    return frame.head(1)


def renamed(frame):
    return frame.rename({"V1": "OTHER"})


def retyped(frame):
    return frame.with_columns(pl.col("V1").cast(pl.String))


def one_value(frame):
    first = pl.int_range(pl.len()) == 0
    return frame.with_columns(
        pl.when(first).then(pl.col("V1") + 1).otherwise("V1").alias("V1")
    )


@pytest.mark.parametrize("damage", [shorter, renamed, retyped, one_value])
def test_written_file_keeps_the_old_output(
    psid_root, make_archive, monkeypatch, damage
):
    make_archive()
    one = {"FAM1968": TWO_FILES["FAM1968"]}
    run(psid_root, one)
    before = state_of(psid_root)
    write = pl.DataFrame.write_parquet
    monkeypatch.setattr(
        pl.DataFrame,
        "write_parquet",
        lambda frame, path: write(damage(frame), path),
    )

    line = with_advice("FAM1968 written_file fail", "written_file")
    assert run(psid_root, one, force=True) == [(line, False)]
    assert state_of(psid_root) == before


def test_interrupted_run_keeps_finished_files(psid_root, make_archive, monkeypatch):
    make_archive("FAM1968")
    make_archive("FAM1969")
    lines = build_psid_bronze(psid_root / "raw", psid_root / "bronze", TWO_FILES)

    next(lines)

    assert list(manifest_of(psid_root)) == ["FAM1968"]


@pytest.mark.parametrize(
    "content",
    [
        b"- MARKER\n",
        b"a: [MARKER\n",
        b"\xffMARKER\n",
        b"FAM1968: MARKER\n",
        b"FAM1968: {}\nFAM1969:\n",
        b"when: 2023-02-30\n",
        b"",
    ],
)
def test_damaged_manifest_warns_and_is_built_again(psid_root, make_archive, content):
    make_archive()
    (psid_root / "bronze").mkdir()
    (psid_root / "bronze" / "_MANIFEST.yaml").write_bytes(content)

    warning = with_advice("_MANIFEST.yaml bronze_manifest warning", "bronze_manifest")
    assert run(psid_root, {"FAM1968": TWO_FILES["FAM1968"]}) == [
        (warning, True),
        ("FAM1968 pass", True),
    ]
    assert list(manifest_of(psid_root)) == ["FAM1968"]


def test_other_files_of_a_damaged_manifest_are_built_in_the_next_full_run(
    psid_root, make_archive
):
    make_archive("FAM1968")
    make_archive("FAM1969")
    run(psid_root)
    (psid_root / "bronze" / "_MANIFEST.yaml").write_text("- x\n", encoding="utf-8")

    run(psid_root, {"FAM1969": TWO_FILES["FAM1969"]})

    assert list(manifest_of(psid_root)) == ["FAM1969"]
    assert run(psid_root) == [("FAM1968 pass", True), ("FAM1969 unchanged", True)]


def test_a_manifest_that_cannot_be_read_is_not_damaged(psid_root, make_archive):
    make_archive()
    (psid_root / "bronze" / "_MANIFEST.yaml").mkdir(parents=True)

    with pytest.raises(OSError):
        run(psid_root)


def test_no_raw_folder_creates_nothing(psid_root):
    with pytest.raises(PsidRootError):
        run(psid_root)
    assert list(psid_root.iterdir()) == []


@pytest.mark.skipif(not SETUP_DIR.is_dir(), reason="no local PSID setup files")
def test_every_local_layout_passes(psid_root):
    variables = load_psid_variables(CONFIG)
    (psid_root / "raw").mkdir()
    for file, selected in variables.items():
        text = (SETUP_DIR / f"{file}.do").read_text(encoding="cp1252")
        text = re.sub(r"(\bRows\s*:\s*)\d+", r"\g<1>3", text)
        layout = parse_setup(text, file)
        record = "".join(
            ("1.5" if v.name in selected.decimals else "1").rjust(v.end - v.start + 1)
            for v in layout.variables
        )
        with ZipFile(psid_root / "raw" / f"{file.lower()}.zip", "w") as archive:
            archive.writestr(f"{file}.do", text.encode("cp1252"))
            archive.writestr(f"{file}.txt", f"{record}\r\n" * 3)

    lines = [line for line, _ in run(psid_root, variables)]

    assert lines == [f"{file} pass" for file in variables]
    assert len(lines) == 44
