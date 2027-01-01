"""Typed application settings — read from environment / .env via pydantic-settings."""

from pathlib import Path

from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# Populate os.environ from .env (if present) before any Settings subclass reads
# it below:
#  - Makes BEA_API_KEY etc. available regardless of whether the caller's
#    shell has direnv active.
#  - Never overrides variables already set in the real environment.
load_dotenv()

_REPO_ROOT = Path(__file__).resolve().parents[2]


class DataPaths(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="DATA_")

    root: Path = Field(default=Path.home() / "projects/econ-ge/data")

    @property
    def raw(self) -> Path:
        return self.root / "raw"

    @property
    def bronze(self) -> Path:
        return self.root / "bronze"

    @property
    def silver(self) -> Path:
        return self.root / "silver"

    @property
    def reference(self) -> Path:
        return self.root / "reference"

    @property
    def model_input(self) -> Path:
        return self.root / "model_input"

    @property
    def outputs(self) -> Path:
        return self.root / "outputs"

    @property
    def warehouse(self) -> Path:
        return self.root / "warehouse"

    @property
    def duckdb_path(self) -> Path:
        """The DuckDB warehouse file. One writer at a time — see CLAUDE.md."""
        return self.warehouse / "econ_ge.duckdb"

    def cps_raw_dir(self, source: str) -> Path:
        """Raw zip/SPS storage for a CPS source, e.g. data/raw/cps/basic/."""
        return self.raw / "cps" / source

    def cps_raw_dictionaries_dir(self, source: str) -> Path:
        """Raw .sps dictionaries for a CPS source, e.g. data/raw/cps/mw/dictionaries/."""
        return self.cps_raw_dir(source) / "dictionaries"

    def cps_bronze_dir(self, source: str) -> Path:
        """Bronze parquet root for a CPS source, e.g. data/bronze/cps/basic/."""
        return self.bronze / "cps" / source

    def cps_clean_dictionaries_dir(self, source: str) -> Path:
        """Cleaned JSON variable dictionaries for a CPS source, e.g. data/reference/cps/mw/."""
        return self.reference / "cps" / source

    def ipums_bronze_dir(self, collection: str) -> Path:
        """Bronze parquet root for an IPUMS collection, e.g. data/bronze/ipums/cps/."""
        return self.bronze / "ipums" / collection

    def ipums_clean_dictionaries_dir(self, collection: str) -> Path:
        """Cleaned JSON variable dictionaries for an IPUMS collection, e.g. data/reference/ipums/cps/."""
        return self.reference / "ipums" / collection


class PsidRootError(ValueError):
    """PSID_ROOT breaks a rule; the message never quotes the path."""

    def __init__(self, problem: str, action: str) -> None:
        super().__init__(f"{problem}\nWhat to do: {action}")


class PsidPaths(BaseSettings):
    """The PSID folders, absolute and outside the repository (D-136); checked on use."""

    model_config = SettingsConfigDict(env_prefix="PSID_")

    # No default, and `DATA_ROOT` never stands in for it.
    root: str = ""

    @property
    def raw(self) -> Path:
        return self._folder("raw")

    @property
    def bronze(self) -> Path:
        return self._folder("bronze")

    def silver(self, research: str) -> Path:
        return self._folder(f"silver/{research}")

    def reports(self, research: str) -> Path:
        return self._folder(f"reports/{research}")

    def _folder(self, name: str) -> Path:
        if not self.root:
            raise PsidRootError(
                "PSID_ROOT is not set",
                "Write the full path of your PSID folder as PSID_ROOT in the file "
                ".env; .env.example shows how.",
            )
        root = Path(self.root)
        if not root.is_absolute():
            raise PsidRootError(
                "PSID_ROOT must be an absolute path",
                "Write the full path, starting with /, in the file .env.",
            )
        # Resolved, so that a symlink into the repository counts.
        folder = (root / name).resolve()
        if any(p.is_relative_to(_REPO_ROOT) for p in (root.resolve(), folder)):
            raise PsidRootError(
                "PSID_ROOT must be outside the repository",
                "Move the PSID folder out of the project and correct PSID_ROOT in the "
                "file .env.",
            )
        return folder


class Settings(BaseSettings):
    paths: DataPaths = DataPaths()
    psid: PsidPaths = PsidPaths()
    # Sibling of data/, not nested under DataPaths - holds versioned YAML +
    # crosswalk config for the src/cleaning/ methodology layer
    # (CleaningContext.from_config), not raw/bronze/silver data.
    cleaning_config_root: Path = Field(
        default=_REPO_ROOT / "config" / "cleaning",
        alias="CLEANING_CONFIG_ROOT",
    )
    # Sibling of cleaning_config_root - the expected bronze column set per
    # collection, read by src/config/parsing.py.
    parsing_config_root: Path = Field(
        default=_REPO_ROOT / "config" / "parsing",
        alias="PARSING_CONFIG_ROOT",
    )
    # One YAML per model run (D-74); not `model_...`, a prefix pydantic reserves.
    models_config_root: Path = Field(
        default=_REPO_ROOT / "config" / "models",
        alias="MODELS_CONFIG_ROOT",
    )
    # The tables of each research (D-100) and the dbt project they are written into.
    gold_config_root: Path = Field(
        default=_REPO_ROOT / "config" / "gold",
        alias="GOLD_CONFIG_ROOT",
    )
    dbt_root: Path = Field(default=_REPO_ROOT / "dbt", alias="DBT_ROOT")
    bea_api_key: str = Field(default="", alias="BEA_API_KEY")
    ipums_api_key: str = Field(default="", alias="IPUMS_API_KEY")
    cps_mw_base_url: str = Field(
        default="https://data.nber.org/mare_winship", alias="CPS_MW_BASE_URL"
    )
    cps_basic_base_url: str = Field(
        default="https://data.nber.org/cps-basic3/dat/", alias="CPS_BASIC_BASE_URL"
    )
    cps_basic_sps_base_url: str = Field(
        default="https://data.nber.org/cps-basic3/programs/",
        alias="CPS_BASIC_SPS_BASE_URL",
    )


settings = Settings()
