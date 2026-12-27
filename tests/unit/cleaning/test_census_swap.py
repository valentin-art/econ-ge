"""Census swap values of `inequality`, 1994-2010, and the Pareto fallback (D-107)."""

import functools
import math
from pathlib import Path
from typing import Any

import polars as pl
import pytest

from src.cleaning.base import Pipeline, StepReport
from src.cleaning.context import CleaningContext, DonorFrame
from src.cleaning.functions.top_values import pareto_top_values, swap_top_values
from src.cleaning.steps.function_step import FunctionStep
from src.cleaning.steps.registry import STEP_BUILDERS

ROOT = Path(__file__).parents[3] / "config" / "cleaning"
CONTEXT = CleaningContext.from_config(
    config_dir=ROOT / "inequality",
    source="ipums_cps_asec",
    crosswalks_dir=ROOT / "crosswalks",
)
PIPELINE = Pipeline.from_config(ROOT / "inequality" / "pipeline.yaml", STEP_BUILDERS)
STEPS = {step.name: step for step in PIPELINE.steps}


def _params(name: str) -> dict[str, Any]:
    step = STEPS[name]
    assert isinstance(step, FunctionStep)
    assert isinstance(step.fn, functools.partial)
    return step.fn.keywords


PARAMS = _params("census_swap")

JOB = "longest_job_topcode"
OTHER = "other_wage_topcode"


def _frame(year: int, job: list[tuple], other: list[tuple] | None = None):
    """One person per row, HSEQ 1.., PERNUM 1: (value, hit) of each variable, T 100."""
    other = other or [(0.0, False)] * len(job)
    n = len(job)
    data: dict[str, list[Any]] = {
        "survey_year": [year] * n,
        "HSEQ": list(range(1, n + 1)),
        "PERNUM": [1] * n,
        "SERIAL": list(range(1, n + 1)),
    }
    for column, step, rows in (
        ("earn_longest_job_nom", JOB, job),
        ("wage_other_nom", OTHER, other),
    ):
        data[column] = [float(value) for value, _ in rows]
        data[f"_prov_{step}_hit"] = [hit for _, hit in rows]
        data[f"_prov_{step}_threshold"] = [100.0] * n
        data[f"_prov_{step}_method"] = ["delivered" if h else None for _, h in rows]
    return pl.DataFrame(data, schema_overrides={"survey_year": pl.Int16})


def _context(year: int, rows: list[tuple]) -> CleaningContext:
    """Swap rows (h_seq, pppos, source, value) of one survey year."""
    h_seq, pppos, source, value = zip(*rows, strict=True)
    frame = pl.DataFrame(
        {
            "survey_year": [year] * len(rows),
            "h_seq": h_seq,
            "pppos": pppos,
            "source": source,
            "value": value,
        },
        schema_overrides={"value": pl.Float64},
    )
    donors = {"census_swap": DonorFrame(frame=frame, sha256={year: "x"})}
    return CONTEXT.model_copy(update={"donors_": donors})


def _apply(df: pl.DataFrame, context: CleaningContext, share: float = 1.0):
    out = swap_top_values(df, context, **{**PARAMS, "max_unmatched_share": share})
    return out.df, out.branches


def test_the_swap_runs_before_the_tail_with_the_set_limit() -> None:
    names = [step.name for step in PIPELINE.steps]

    assert names.index("census_swap") < names.index("pareto_tail")
    assert PARAMS["max_unmatched_share"] == 0.03


@pytest.mark.parametrize(
    ("year", "swapped"), [(1993, False), (1994, True), (2010, True), (2011, False)]
)
def test_swap_years(year: int, swapped: bool) -> None:
    df = _frame(year, [(100, True)], [(100, True)])
    context = _context(year, [(1, 41, "ern_val", 500), (1, 41, "ws_val", 300)])

    out, report = STEPS["census_swap"].apply(df, context)

    assert isinstance(report, StepReport)
    assert out["earn_longest_job_nom"][0] == (500 if swapped else 100)
    assert out["wage_other_nom"][0] == (300 if swapped else 100)
    expected = "swap" if swapped else "delivered"
    assert out[f"_prov_{JOB}_method"][0] == expected
    assert out[f"_prov_{OTHER}_method"][0] == expected
    assert report.branches_taken.get("ern_val_hits", 0) == int(swapped)


def test_each_hit_takes_its_own_value_or_stays() -> None:
    # Rows 1..6: swapped, equal to T, below T, no swap row, null value, no hit.
    df = _frame(
        2000,
        [(100, True)] * 5 + [(50, False)],
        [(0, False)] * 5 + [(100, True)],
    )
    context = _context(
        2000,
        [
            (1, 41, "ern_val", 500),
            (2, 41, "ern_val", 100),
            (3, 41, "ern_val", 99),
            (4, 42, "ern_val", 700),  # another person of the household
            (4, 41, "ws_val", 700),  # the other source
            (5, 41, "ern_val", None),
            (6, 41, "ern_val", 700),  # no hit of this variable
            (6, 41, "ws_val", 250),
        ],
    )

    out, branches = _apply(df, context)

    assert out.columns == df.columns
    assert out["SERIAL"].to_list() == [1, 2, 3, 4, 5, 6]
    assert out["earn_longest_job_nom"].to_list() == [500, 100, 100, 100, 100, 50]
    assert out["wage_other_nom"].to_list() == [0, 0, 0, 0, 0, 250]
    assert out[f"_prov_{JOB}_method"].to_list() == [
        "swap",
        "swap",
        "delivered",
        "delivered",
        "delivered",
        None,
    ]
    assert out[f"_prov_{OTHER}_method"].to_list() == [None] * 5 + ["swap"]
    assert branches == {
        "ern_val_hits": 5,
        "ern_val_swapped": 2,
        "ern_val_equal_t": 1,
        "ern_val_below_t": 1,
        "ern_val_unmatched": 3,
        "ws_val_hits": 1,
        "ws_val_swapped": 1,
        "ws_val_equal_t": 0,
        "ws_val_below_t": 0,
        "ws_val_unmatched": 0,
    }


@pytest.mark.parametrize("unmatched", [3, 4])
def test_the_share_limit_counts_both_variables(unmatched: int) -> None:
    # 50 + 50 hits; the last `unmatched` other-wage hits are below T.
    df = _frame(2000, [(100, True)] * 50, [(100, True)] * 50)
    rows = [(i, 41, "ern_val", 500) for i in range(1, 51)]
    rows += [(i, 41, "ws_val", 99 if i > 50 - unmatched else 500) for i in range(1, 51)]
    context = _context(2000, rows)

    if unmatched == 3:
        assert _apply(df, context, 0.03)[1]["ws_val_unmatched"] == 3
    else:
        with pytest.raises(ValueError, match="2000: 4 of 100 hits"):
            _apply(df, context, 0.03)


def test_the_share_limit_is_per_year() -> None:
    # 1995 has 1 of 1 unmatched; with 2000 pooled the share would be 1 of 100.
    good = _frame(2000, [(100, True)] * 99)
    bad = _frame(1995, [(100, True)])
    context = _context(2000, [(i, 41, "ern_val", 500) for i in range(1, 100)])

    with pytest.raises(ValueError, match="1995: 1 of 1 hits"):
        _apply(pl.concat([good, bad]), context, 0.03)


def test_a_repeated_swap_key_raises() -> None:
    df = _frame(2000, [(100, True)])
    context = _context(2000, [(1, 41, "ern_val", 500), (1, 41, "ern_val", 600)])

    with pytest.raises(ValueError, match="repeats in a swap year"):
        _apply(df, context)


def test_a_repeated_person_among_hits_raises() -> None:
    df = _frame(2000, [(100, True)])
    context = _context(2000, [(1, 41, "ern_val", 500)])

    with pytest.raises(ValueError, match="among the hits"):
        _apply(pl.concat([df, df]), context)


def test_the_tail_takes_the_unmatched_hits_of_2010_and_censors_swapped_ones() -> None:
    # Longest job, T 200000: 14 rows of 1000, 4 of 100000, two hits; unit weights.
    # lo = 100000 (18th of 20), alpha = 4 / (2 ln 2), so T e^(1/alpha) = T sqrt2.
    job = [(1000, False)] * 14 + [(100_000, False)] * 4 + [(200_001, True)] * 2
    other = [(0, False)] * 18 + [(100, True)] * 2
    df = _frame(2010, job, other).with_columns(
        pl.lit(200_000.0).alias(f"_prov_{JOB}_threshold"),
        pl.lit(1.0).alias("weight"),
        pl.lit(True).alias("wage_worker"),
        pl.lit(1).alias("SRCEARN"),
    )
    swapped, _ = _apply(
        df,
        _context(2010, [(19, 41, "ern_val", 1_000_000), (19, 41, "ws_val", 300)]),
    )
    tails = [tail for tail in _params("pareto_tail")["tails"] if tail["name"] != "wage"]

    out = pareto_top_values(
        swapped,
        CONTEXT,
        tails=tails,
        seed=1,
        value="mean_log",
        wage_srcearn_codes=[1],
    ).df

    assert out["earn_longest_job_nom"][18:].to_list() == pytest.approx(
        [1_000_000, 200_000 * math.sqrt(2)]
    )
    # The other wage borrows that alpha, at its own T = 100.
    assert out["wage_other_nom"][18:].to_list() == pytest.approx(
        [300, 100 * math.sqrt(2)]
    )
    assert out[f"_prov_{JOB}_method"][18:].to_list() == ["swap", "pareto"]
    assert out[f"_prov_{OTHER}_method"][18:].to_list() == ["swap", "pareto"]
