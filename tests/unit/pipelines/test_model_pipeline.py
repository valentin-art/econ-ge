"""The connector: YAML spec, verified snapshot in, Parquet and `_RUN.json` out."""

import hashlib
import json
from pathlib import Path

import polars as pl
import pytest
from polars.testing import assert_frame_equal

from src.input_output.parquet import write_polars_parquet
from src.pipelines import model_pipeline
from src.pipelines.model_pipeline import (
    UnknownRunError,
    load_model_spec,
    run_model,
    run_model_pipeline,
)

FIXTURES = "tests.unit.pipelines.fixtures."
SHIPPED_YAMLS = sorted((Path(__file__).parents[3] / "config" / "models").glob("*.yaml"))

SPEC = f"""\
function: {FIXTURES}toy_models.double
inputs:
  numbers: toy_mart
params:
  factor: 2
"""


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _spec(tmp_path, text=SPEC):
    path = tmp_path / "toy_run.yaml"
    path.write_text(text)
    return load_model_spec(path, allowed_prefixes=(FIXTURES,))


def _function_spec(tmp_path, name):
    return _spec(
        tmp_path,
        f"function: {FIXTURES}toy_models.{name}\n"
        "inputs: {numbers: toy_mart}\nparams: {}\n",
    )


@pytest.fixture
def input_dir(tmp_path):
    path = tmp_path / "input"
    path.mkdir()
    mart = path / "toy_mart.parquet"
    pl.DataFrame({"x": [1, 2]}).write_parquet(mart)
    manifest = {"files": {mart.name: {"sha256": _sha(mart), "rows": 2}}}
    (path / "_MANIFEST.json").write_text(json.dumps(manifest))
    return path


def test_load_model_spec_takes_the_run_name_from_the_file(tmp_path):
    spec = _spec(tmp_path)

    assert spec.run_name == "toy_run"
    assert spec.function == f"{FIXTURES}toy_models.double"
    assert spec.inputs == {"numbers": "toy_mart"}
    assert spec.params == {"factor": 2}


@pytest.mark.parametrize(
    "text, match",
    [
        (SPEC + "allowed_prefixes: [os.]\n", "unknown key 'allowed_prefixes'"),
        ("function: a.b\ninputs: {}\n", "missing key 'params'"),
        ("inputs: {}\nparams: {}\n", "missing key 'function'"),
        ("function: a.b\nparams: {}\n", "missing key 'inputs'"),
        ("- function\n", "expected the keys"),
        ("function: [\n", "invalid YAML"),
        (SPEC.replace("  factor: 2\n", ""), "'params' must be a mapping"),
        (SPEC.replace("factor: 2", "factr: 2"), "'factor'"),
        (SPEC + "  extra: 1\n", "'extra'"),
        (SPEC.replace("toy_models.double", "toy_models.absent"), "could not resolve"),
        (SPEC.replace("toy_models.double", "absent.double"), "could not resolve"),
    ],
)
def test_load_model_spec_rejects_a_bad_file(tmp_path, text, match):
    with pytest.raises(ValueError, match=match) as excinfo:
        _spec(tmp_path, text)

    assert "toy_run.yaml" in str(excinfo.value)


def test_load_model_spec_only_reaches_src_models_by_default(tmp_path):
    path = tmp_path / "toy_run.yaml"
    path.write_text(SPEC)

    with pytest.raises(ValueError, match="must live under"):
        load_model_spec(path)


def test_run_model_writes_the_tables_and_the_run_record(tmp_path, input_dir):
    out_dir = tmp_path / "out" / "toy_run"
    spec = _spec(tmp_path)

    returned = run_model(spec, input_dir, out_dir)

    assert_frame_equal(
        pl.read_parquet(out_dir / "y.parquet"),
        pl.DataFrame({"run_name": ["toy_run", "toy_run"], "y": [2, 4]}),
    )
    record = json.loads((out_dir / "_RUN.json").read_text())
    assert record == returned
    module = Path(__file__).parent / "fixtures" / "toy_models.py"
    assert record["run_name"] == "toy_run"
    assert record["function"] == f"{FIXTURES}toy_models.double"
    assert record["module_sha256"] == _sha(module)
    assert record["yaml_sha256"] == _sha(tmp_path / "toy_run.yaml")
    assert record["params"] == {"factor": 2}
    assert record["manifest_sha256"] == _sha(input_dir / "_MANIFEST.json")
    assert record["tables"] == {"y": {"rows": 2, "sha256": _sha(out_dir / "y.parquet")}}
    assert record["diagnostics"] == {"x_sum": 3.0}
    assert record["started_at"] <= record["finished_at"]
    assert record["polars_version"] == pl.__version__
    assert record["python_version"]


def test_run_model_rejects_a_changed_input(tmp_path, input_dir):
    mart = input_dir / "toy_mart.parquet"
    content = bytearray(mart.read_bytes())
    content[len(content) // 2] ^= 1
    mart.write_bytes(bytes(content))

    with pytest.raises(ValueError, match="toy_mart.parquet does not match"):
        run_model(_spec(tmp_path), input_dir, tmp_path / "out")

    assert not (tmp_path / "out").exists()


def test_run_model_rejects_a_missing_input(tmp_path, input_dir):
    (input_dir / "toy_mart.parquet").unlink()

    with pytest.raises(FileNotFoundError, match="toy_mart.parquet"):
        run_model(_spec(tmp_path), input_dir, tmp_path / "out")


def test_run_model_rejects_an_input_the_manifest_does_not_list(tmp_path, input_dir):
    (input_dir / "_MANIFEST.json").write_text('{"files": {}}')

    with pytest.raises(ValueError, match="toy_mart.parquet is not listed"):
        run_model(_spec(tmp_path), input_dir, tmp_path / "out")


def test_run_model_removes_tables_of_an_earlier_run(tmp_path, input_dir):
    out_dir = tmp_path / "out"
    run_model(_spec(tmp_path, SPEC + "  tables: [a, b]\n"), input_dir, out_dir)

    run_model(_spec(tmp_path, SPEC + "  tables: [a]\n"), input_dir, out_dir)

    assert [p.name for p in out_dir.glob("*.parquet")] == ["a.parquet"]


@pytest.mark.parametrize(
    "name, error, match",
    [
        ("fails", RuntimeError, "model failed"),
        ("has_run_name", ValueError, "'bad' already has a 'run_name'"),
        ("not_a_frame", TypeError, "'bad' is list"),
        ("two_tables_only", TypeError, "two_tables_only: returned dict"),
        ("bare_frame", TypeError, "bare_frame: returned DataFrame"),
        ("frame_outside_dict", TypeError, "frame_outside_dict: tables is DataFrame"),
        ("numpy_diagnostic", TypeError, "numpy_diagnostic: diagnostics are not JSON"),
    ],
)
def test_run_model_writes_nothing_when_the_model_fails(
    tmp_path, input_dir, name, error, match
):
    out_dir = tmp_path / "out"
    run_model(_spec(tmp_path), input_dir, out_dir)
    before = {p.name: p.read_bytes() for p in out_dir.iterdir()}

    with pytest.raises(error, match=match):
        run_model(_function_spec(tmp_path, name), input_dir, out_dir)

    assert {p.name: p.read_bytes() for p in out_dir.iterdir()} == before


def test_a_crash_between_tables_leaves_no_run_record(tmp_path, input_dir, monkeypatch):
    out_dir = tmp_path / "out"
    spec = _spec(tmp_path, SPEC + "  tables: [a, b]\n")
    run_model(spec, input_dir, out_dir)

    def write(frame, path):
        if path.stem == "b":
            raise OSError("disk full")
        return write_polars_parquet(frame, path)

    monkeypatch.setattr(model_pipeline, "write_polars_parquet", write)
    with pytest.raises(OSError, match="disk full"):
        run_model(spec, input_dir, out_dir)

    assert not (out_dir / "_RUN.json").exists()


def test_run_record_follows_a_helper_file_of_src_models(
    tmp_path, input_dir, monkeypatch
):
    models_dir = tmp_path / "models"
    (models_dir / "shared").mkdir(parents=True)
    helper = models_dir / "shared" / "helper.py"
    helper.write_text("A = 1\n")
    monkeypatch.setattr(model_pipeline, "_MODELS_DIR", models_dir)

    first = run_model(_spec(tmp_path), input_dir, tmp_path / "out")
    assert first["models_sha256"] == {"shared/helper.py": _sha(helper)}
    helper.write_text("A = 2\n")
    second = run_model(_spec(tmp_path), input_dir, tmp_path / "out")

    assert second["models_sha256"] == {"shared/helper.py": _sha(helper)}
    assert second["models_sha256"] != first["models_sha256"]
    assert second["module_sha256"] == first["module_sha256"]


def test_models_sha256_covers_src_models_by_default(tmp_path, input_dir):
    record = run_model(_spec(tmp_path), input_dir, tmp_path / "out")

    assert {"__init__.py", "college_gap.py"} <= set(record["models_sha256"])


def test_there_are_shipped_model_yamls():
    assert SHIPPED_YAMLS


@pytest.mark.parametrize("path", SHIPPED_YAMLS, ids=lambda path: path.name)
def test_every_shipped_model_yaml_loads(path):
    assert load_model_spec(path).run_name == path.stem


@pytest.mark.parametrize("name", ["absent", "../toy_run"])
def test_run_model_pipeline_only_runs_a_yaml_of_the_config_folder(tmp_path, name):
    config_dir = tmp_path / "models"
    config_dir.mkdir()
    for run_name in ("b_run", "a_run"):
        (config_dir / f"{run_name}.yaml").write_text(SPEC)
    (tmp_path / "toy_run.yaml").write_text(SPEC)

    with pytest.raises(UnknownRunError, match=r"available: \['a_run', 'b_run'\]"):
        run_model_pipeline(
            name,
            config_dir=config_dir,
            duckdb_path=tmp_path / "warehouse.duckdb",
            silver_dir=tmp_path / "silver",
            input_root=tmp_path / "input",
            out_root=tmp_path / "out",
            dbt_root=tmp_path / "dbt",
        )


SCHEMES = "schemes: {educ_scheme: a}\n"


def _snapshot(input_dir, **marts):
    """Replace the snapshot: each mart has column x plus the given columns."""
    files = {}
    for name, columns in marts.items():
        mart = input_dir / f"{name}.parquet"
        pl.DataFrame({"x": [1, 2], **columns}).write_parquet(mart)
        files[mart.name] = {"sha256": _sha(mart), "rows": 2}
    (input_dir / "_MANIFEST.json").write_text(json.dumps({"files": files}))


def test_run_model_accepts_inputs_of_the_named_scheme(tmp_path, input_dir):
    _snapshot(input_dir, toy_mart={"educ_scheme": ["a", "a"]})

    record = run_model(_spec(tmp_path, SPEC + SCHEMES), input_dir, tmp_path / "out")

    assert record["schemes"] == {"educ_scheme": "a"}
    assert json.loads((tmp_path / "out" / "_RUN.json").read_text()) == record


@pytest.mark.parametrize(
    "yaml_tail, columns, match",
    [
        (SCHEMES, {"educ_scheme": ["b", "b"]}, r"expected 'a'.*found \['b'\]"),
        (SCHEMES, {"educ_scheme": ["a", "b"]}, r"expected 'a'.*found \['a', 'b'\]"),
        (SCHEMES, {"educ_scheme": ["a", None]}, r"expected 'a'.*found \[None, 'a'\]"),
        ("", {"educ_scheme": ["a", "a"]}, r"expected None.*found \['a'\]"),
        (SCHEMES, {}, r"expected 'a', found no such column"),
    ],
    ids=["wrong", "two values", "null", "not named", "absent"],
)
def test_a_scheme_mismatch_stops_the_run_and_keeps_the_earlier_results(
    tmp_path, input_dir, yaml_tail, columns, match
):
    out_dir = tmp_path / "out"
    run_model(_spec(tmp_path), input_dir, out_dir)
    before = {p.name: p.read_bytes() for p in out_dir.iterdir()}
    _snapshot(input_dir, toy_mart=columns)
    # `fails` raises if it is reached: the check must come first.
    spec = _spec(
        tmp_path,
        f"function: {FIXTURES}toy_models.fails\n"
        "inputs: {numbers: toy_mart}\nparams: {}\n" + yaml_tail,
    )

    with pytest.raises(ValueError, match=match) as excinfo:
        run_model(spec, input_dir, out_dir)

    assert "'numbers'" in str(excinfo.value)
    assert "'educ_scheme'" in str(excinfo.value)
    assert {p.name: p.read_bytes() for p in out_dir.iterdir()} == before


def test_every_input_is_checked_for_its_scheme(tmp_path, input_dir):
    _snapshot(
        input_dir,
        toy_mart={"educ_scheme": ["a", "a"]},
        other_mart={"educ_scheme": ["b", "b"]},
    )
    text = SPEC.replace("toy_mart\n", "toy_mart\n  other: other_mart\n") + SCHEMES

    with pytest.raises(ValueError, match="input 'other'"):
        run_model(_spec(tmp_path, text), input_dir, tmp_path / "out")


@pytest.mark.parametrize("value", ["[educ_scheme]", "{educ_scheme: 4}", ""])
def test_load_model_spec_rejects_bad_schemes(tmp_path, value):
    with pytest.raises(ValueError, match="'schemes' must be a mapping"):
        _spec(tmp_path, SPEC + f"schemes: {value}\n")
