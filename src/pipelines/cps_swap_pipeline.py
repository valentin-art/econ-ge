"""Census swap values: the archive downloaded by hand to bronze parquet."""

from io import BytesIO
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

import structlog

from src.input_output.parquet import write_parquet
from src.parsers.cps.swap_values import read_swap_sas, tidy_swap_values

log = structlog.get_logger(__name__)

SWAP_ARCHIVE = "asec-incometopcodes-swappingmethod-corrected-110514.zip"
# The archive also holds earlier years, which are not read (D-107).
SWAP_YEARS = range(1994, 2011)


def _find_member(archive: ZipFile, name: str) -> str:
    """Member of `archive` with base name `name`, in any folder and letter case.

    Raises:
        ValueError: No member or more than one has that name.
    """
    matches = [
        member
        for member in archive.namelist()
        if PurePosixPath(member).name.lower() == name
    ]
    if len(matches) != 1:
        raise ValueError(f"{archive.filename}: expected one {name}, found {matches}")
    return matches[0]


def parse_cps_swap(raw_dir: Path, bronze_dir: Path) -> list[Path]:
    """Write `{year}.parquet` for every swap year of the archive in `raw_dir`.

    Args:
        raw_dir (Path): Folder that holds the archive.
        bronze_dir (Path): Folder of the parquet files.

    Returns:
        list[Path]: The written files, in year order.

    Raises:
        FileNotFoundError: The archive is not there.
        ValueError: A year is absent from the archive or its table is invalid.
    """
    archive_path = raw_dir / SWAP_ARCHIVE
    if not archive_path.exists():
        raise FileNotFoundError(f"Census swap archive not found: {archive_path}")

    paths = []
    with ZipFile(archive_path) as archive:
        for year in SWAP_YEARS:
            member = _find_member(archive, f"exswap{year}.sas7bdat")
            raw = read_swap_sas(BytesIO(archive.read(member)))
            tidy = tidy_swap_values(raw, year)
            paths.append(write_parquet(tidy, bronze_dir / f"{year}.parquet"))
            log.info("cps_swap_year_parsed", year=year, n_rows=len(tidy))
    return paths
