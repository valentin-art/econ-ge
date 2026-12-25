"""Economic models as pure functions (D-74).

A model is

    run(data: Mapping[str, pl.DataFrame], *, <params>)
        -> tuple[dict[str, pl.DataFrame], dict[str, float]]

`data` holds the input marts by alias; the result is the output tables by name and
the diagnostics. The connector (`src/pipelines/model_pipeline.py`) does all reading
and writing and adds the `run_name` column, so a result table must not have one.

It is run from `config/models/<run>.yaml`, whose file name is the run name, by
`uv run python -m src.jobs.run_model <run>`; the results go to
`outputs/models/<run>/` under the data root. The YAML:

    function: src.models.<module>.run
    inputs:
      <alias>: <mart>
    params:            # `{}` if there are none
      <name>: <value>
    schemes:           # optional
      <column>: <scheme every input with that column must carry>

A module here imports no other `src` package, nor `duckdb` or `dagster`.
"""
