"""Economic models as pure functions (D-74).

A model is

    run(data: Mapping[str, pl.DataFrame], *, <params>)
        -> tuple[dict[str, pl.DataFrame], dict[str, float]]

`data` holds the input marts by alias; the result is the output tables by name and
the diagnostics. The connector (`src/pipelines/model_pipeline.py`) does all reading
and writing and adds the `run_name` column, so a result table must not have one.

It is run from a YAML file, whose name is the run name:

    function: src.models.<module>.run
    inputs:
      <alias>: <mart>
    params:            # `{}` if there are none
      <name>: <value>

A module here imports no other `src` package, nor `duckdb` or `dagster`.
"""
