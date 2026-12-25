"""`src/models/` stays pure: no other `src` package, `duckdb` or `dagster` (D-74)."""

import ast
from pathlib import Path

import pytest

MODELS_DIR = Path(__file__).parents[3] / "src" / "models"


def _forbidden_imports(source: str, package: str) -> list[str]:
    """Forbidden names imported by `source`, a file of the package `package`."""
    names = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                parts = package.split(".")
                parent = parts[: len(parts) - node.level + 1]
                base = ".".join([*parent, base] if base else parent)
            names += [f"{base}.{alias.name}" for alias in node.names]
    return [
        name
        for name in names
        if name.split(".")[0] in ("src", "duckdb", "dagster")
        and not name.startswith("src.models.")
    ]


@pytest.mark.parametrize(
    "line",
    [
        "import duckdb",
        "from dagster import asset",
        "import src.cleaning.base",
        "from src import pipelines",
        "from src.config.settings import Settings",
        "from .. import config",
        "from ..input_output.parquet import write_parquet",
        "def run(data):\n    import duckdb",
    ],
)
def test_checker_catches_a_violation(line):
    assert _forbidden_imports(line, "src.models")


@pytest.mark.parametrize(
    "line",
    [
        "import polars as pl",
        "from collections.abc import Mapping",
        "from src.models.common import weights",
        "from . import common",
        "from .common import weights",
    ],
)
def test_checker_allows(line):
    assert _forbidden_imports(line, "src.models") == []


def test_models_import_nothing_forbidden():
    files = sorted(MODELS_DIR.rglob("*.py"))
    assert files

    found = {}
    for path in files:
        package = ".".join(("src", "models", *path.relative_to(MODELS_DIR).parts[:-1]))
        if names := _forbidden_imports(path.read_text(), package):
            found[path.name] = names
    assert found == {}
