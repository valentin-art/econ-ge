from pathlib import Path
from zipfile import ZipFile

import pandas as pd
import pytest

from src.pipelines.cps_swap_pipeline import SWAP_ARCHIVE, parse_cps_swap


def _write_archive(raw_dir: Path, members: dict[str, int]) -> None:
    """A zip whose members hold only their year, for the stub reader."""
    with ZipFile(raw_dir / SWAP_ARCHIVE, "w") as archive:
        for name, year in members.items():
            archive.writestr(name, str(year))


@pytest.fixture(autouse=True)
def stub_sas_reader(monkeypatch):
    def read_sas(buffer, **kwargs):
        assert kwargs == {"format": "sas7bdat", "encoding": "latin-1"}
        year = buffer.read().decode()
        return pd.DataFrame(
            {
                "h_seq": [1.0],
                "pppos": ["41"],
                "asecyr": [year],
                "incsrc": ["wsal"],
                "incval": [float(year)],
            }
        )

    monkeypatch.setattr(pd, "read_sas", read_sas)


def test_writes_one_file_per_year_from_1994_to_2010(tmp_path):
    members = {f"Swap/EXSWAP{year}.SAS7BDAT": year for year in range(1988, 2011)}
    _write_archive(tmp_path, members)
    bronze_dir = tmp_path / "bronze"

    paths = parse_cps_swap(tmp_path, bronze_dir)

    assert paths == [bronze_dir / f"{year}.parquet" for year in range(1994, 2011)]
    assert sorted(bronze_dir.iterdir()) == paths
    last = pd.read_parquet(bronze_dir / "2010.parquet")
    assert last["survey_year"].tolist() == [2010]
    assert last["value"].tolist() == [2010.0]
    assert str(last["h_seq"].dtype) == str(last["pppos"].dtype) == "Int64"


def test_missing_archive_names_the_expected_path(tmp_path):
    with pytest.raises(FileNotFoundError) as error:
        parse_cps_swap(tmp_path, tmp_path / "bronze")

    assert str(tmp_path / SWAP_ARCHIVE) in str(error.value)


@pytest.mark.parametrize(
    "extra",
    [{}, {"a/exswap1994.sas7bdat": 1994, "b/exswap1994.sas7bdat": 1994}],
    ids=["absent", "twice"],
)
def test_a_year_needs_exactly_one_member(tmp_path, extra):
    _write_archive(tmp_path, {"exswap1995.sas7bdat": 1995} | extra)

    with pytest.raises(ValueError, match="expected one exswap1994"):
        parse_cps_swap(tmp_path, tmp_path / "bronze")
