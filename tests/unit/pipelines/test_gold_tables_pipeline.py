"""The generated dbt models (D-103, D-104)."""

import re
from pathlib import Path

import duckdb
import pytest
import yaml

from src.pipelines.gold_tables_pipeline import (
    GENERATED_DIR,
    GENERATED_TESTS_DIR,
    TESTS_NAME,
    build_gold_models,
    render_gold_models,
)
from src.pipelines.model_input_pipeline import _SILVER_FOLDER

REPO = Path(__file__).resolve().parents[3]

GOOD = """
silver: s
tables:
  t:
    source: src_t
    cells: [year, sex]
    blocks:
      a: {weight: w}
"""


def _files(directory: Path) -> dict[str, str]:
    if not directory.exists():
        return {}
    return {path.name: path.read_text() for path in directory.iterdir()}


@pytest.fixture
def dirs(tmp_path: Path) -> tuple[Path, Path]:
    config_dir = tmp_path / "gold"
    config_dir.mkdir()
    (config_dir / "a.yaml").write_text(GOOD)
    return config_dir, tmp_path / "dbt"


def test_committed_files_are_current():
    models, column_tests = render_gold_models(REPO / "config" / "gold")

    assert _files(REPO / "dbt" / GENERATED_DIR) == models
    assert _files(REPO / "dbt" / GENERATED_TESTS_DIR) == column_tests


def test_writes_model_and_tests(dirs):
    config_dir, dbt_dir = dirs

    build_gold_models(config_dir=config_dir, dbt_dir=dbt_dir)

    files = _files(dbt_dir / GENERATED_DIR)
    assert set(files) == {"t.sql", TESTS_NAME}
    for content in files.values():
        first = content.splitlines()[0]
        assert "config/gold/a.yaml" in first
        assert "src.jobs.build_gold_models" in first
        assert "do not edit by hand" in first
    assert "{{ config(materialized='table', schema='marts') }}" in files["t.sql"]
    assert "from {{ ref('src_t') }} as src" in files["t.sql"]

    error = {"severity": "error"}
    (model,) = yaml.safe_load(files[TESTS_NAME])["models"]
    assert model["name"] == "t"
    assert model["tests"] == [
        {
            "dbt_utils.unique_combination_of_columns": {
                "arguments": {"combination_of_columns": ["year", "sex"]},
                "config": error,
            }
        }
    ]
    assert model["columns"] == [
        {"name": name, "tests": [{"not_null": {"config": error}}]}
        for name in ("year", "sex")
    ]


def test_bad_yaml_writes_nothing(dirs):
    config_dir, dbt_dir = dirs
    build_gold_models(config_dir=config_dir, dbt_dir=dbt_dir)
    before = _files(dbt_dir / GENERATED_DIR)
    (config_dir / "a.yaml").write_text(GOOD.replace("  t:", "  other:"))
    (config_dir / "b.yaml").write_text("silver: s\n")

    with pytest.raises(ValueError, match=r"config/gold/b\.yaml"):
        build_gold_models(config_dir=config_dir, dbt_dir=dbt_dir)

    assert _files(dbt_dir / GENERATED_DIR) == before


def test_removed_table_is_deleted_and_nothing_else(dirs):
    config_dir, dbt_dir = dirs
    build_gold_models(config_dir=config_dir, dbt_dir=dbt_dir)
    hand_written = dbt_dir / "models" / "kept.sql"
    hand_written.write_text("select 1")
    (config_dir / "a.yaml").write_text(GOOD.replace("  t:", "  other:"))

    build_gold_models(config_dir=config_dir, dbt_dir=dbt_dir)

    assert set(_files(dbt_dir / GENERATED_DIR)) == {"other.sql", TESTS_NAME}
    assert hand_written.exists()


# a research with no sex, age, income or education
HEALTH = """
silver: health
tables:
  visits:
    cells: [region, year]
    blocks:
      a: {include: [insured], exclude: [proxy], weight: pwt, mean: [visits]}
"""


def _write_parquet(path: Path, columns: str, rows: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    duckdb.execute(f"copy (select * from (values {rows}) t({columns})) to '{path}'")


def _query_health(tmp_path: Path, yaml_text: str) -> duckdb.DuckDBPyConnection:
    """Run the generated staging and table SQL in DuckDB, as dbt would render it."""
    config_dir = tmp_path / "gold"
    config_dir.mkdir()
    (config_dir / "health.yaml").write_text(yaml_text)
    build_gold_models(config_dir=config_dir, dbt_dir=tmp_path / "dbt")
    files = _files(tmp_path / "dbt" / GENERATED_DIR)

    silver = tmp_path / "silver" / "health"
    _write_parquet(
        silver / "2001.parquet",
        "region, year, insured, pwt, visits",
        "(1, 2001, true, 1.0, 2.0), (1, 2001, true, 3.0, 6.0),"
        " (1, 2001, false, 5.0, 100.0)",
    )
    # `proxy` is new in the second year
    _write_parquet(
        silver / "2002.parquet",
        "region, year, insured, pwt, visits, proxy",
        "(2, 2002, true, 2.0, 4.0, false), (2, 2002, true, 1.0, 50.0, true),"
        " (2, 2002, true, 2.0, 10.0, false)",
    )

    (source,) = yaml.safe_load(files[TESTS_NAME])["sources"]
    assert source["name"] == "silver_research"
    (source_table,) = source["tables"]
    assert source_table["name"] == "health"
    location = source_table["meta"]["external_location"]
    location = location.replace("{{ env_var('DATA_ROOT') }}", str(tmp_path))

    staging = files["stg_health.sql"]
    assert "{{ config(materialized='view', schema='staging') }}" in staging
    con = duckdb.connect()
    for name, find, relation in [
        ("stg_health", "{{ source('silver_research', 'health') }}", location),
        ("visits", "{{ ref('stg_health') }}", "stg_health"),
    ]:
        sql = files[f"{name}.sql"]
        assert find in sql
        sql = re.sub(r"\{\{ config\(.*?\) \}\}", "", sql.replace(find, relation))
        con.execute(f"create view {name} as {sql}")
    return con


def test_new_research_from_yaml_to_a_table(tmp_path):
    con = _query_health(tmp_path, HEALTH)

    rows = con.execute("select * from visits order by all").fetchall()

    # (1*2 + 3*6) / 4 = 5 and (2*4 + 2*10) / 4 = 7
    assert rows == [(1, 2001, 5.0, 2, 4.0), (2, 2002, 7.0, 2, 4.0)]
    columns = [row[0] for row in con.execute("describe stg_health").fetchall()]
    assert "transformed_at" in columns
    # the model manifest reads the folder from the view (D-105)
    ((view,),) = con.execute(
        "select sql from duckdb_views() where view_name = 'stg_health'"
    ).fetchall()
    assert _SILVER_FOLDER.findall(view) == ["health"]


def test_column_of_no_year_fails_by_name(tmp_path):
    with pytest.raises(duckdb.BinderException, match="smoker"):
        _query_health(tmp_path, HEALTH.replace("[insured]", "[smoker]"))


def test_one_source_and_view_per_silver(dirs):
    config_dir, dbt_dir = dirs
    (config_dir / "a.yaml").write_text(
        HEALTH + HEALTH.split("tables:\n")[1].replace("  visits:", "  visits_b:")
    )
    (config_dir / "b.yaml").write_text(HEALTH.replace("  visits:", "  visits_c:"))

    build_gold_models(config_dir=config_dir, dbt_dir=dbt_dir)

    files = _files(dbt_dir / GENERATED_DIR)
    assert set(files) == {
        "visits.sql",
        "visits_b.sql",
        "visits_c.sql",
        "stg_health.sql",
        TESTS_NAME,
    }
    first = files["stg_health.sql"].splitlines()[0]
    # once each, although a.yaml needs the view twice
    assert "from config/gold/a.yaml, config/gold/b.yaml by" in first
    (source,) = yaml.safe_load(files[TESTS_NAME])["sources"]
    assert [table["name"] for table in source["tables"]] == ["health"]


def test_no_source_key_when_every_table_names_one(dirs):
    config_dir, dbt_dir = dirs

    build_gold_models(config_dir=config_dir, dbt_dir=dbt_dir)

    files = _files(dbt_dir / GENERATED_DIR)
    assert "sources" not in yaml.safe_load(files[TESTS_NAME])
    assert not any(name.startswith("stg_") for name in files)


@pytest.mark.parametrize(
    ("second", "names"),
    [
        (HEALTH.replace("  visits:", "  t:"), "t, t"),
        (HEALTH.replace("  visits:", "  T:"), "T, t"),
        (HEALTH.replace("  visits:", "  stg_health:"), "stg_health, stg_health"),
        (HEALTH.replace("  visits:", "  STG_Health:"), "STG_Health, stg_health"),
        (HEALTH.replace("  visits:", "  Hand_Table:"), "Hand_Table"),
        (HEALTH.replace("silver: health", "silver: Hand"), "stg_Hand"),
    ],
    ids=["twice", "case", "stg", "stg-case", "hand-written", "stg-hand-written"],
)
def test_name_collision_writes_nothing(dirs, second, names):
    config_dir, dbt_dir = dirs
    for model in ("marts/deep/hand_table.sql", "staging/stg_hand.sql"):
        path = dbt_dir / "models" / model
        path.parent.mkdir(parents=True)
        path.write_text("select 1")
    build_gold_models(config_dir=config_dir, dbt_dir=dbt_dir)
    before = _files(dbt_dir / GENERATED_DIR)
    (config_dir / "a.yaml").write_text(GOOD.replace("[year, sex]", "[year]"))
    (config_dir / "b.yaml").write_text(second)

    with pytest.raises(ValueError, match=f"used twice: {names}$"):
        build_gold_models(config_dir=config_dir, dbt_dir=dbt_dir)

    assert _files(dbt_dir / GENERATED_DIR) == before
    assert not (dbt_dir / GENERATED_TESTS_DIR).exists()


def test_removed_research_loses_its_staging(dirs):
    config_dir, dbt_dir = dirs
    (config_dir / "b.yaml").write_text(HEALTH)
    build_gold_models(config_dir=config_dir, dbt_dir=dbt_dir)
    assert (dbt_dir / GENERATED_DIR / "stg_health.sql").exists()
    assert (dbt_dir / "tests" / "generated").exists()
    (config_dir / "b.yaml").unlink()

    build_gold_models(config_dir=config_dir, dbt_dir=dbt_dir)

    assert set(_files(dbt_dir / GENERATED_DIR)) == {"t.sql", TESTS_NAME}
    assert not (dbt_dir / GENERATED_TESTS_DIR).exists()


COLUMNS_TEST = "stg_health_columns_every_year.sql"


def _missing_columns(
    tmp_path: Path, second_year: str, second_types: dict[str, str] | None = None
) -> list[tuple[str, str, str]]:
    """Run the generated test over two yearly files; the second holds `second_year`."""
    config_dir = tmp_path / "gold"
    config_dir.mkdir()
    # a second table on the folder, and one on its own source
    (config_dir / "health.yaml").write_text(
        HEALTH
        + "  costs:\n    cells: [Year]\n"
        + "    blocks:\n      a: {weight: pwt, mean_log: [Cost]}\n"
        + "  other:\n    source: src_t\n    cells: [elsewhere]\n"
        + "    blocks:\n      a: {weight: w}\n"
    )
    build_gold_models(config_dir=config_dir, dbt_dir=tmp_path / "dbt")
    (sql,) = _files(tmp_path / "dbt" / GENERATED_TESTS_DIR).values()

    silver = tmp_path / "silver" / "health"
    full = "region, year, insured, proxy, pwt, visits, cost"
    boolean: dict[str, str] = dict.fromkeys(("insured", "proxy"), "null::boolean")
    for year, columns, types in (
        ("2001", full, boolean),
        ("2002", second_year, boolean | (second_types or {})),
    ):
        row = ", ".join(
            types.get(name.strip().lower(), "null") for name in columns.split(",")
        )
        _write_parquet(silver / f"{year}.parquet", columns, f"({row})")

    assert "-- depends_on: {{ ref('stg_health') }}" in sql
    assert "{{ config(severity='error') }}" in sql
    sql = sql.replace("{{ config(severity='error') }}", "")
    sql = sql.replace("{{ env_var('DATA_ROOT') }}", str(tmp_path))
    return duckdb.execute(sql).fetchall()


def test_columns_test_names_the_file_and_the_missing_column(tmp_path):
    found = _missing_columns(tmp_path, "region, year, insured, proxy, pwt, visits")

    file = str(tmp_path / "silver" / "health" / "2002.parquet")
    assert found == [(file, "Cost", "missing")]


def test_columns_test_calls_an_absent_flag_missing(tmp_path):
    found = _missing_columns(tmp_path, "region, year, insured, pwt, visits, cost")

    file = str(tmp_path / "silver" / "health" / "2002.parquet")
    assert found == [(file, "proxy", "missing")]


def test_columns_test_takes_null_columns_and_any_case(tmp_path):
    # every value is null in both files
    assert not _missing_columns(
        tmp_path, "Region, YEAR, insured, proxy, PWT, visits, cost"
    )


@pytest.mark.parametrize("flag", ["insured", "proxy"])
@pytest.mark.parametrize("value", ["1", "2", "'true'", "null"])
def test_columns_test_names_a_flag_that_is_not_boolean(tmp_path, flag, value):
    full = "region, year, insured, proxy, pwt, visits, cost"
    found = _missing_columns(tmp_path, full, {flag: value})

    file = str(tmp_path / "silver" / "health" / "2002.parquet")
    assert found == [(file, flag, "not boolean")]


def test_one_columns_test_per_silver_over_every_table(dirs):
    config_dir, dbt_dir = dirs
    (config_dir / "b.yaml").write_text(HEALTH)
    (config_dir / "c.yaml").write_text(
        HEALTH.replace("  visits:", "  visits_c:").replace("[visits]", "[Visits, bmi]")
    )

    written = build_gold_models(config_dir=config_dir, dbt_dir=dbt_dir)

    files = _files(dbt_dir / GENERATED_TESTS_DIR)
    assert set(files) == {COLUMNS_TEST}
    assert dbt_dir / GENERATED_TESTS_DIR / COLUMNS_TEST in written
    needed = re.findall(r"(?m)^ +\('(\w+)', (true|false)\),?$", files[COLUMNS_TEST])
    assert needed == [
        ("region", "false"),
        ("year", "false"),
        ("pwt", "false"),
        ("insured", "true"),
        ("proxy", "true"),
        ("visits", "false"),
        ("bmi", "false"),
    ]


def test_no_columns_test_without_generated_staging(dirs):
    config_dir, dbt_dir = dirs

    build_gold_models(config_dir=config_dir, dbt_dir=dbt_dir)

    assert not (dbt_dir / GENERATED_TESTS_DIR).exists()


def test_stale_columns_test_is_deleted(dirs):
    config_dir, dbt_dir = dirs
    (config_dir / "b.yaml").write_text(HEALTH)
    (config_dir / "c.yaml").write_text(
        HEALTH.replace("silver: health", "silver: diet").replace("visits:", "meals:")
    )
    build_gold_models(config_dir=config_dir, dbt_dir=dbt_dir)
    (config_dir / "c.yaml").unlink()

    build_gold_models(config_dir=config_dir, dbt_dir=dbt_dir)

    assert set(_files(dbt_dir / GENERATED_TESTS_DIR)) == {COLUMNS_TEST}


@pytest.mark.parametrize("source", ["stg_health", "STG_Health"])
def test_own_staging_as_source_is_no_source(tmp_path, source):
    config_dir = tmp_path / "gold"
    config_dir.mkdir()
    (config_dir / "health.yaml").write_text(
        HEALTH.replace("    cells:", f"    source: {source}\n    cells:")
    )

    build_gold_models(config_dir=config_dir, dbt_dir=tmp_path / "dbt")

    files = _files(tmp_path / "dbt" / GENERATED_DIR)
    assert set(files) == {"visits.sql", "stg_health.sql", TESTS_NAME}
    assert "from {{ ref('stg_health') }} as src" in files["visits.sql"]
    (sql,) = _files(tmp_path / "dbt" / GENERATED_TESTS_DIR).values()
    assert "('insured', true)" in sql


def test_hand_written_staging_of_the_own_name_stays_a_source(dirs):
    config_dir, dbt_dir = dirs
    (dbt_dir / "models").mkdir(parents=True)
    (dbt_dir / "models" / "stg_health.sql").write_text("select 1")
    (config_dir / "a.yaml").write_text(
        HEALTH.replace("    cells:", "    source: stg_health\n    cells:")
    )

    build_gold_models(config_dir=config_dir, dbt_dir=dbt_dir)

    assert set(_files(dbt_dir / GENERATED_DIR)) == {"visits.sql", TESTS_NAME}


@pytest.mark.parametrize("source", ["stg_health", "STG_Health"])
def test_staging_of_another_silver_is_not_a_source(dirs, source):
    config_dir, dbt_dir = dirs
    (config_dir / "a.yaml").write_text(HEALTH)
    (config_dir / "b.yaml").write_text(
        GOOD.replace("silver: s", "silver: diet").replace("src_t", source)
    )

    with pytest.raises(ValueError, match=r"b\.yaml: t: source .* reads silver health"):
        build_gold_models(config_dir=config_dir, dbt_dir=dbt_dir)

    assert not dbt_dir.exists()


@pytest.mark.parametrize(
    ("text", "key"),
    [
        (GOOD.replace("{weight: w}", "{weight: w, weight: v}"), "weight"),
        (GOOD + "      a: {weight: v}\n", "a"),
        (GOOD + "  t:\n    cells: [year]\n    blocks: {a: {weight: w}}\n", "t"),
        (GOOD + "silver: other\n", "silver"),
    ],
    ids=["in-a-block", "block", "table", "top"],
)
def test_key_written_twice(dirs, text, key):
    config_dir, dbt_dir = dirs
    (config_dir / "a.yaml").write_text(text)

    match = rf"config/gold/a\.yaml: key written twice: {key} "
    with pytest.raises(ValueError, match=match):
        build_gold_models(config_dir=config_dir, dbt_dir=dbt_dir)

    assert not dbt_dir.exists()


def test_yaml_syntax_error_names_the_file(dirs):
    config_dir, dbt_dir = dirs
    (config_dir / "a.yaml").write_text("silver: [s\n")

    with pytest.raises(ValueError, match=r"config/gold/a\.yaml"):
        build_gold_models(config_dir=config_dir, dbt_dir=dbt_dir)


@pytest.mark.parametrize(
    ("names", "match"),
    [([], r"no \*\.yaml"), (["a.yaml", "b.yml"], r"rename to \.yaml: b\.yml")],
    ids=["empty", "yml"],
)
def test_folder_that_would_lose_tables(dirs, names, match):
    config_dir, dbt_dir = dirs
    (config_dir / "a.yaml").write_text(HEALTH)
    build_gold_models(config_dir=config_dir, dbt_dir=dbt_dir)
    before = _files(dbt_dir / GENERATED_DIR), _files(dbt_dir / GENERATED_TESTS_DIR)
    (config_dir / "a.yaml").unlink()
    for name in names:
        (config_dir / name).write_text(GOOD)

    with pytest.raises(ValueError, match=match):
        build_gold_models(config_dir=config_dir, dbt_dir=dbt_dir)

    after = _files(dbt_dir / GENERATED_DIR), _files(dbt_dir / GENERATED_TESTS_DIR)
    assert after == before
