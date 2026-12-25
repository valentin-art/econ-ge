"""Models the connector tests run; reachable only with a widened prefix."""

import polars as pl


def double(data, *, factor, tables=("y",)):
    """y = factor * x, once per name in `tables`."""
    x = data["numbers"]["x"]
    result = pl.DataFrame({"y": x * factor})
    return {name: result for name in tables}, {"x_sum": float(x.sum())}


def fails(data):
    raise RuntimeError("model failed")


def has_run_name(data):
    return {"ok": data["numbers"], "bad": pl.DataFrame({"run_name": ["a"]})}, {}


def not_a_frame(data):
    return {"ok": data["numbers"], "bad": [1, 2]}, {}
