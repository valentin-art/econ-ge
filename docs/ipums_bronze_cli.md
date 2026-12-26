# A general IPUMS bronze `parse` job with modes

Status: a proposal. Since EP-88 the CLI has a plain `parse [--collection]`, the incremental mode
only; `check` and `repair` stay separate commands, and the modes below are not built.

## Context

`src/pipelines/ipums_parse_pipeline.py` exposes three entry points —
`parse_ipums_extracts` (the ordinary raw → bronze parse),
`check_bronze_columns`, and `repair_bronze_years`. Only the last two have a CLI:
[src/jobs/ipums_bronze.py](src/jobs/ipums_bronze.py) offers `check` and `repair`.
The ordinary parse is reachable only from a notebook
(`notebooks/core/core_ipums_data_parse.ipynb`) or a Python REPL, which is backwards —
repair is the rare, corrective path; plain parsing is the routine one.

This adds a single `parse` command to the same CLI group, with `--mode` selecting the
purpose the parse serves. Repair becomes one of those modes rather than a separate
command, so all three ways of writing bronze share one entry point, one set of options,
and one contract-resolution path.

## Decisions taken

- **One CLI group.** `parse` joins `check` in `src/jobs/ipums_bronze.py`; the standalone
  `repair` command is folded into `parse --mode repair` and removed. The branch
  (`EP-51-ipums-parsing-config-and-bronze-cli`) is unmerged, so nothing external depends
  on the current `repair` spelling.
- **`check` stays its own command.** It writes nothing and exits 1 on deviation — a
  diagnostic, not a parse mode.

## Command surface

```bash
uv run python -m src.jobs.ipums_bronze parse                       # incremental
uv run python -m src.jobs.ipums_bronze parse --year 2006 --replace
uv run python -m src.jobs.ipums_bronze parse --mode repair         # every deviating year
uv run python -m src.jobs.ipums_bronze parse --mode rebuild --dry-run
uv run python -m src.jobs.ipums_bronze check --derive-columns
```

| mode | pipeline call | `replace` | `force` | default years |
|---|---|---|---|---|
| `incremental` (default) | `parse_ipums_extracts` | from `--replace` | `False` | every year the manifest entries cover |
| `repair` | `repair_bronze_years` | `True` (set inside the pipeline) | manifest only | every deviating year |
| `rebuild` | `parse_ipums_extracts` | `True` | `True` | every year the manifest entries cover |

Options on `parse`: `--collection` (default `cps`), `--mode`
(`click.Choice`, default `incremental`), `--year` (multiple, int), `--replace`,
`--derive-columns`, `--dictionaries-dir`, `--dry-run`.

- `--replace` is only meaningful for `incremental` (the other two imply it). Passing it
  with `--mode repair/rebuild` raises `click.UsageError` rather than being silently
  ignored on a command that writes data.
- `--derive-columns` skips `config/parsing/ipums/<collection>.yaml` and passes
  `expected_columns=None`, so the contract is derived from bronze — the escape hatch for
  a one-off run against a collection whose config does not yet fit. Add it to `check`
  too, for symmetry.
- `--dictionaries-dir` is a `click.Path(file_okay=False, path_type=Path)` mapped onto the
  pipeline's `dictionaries_dir`; `None` keeps `data/reference/ipums/<collection>`.
- `--dry-run` reports what the run is aimed at — mode, collection, raw/bronze dirs,
  `describe_columns(expected)`, and the resolved target years — then returns without
  writing. It deliberately does **not** simulate `parse_ipums_extracts`' per-entry
  decisions (coverage skip, refusal reasons); reproducing that loop in the job would
  duplicate the pipeline. For `repair` the resolved targets are the deviating years, as
  the current `repair --dry-run` already reports; for the other two modes it is the
  `--year` filter, or "every year the manifest entries cover" plus the years already in
  bronze from `bronze_columns_by_year`.

## Changes

### 1. `src/pipelines/ipums_parse_pipeline.py` — a `force` parameter

`rebuild` needs to re-parse entries that `_entry_needs_processing` would skip as already
covered. Add a keyword-only `force: bool = False` to `parse_ipums_extracts` and OR it
into the per-entry flag, under a distinct local name so the parameter is not shadowed:

```python
entry_force = force or metadata.get("force", False)
if not _entry_needs_processing(coverage, sample_years, variables, force=entry_force):
```

`entry_force` then flows on to `merge_variables_into_bronze(force=...)` and
`build_and_save_variable_dictionary(force=...)` exactly as the manifest flag does today —
both read it as "a deliberate refresh may overwrite prior values", which is what a
rebuild wants.

**It must not reach `_refusal_reason`.** That function's docstring records why: the
column gate stays armed under `replace`, and widening the expected set is done by passing
`expected_columns` explicitly, never by a force flag. A rebuild re-parses; it does not
get to reshape a year.

Document the parameter in the docstring alongside `replace`, naming the cost it bypasses
(the coverage skip is what keeps a run from re-streaming every extract — `cps_00030`
alone is 238MB / 64 years, per [docs/ipums_cps_parsing.md](docs/ipums_cps_parsing.md)).

### 2. `src/jobs/ipums_bronze.py` — the `parse` command

Reuses what is already in the file: `_columns_line`, `describe_columns`,
`load_collection_expected_columns`, `check_bronze_columns`, `repair_bronze_years`, and
`configure_logging`. New imports: `parse_ipums_extracts`, `bronze_columns_by_year`
(from `src.parsers.ipums.parser_ipums`, for the dry-run summary), `Path`.

- Widen `_expected_columns(collection)` to `_expected_columns(collection, derive)`,
  returning `None` when `derive` is set.
- Add `parse` per the table above; delete the standalone `repair` command.
- Update the module docstring's usage examples to the new spelling.
- Echo the outcome the way the existing commands do: for `incremental`/`rebuild`,
  `f"{collection}: wrote {len(bronze_paths)} bronze file(s) for {years}"` off the
  returned paths' stems; for `repair`, keep the current rebuilt-count line.
- Leave `repair_bronze_years`' `RuntimeError` (a targeted year still deviating) to
  propagate — a failed repair should be loud, and `check` is the quiet form.

### 3. Docs and notebooks

- [docs/ipums_cps_parsing.md](docs/ipums_cps_parsing.md) "Usage example" currently shows
  only the Python entry point; add the CLI spelling and the mode table next to it.
  Per the standing preference, this doc edit ships **separately from the code PR**.
- Notebooks keep calling `parse_ipums_extracts` directly — unchanged, and the pipeline
  signature stays backward-compatible (`force` defaults to `False`).

## Tests

New `tests/unit/jobs/test_ipums_bronze.py` (no `__init__.py` — matches the rest of
`tests/unit/`), using `click.testing.CliRunner` with the two pipeline functions
monkeypatched, so nothing touches the filesystem:

- each mode dispatches to the right pipeline function with the right
  `replace`/`force`/`years` arguments;
- `--replace` with `--mode repair` and with `--mode rebuild` exits non-zero
  (`UsageError`) and calls no pipeline function;
- `--dry-run` calls neither `parse_ipums_extracts` nor `repair_bronze_years`;
- `--derive-columns` passes `expected_columns=None` while the default run passes the
  config's frozenset (monkeypatch `load_collection_expected_columns`);
- `--year` values reach the pipeline as a sorted list of ints.

Add to `tests/unit/pipelines/test_ipums_parse_pipeline.py`, beside the existing
`test_needs_processing_force_true_even_when_fully_covered`:

- `parse_ipums_extracts(force=True)` re-parses an entry that bronze already fully covers
  (the current fixtures in `test_force_refresh_replaces_variable_without_clobbering_other_columns`
  are the model);
- `force=True` does not disarm the column gate: an entry carrying columns outside the
  expected set is still refused with `reason="unexpected_columns"`.

## Verification

```bash
uv run pytest tests/unit/jobs/test_ipums_bronze.py tests/unit/pipelines/test_ipums_parse_pipeline.py -q
uv run pre-commit run --all-files

# Against real data on disk (no network — reads data/raw/ipums/):
uv run python -m src.jobs.ipums_bronze parse --help
uv run python -m src.jobs.ipums_bronze parse --dry-run
uv run python -m src.jobs.ipums_bronze parse --mode repair --dry-run
uv run python -m src.jobs.ipums_bronze check          # expect exit 0 if bronze conforms
uv run python -m src.jobs.ipums_bronze parse          # incremental; no-op when covered
```

A clean end-to-end signal: `parse` on a fully-covered bronze writes nothing and logs
`ipums_parse_entry_already_covered` per entry, and a following `check` exits 0.
