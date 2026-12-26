"""`config/gold/*.yaml` -> the dbt models and tests in `generated/` (D-103)."""

from collections import Counter
from collections.abc import Collection
from dataclasses import dataclass, field
from pathlib import Path

import structlog
import yaml

from src.gold.tables import GoldFile, Table, parse_gold_file, select_sql

logger = structlog.get_logger(__name__)

GENERATED_DIR = Path("models") / "generated"
GENERATED_TESTS_DIR = Path("tests") / "generated"
TESTS_NAME = "_generated__models.yml"
RESEARCH_SOURCE = "silver_research"
_COMMAND = "uv run python -m src.jobs.build_gold_models"


class _UniqueKeyLoader(yaml.SafeLoader):
    """SafeLoader that does not let a repeated key replace the first one."""

    def construct_mapping(self, node, deep=False):
        counts = Counter(
            key.value for key, _ in node.value if isinstance(key, yaml.ScalarNode)
        )
        repeated = [key for key, count in counts.items() if count > 1]
        if repeated:
            line = node.start_mark.line + 1
            raise ValueError(
                f"key written twice: {repeated[0]} (mapping at line {line})"
            )
        return super().construct_mapping(node, deep)


@dataclass
class _Staged:
    """What the tables reading one generated view need of its silver folder."""

    origins: list[str] = field(default_factory=list)
    columns: dict[str, str] = field(default_factory=dict)  # lower case -> column
    flags: set[str] = field(default_factory=set)  # lower case

    def add(self, origin: str, table: Table) -> None:
        self.origins.append(origin)
        for column in table.used_columns():
            self.columns.setdefault(column.lower(), column)
        self.flags.update(column.lower() for column in table.flag_columns())


def _header(mark: str, origin: str) -> str:
    return f"{mark} Generated from {origin} by `{_COMMAND}`; do not edit by hand.\n"


def _staging_name(silver: str) -> str:
    return f"stg_{silver}"


def _staging_sql(silver: str, origin: str) -> str:
    return (
        _header("--", origin)
        + "{{ config(materialized='view', schema='staging') }}\n\n"
        + "select\n    *,\n    current_timestamp as transformed_at\n"
        + f"from {{{{ source('{RESEARCH_SOURCE}', '{silver}') }}}}\n"
    )


def _source_table(silver: str) -> dict:
    location = (
        f"read_parquet('{{{{ env_var('DATA_ROOT') }}}}/silver/{silver}/*.parquet',"
        " union_by_name=true)"
    )
    return {"name": silver, "meta": {"external_location": location}}


def _columns_test_sql(silver: str, staged: _Staged, origin: str) -> str:
    """Returns (file, column, problem) for each column a silver file lacks (D-101)
    and each flag it holds as another type than Boolean."""
    values = ",\n        ".join(
        f"('{column}', {str(lower in staged.flags).lower()})"
        for lower, column in staged.columns.items()
    )
    files = f"{{{{ env_var('DATA_ROOT') }}}}/silver/{silver}/*.parquet"
    # the ref puts the test, and so its failure, between the view and the tables
    return (
        _header("--", origin)
        + f"-- depends_on: {{{{ ref('{_staging_name(silver)}') }}}}\n"
        + "{{ config(severity='error') }}\n\n"
        + "with schema_elements as (\n"
        + "    select\n        file_name,\n        lower(name) as column_name,\n"
        + "        type as parquet_type\n"
        + f"    from parquet_schema('{files}')\n"
        + "),\n\n"
        + "needed (column_name, is_flag) as (\n"
        + f"    values\n        {values}\n"
        + ")\n\n"
        + "select\n    files.file_name,\n    needed.column_name,\n"
        + "    case\n        when schema_elements.column_name is null then 'missing'\n"
        + "        else 'not boolean'\n    end as problem\n"
        + "from (select distinct file_name from schema_elements) as files\n"
        + "cross join needed\n"
        + "left join schema_elements\n"
        + "    on\n        files.file_name = schema_elements.file_name\n"
        + "        and lower(needed.column_name) = schema_elements.column_name\n"
        + "where\n    schema_elements.column_name is null\n"
        + "    or needed.is_flag"
        + " and schema_elements.parquet_type is distinct from 'BOOLEAN'\n"
    )


def _model_sql(table: Table, source: str, origin: str) -> str:
    relation = f"{{{{ ref('{source}') }}}}"
    return (
        _header("--", origin)
        + "{{ config(materialized='table', schema='marts') }}\n\n"
        + select_sql(table, relation)
    )


def _model_tests(name: str, table: Table) -> dict:
    return {
        "name": name,
        "tests": [
            {
                "dbt_utils.unique_combination_of_columns": {
                    "arguments": {"combination_of_columns": list(table.cells)},
                    "config": {"severity": "error"},
                }
            }
        ],
        "columns": [
            {"name": cell, "tests": [{"not_null": {"config": {"severity": "error"}}}]}
            for cell in table.cells
        ],
    }


def _check_names(names: list[str], taken: set[str]) -> None:
    """Without case, as DuckDB compares them; `taken` is in lower case."""
    counts = Counter(name.lower() for name in names)
    clashes = sorted(
        name for name in names if counts[name.lower()] > 1 or name.lower() in taken
    )
    if clashes:
        raise ValueError(f"model names used twice: {', '.join(clashes)}")


def _read_gold_files(config_dir: Path) -> list[tuple[str, GoldFile]]:
    """(origin, content) of every YAML of the folder.

    Raises:
        ValueError: no `*.yaml`, a `*.yml`, or a file that does not fit the format.
    """
    ignored = sorted(path.name for path in config_dir.glob("*.yml"))
    if ignored:
        raise ValueError(f"not read, rename to .yaml: {', '.join(ignored)}")
    paths = sorted(config_dir.glob("*.yaml"))
    if not paths:
        # building from nothing would delete every generated model
        raise ValueError(f"no *.yaml in {config_dir}")

    result = []
    for path in paths:
        origin = f"config/gold/{path.name}"
        try:
            content = yaml.load(path.read_text(), Loader=_UniqueKeyLoader)
        except (yaml.YAMLError, ValueError) as exc:
            raise ValueError(f"{origin}: {exc}") from exc
        result.append((origin, parse_gold_file(content, origin)))
    return result


def _reads_staging(table: Table, silver: str, hand_written: Collection[str]) -> bool:
    """No `source`, or the name of the view that would then be generated."""
    if table.source is None:
        return True
    name = _staging_name(silver).lower()
    return table.source.lower() == name and name not in hand_written


def render_gold_models(
    config_dir: Path, hand_written: Collection[str] = ()
) -> tuple[dict[str, str], dict[str, str]]:
    """File name -> content of the generated models and of the generated tests.
    Reads every YAML first; `hand_written` are model names in lower case.

    Raises:
        ValueError: a folder or file that does not fit the format, a model name
            used twice, or a table reading the staging of another silver.
    """
    golds = _read_gold_files(config_dir)
    staged: dict[str, _Staged] = {}  # silver folder -> what its view must hold
    for origin, gold in golds:
        for table in gold.tables.values():
            if _reads_staging(table, gold.silver, hand_written):
                staged.setdefault(gold.silver, _Staged()).add(origin, table)
    generated = {_staging_name(silver).lower(): silver for silver in staged}

    result: dict[str, str] = {}
    names = []
    models = []
    for origin, gold in golds:
        for name, table in gold.tables.items():
            source = _staging_name(gold.silver)
            if not _reads_staging(table, gold.silver, hand_written):
                source = str(table.source)  # no `source` always reads the staging
                other = generated.get(source.lower(), gold.silver)
                # the columns test of that view would not see this table
                if other != gold.silver:
                    raise ValueError(
                        f"{origin}: {name}: source {source} reads silver {other};"
                        " write the table in the file of that silver"
                    )
            names.append(name)
            result[f"{name}.sql"] = _model_sql(table, source, origin)
            models.append(_model_tests(name, table))

    column_tests = {}
    for silver, needs in sorted(staged.items()):
        name = _staging_name(silver)
        names.append(name)
        origin = ", ".join(dict.fromkeys(needs.origins))
        result[f"{name}.sql"] = _staging_sql(silver, origin)
        column_tests[f"{name}_columns_every_year.sql"] = _columns_test_sql(
            silver, needs, origin
        )
    _check_names(names, set())

    content: dict = {"version": 2}
    if staged:
        tables = [_source_table(silver) for silver in sorted(staged)]
        content["sources"] = [{"name": RESEARCH_SOURCE, "tables": tables}]
    content["models"] = models
    result[TESTS_NAME] = _header(
        "#", ", ".join(origin for origin, _ in golds)
    ) + yaml.safe_dump(content, sort_keys=False)
    return result, column_tests


def _write_exactly(out_dir: Path, files: dict[str, str]) -> list[Path]:
    """Make `out_dir` hold `files` and nothing else; with none, remove it."""
    out_dir.mkdir(parents=True, exist_ok=True)
    for stale in out_dir.iterdir():
        if stale.name not in files:
            stale.unlink()
    for name, content in files.items():
        (out_dir / name).write_text(content)
    if not files:
        out_dir.rmdir()  # git cannot hold an empty folder
    return [out_dir / name for name in files]


def build_gold_models(*, config_dir: Path, dbt_dir: Path) -> list[Path]:
    """Make both `generated/` folders of `dbt_dir` hold exactly the rendered files."""
    out_dir = dbt_dir / GENERATED_DIR
    hand_written = {
        path.stem.lower()
        for path in (dbt_dir / "models").rglob("*.sql")
        if out_dir not in path.parents
    }
    files, column_tests = render_gold_models(config_dir, hand_written)
    _check_names(
        [name.removesuffix(".sql") for name in files if name.endswith(".sql")],
        hand_written,
    )
    written = _write_exactly(out_dir, files)
    written += _write_exactly(dbt_dir / GENERATED_TESTS_DIR, column_tests)
    logger.info("gold_models_built", files=[str(path) for path in written])
    return written
