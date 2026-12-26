"""Connector between a model in `src/models/` and storage: YAML and a snapshot in,
Parquet and `_RUN.json` out."""

import hashlib
import importlib
import inspect
import io
import json
import platform
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import polars as pl
import structlog
import yaml

from src.input_output.parquet import write_polars_parquet
from src.pipelines.model_input_pipeline import MANIFEST_NAME, export_model_input

logger = structlog.get_logger(__name__)

_ALLOWED_FUNCTION_PREFIX = "src.models."
_SPEC_KEYS = ("function", "inputs", "params")
_RUN_NAME = "_RUN.json"
_MODELS_DIR = Path(__file__).resolve().parents[1] / "models"


@dataclass(frozen=True)
class ModelSpec:
    """One model run as its YAML describes it; `fn` is the resolved `function`."""

    run_name: str
    function: str
    inputs: Mapping[str, str]
    params: Mapping[str, object]
    schemes: Mapping[str, str]
    fn: Callable
    yaml_sha256: str


def _parse_config(path: Path, content: bytes) -> dict:
    """The YAML as a mapping with `_SPEC_KEYS` and, optionally, `schemes`."""
    try:
        config = yaml.safe_load(content)
    except yaml.YAMLError as exc:
        raise ValueError(f"{path}: invalid YAML: {exc}") from exc
    if not isinstance(config, dict):
        raise ValueError(f"{path}: expected the keys {list(_SPEC_KEYS)}")
    for key in config:
        if key not in (*_SPEC_KEYS, "schemes"):
            raise ValueError(f"{path}: unknown key {key!r}")
    for key in _SPEC_KEYS:
        if key not in config:
            raise ValueError(f"{path}: missing key {key!r}")
    for key in ("inputs", "params"):
        if not isinstance(config[key], dict):
            raise ValueError(f"{path}: key {key!r} must be a mapping")
    schemes = config.setdefault("schemes", {})
    if not isinstance(schemes, dict) or not all(
        isinstance(value, str) for value in schemes.values()
    ):
        raise ValueError(f"{path}: key 'schemes' must be a mapping of column to string")
    return config


def load_model_spec(
    path: Path, *, allowed_prefixes: tuple[str, ...] = (_ALLOWED_FUNCTION_PREFIX,)
) -> ModelSpec:
    """Read and check a model YAML without reading any data.

    `allowed_prefixes` is widened by tests only; a YAML key cannot set it.

    Raises:
        ValueError: invalid YAML, an unknown or missing key, a function that is
            outside `allowed_prefixes` or cannot be imported, or params that do
            not fit its signature.
    """
    content = path.read_bytes()
    config = _parse_config(path, content)

    function = str(config["function"])
    if not function.startswith(allowed_prefixes):
        raise ValueError(
            f"{path}: key 'function': {function!r} must live under one of "
            f"{allowed_prefixes}"
        )
    module_path, _, attr_name = function.rpartition(".")
    try:
        fn = getattr(importlib.import_module(module_path), attr_name)
    except (ImportError, AttributeError) as exc:
        raise ValueError(
            f"{path}: key 'function': could not resolve {function!r}: {exc}"
        ) from exc

    params = config["params"]
    try:
        signature = inspect.signature(fn)
        # The placeholder stands for `data`.
        signature.bind(None, **params)
    except TypeError as exc:
        raise ValueError(
            f"{path}: key 'params' does not fit {function}: {exc}"
        ) from exc

    return ModelSpec(
        run_name=path.stem,
        function=function,
        inputs=config["inputs"],
        params=params,
        schemes=config["schemes"],
        fn=fn,
        yaml_sha256=hashlib.sha256(content).hexdigest(),
    )


def _read_inputs(spec: ModelSpec, input_dir: Path) -> tuple[dict, str]:
    """Frames by alias and the manifest's sha256; each file is parsed from the
    same bytes that were checked against the manifest (D-75)."""
    manifest_path = input_dir / MANIFEST_NAME
    manifest = manifest_path.read_bytes()
    files = json.loads(manifest)["files"]

    data = {}
    for alias, mart in spec.inputs.items():
        file_name = f"{mart}.parquet"
        if file_name not in files:
            raise ValueError(
                f"input {alias!r}: {file_name} is not listed in {manifest_path}"
            )
        content = (input_dir / file_name).read_bytes()
        if hashlib.sha256(content).hexdigest() != files[file_name]["sha256"]:
            raise ValueError(
                f"input {alias!r}: {input_dir / file_name} does not match its "
                f"sha256 in {manifest_path}"
            )
        data[alias] = pl.read_parquet(io.BytesIO(content))
    return data, hashlib.sha256(manifest).hexdigest()


def _check_schemes(spec: ModelSpec, data: Mapping[str, pl.DataFrame]) -> None:
    """Codes mean something only under their scheme, so every scheme column of
    every input must hold exactly the one the YAML names (D-80)."""
    for alias, frame in data.items():
        for column in frame.columns:
            if not (column.endswith("_scheme") or column in spec.schemes):
                continue
            expected = spec.schemes.get(column)
            found = frame[column].unique().sort().to_list()
            if expected is None or found != [expected]:
                raise ValueError(
                    f"input {alias!r}, column {column!r}: expected {expected!r} "
                    f"(from 'schemes'), found {found}"
                )
    for column, expected in spec.schemes.items():
        if not any(column in frame.columns for frame in data.values()):
            raise ValueError(
                f"inputs {list(data)}, column {column!r}: expected {expected!r}, "
                "found no such column"
            )


def _models_sha256() -> dict[str, str]:
    """A model may import helpers from `src.models`, so every file there counts."""
    return {
        path.relative_to(_MODELS_DIR).as_posix(): hashlib.sha256(
            path.read_bytes()
        ).hexdigest()
        for path in sorted(_MODELS_DIR.rglob("*.py"))
    }


def _split_result(spec: ModelSpec, result: object) -> tuple[Mapping, object]:
    """`(tables, diagnostics)`; a two-table dict would otherwise unpack as its keys."""
    if not isinstance(result, tuple) or len(result) != 2:
        raise TypeError(
            f"{spec.function}: returned {type(result).__name__}, "
            "expected a tuple (tables, diagnostics)"
        )
    tables, diagnostics = result
    if not isinstance(tables, Mapping):
        raise TypeError(
            f"{spec.function}: tables is {type(tables).__name__}, "
            "expected a mapping of name to pl.DataFrame"
        )
    try:
        json.dumps(diagnostics)
    except (TypeError, ValueError) as exc:
        raise TypeError(
            f"{spec.function}: diagnostics are not JSON-serialisable: {exc}"
        ) from exc
    return tables, diagnostics


def _check_tables(spec: ModelSpec, tables: Mapping[str, object]) -> None:
    for name, table in tables.items():
        if not isinstance(table, pl.DataFrame):
            raise TypeError(
                f"{spec.function}: table {name!r} is {type(table).__name__}, "
                "expected a pl.DataFrame"
            )
        if "run_name" in table.columns:
            raise ValueError(
                f"{spec.function}: table {name!r} already has a 'run_name' column"
            )


def run_model(spec: ModelSpec, input_dir: Path, out_dir: Path) -> dict:
    """Run a model on the snapshot in `input_dir`; its results replace those in
    `out_dir` (D-76). Returns what was written to `_RUN.json`.

    Raises:
        FileNotFoundError: no manifest, or an input file is missing.
        ValueError: an input is unlisted or changed, its scheme columns do not
            match `schemes`, or a result table already has `run_name`.
        TypeError: the model does not return `(tables, diagnostics)`, a table is not
            a `pl.DataFrame`, or the diagnostics are not JSON-serialisable.
    """
    started_at = datetime.now(UTC)
    data, manifest_sha256 = _read_inputs(spec, input_dir)
    _check_schemes(spec, data)
    source = Path(inspect.getfile(inspect.unwrap(spec.fn)))
    module_sha256 = hashlib.sha256(source.read_bytes()).hexdigest()

    models_sha256 = _models_sha256()

    tables, diagnostics = _split_result(spec, spec.fn(data, **spec.params))
    _check_tables(spec, tables)

    # A crash between tables must not leave the folder with a record.
    (out_dir / _RUN_NAME).unlink(missing_ok=True)
    written = {}
    for name, table in tables.items():
        path = write_polars_parquet(
            table.select(pl.lit(spec.run_name).alias("run_name"), pl.all()),
            out_dir / f"{name}.parquet",
        )
        written[name] = {
            "rows": table.height,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }
    for path in out_dir.glob("*.parquet"):
        if path.stem not in tables:
            path.unlink()

    record = {
        "run_name": spec.run_name,
        "function": spec.function,
        "module_sha256": module_sha256,
        "models_sha256": models_sha256,
        "yaml_sha256": spec.yaml_sha256,
        "params": dict(spec.params),
        "schemes": dict(spec.schemes),
        "manifest_sha256": manifest_sha256,
        "tables": written,
        "diagnostics": diagnostics,
        "started_at": started_at.isoformat(),
        "finished_at": datetime.now(UTC).isoformat(),
        "python_version": platform.python_version(),
        "polars_version": pl.__version__,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    # `default=str`: YAML reads an unquoted date as a `date`.
    (out_dir / _RUN_NAME).write_text(json.dumps(record, indent=2, default=str))
    logger.info("model_run_finished", run_name=spec.run_name, tables=list(written))
    return record


class UnknownRunError(ValueError):
    """No YAML of that name in the models config folder."""


def run_model_pipeline(
    run_name: str,
    *,
    config_dir: Path,
    duckdb_path: Path,
    silver_dir: Path,
    input_root: Path,
    out_root: Path,
    dbt_root: Path,
    export: bool = True,
) -> dict:
    """Export the marts of `config_dir/<run_name>.yaml`, then run its model.

    With `export=False` the model runs on the existing snapshot.

    Raises:
        UnknownRunError: no such YAML; the message lists the available runs.
    """
    available = sorted(path.stem for path in config_dir.glob("*.yaml"))
    if run_name not in available:
        raise UnknownRunError(f"unknown run {run_name!r}; available: {available}")
    spec = load_model_spec(config_dir / f"{run_name}.yaml")
    input_dir = input_root / run_name
    if export:
        export_model_input(
            list(spec.inputs.values()),
            duckdb_path=duckdb_path,
            silver_dir=silver_dir,
            out_dir=input_dir,
            dbt_root=dbt_root,
        )
    return run_model(spec, input_dir, out_root / run_name)
